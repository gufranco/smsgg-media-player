from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt
from fmvcore import dots

from smsggmedia import palettes, pattern, sharing, sight, smscolor, workingset

STANDIN_WEIGHT: Final = 0.1
WORSE_BY: Final = 0.004


@dataclass(frozen=True, slots=True)
class Placement:
    cell_slot: npt.NDArray[np.int32]
    uploads: list[tuple[int, bytes]]
    collisions: int
    merged: int


@dataclass(frozen=True, slots=True)
class Rules:
    cap: int
    chroma_weight: float
    reuse_threshold: float
    upload_ceiling: int | None
    strength: float

    def dot_weight(self, fitted: palettes.FramePalettes) -> float:
        return fitted.lattice.dot_weight / self.strength


@dataclass(frozen=True, slots=True)
class Scene:
    fitted: palettes.FramePalettes
    view: sight.Sight
    cache: workingset.WorkingSet
    rules: Rules

    def entries(self) -> npt.NDArray[np.uint16]:
        return self.fitted.cram.reshape(smscolor.PALETTE_COUNT, smscolor.PALETTE_ENTRIES)


def place(
    scene: Scene, features: npt.NDArray[np.float32], *, committed_slot: npt.NDArray[np.int64]
) -> Placement:
    referenced = {int(slot) for slot in committed_slot if slot >= 0}
    reused = _still_good(scene, _matched(scene, features))
    protected = referenced | {int(slot) for slot in reused if slot >= 0}
    fresh = np.flatnonzero(reused == workingset.UNPLACED)
    room = min(scene.rules.cap, free_slots(scene.cache, protected))
    if fresh.size == 0 or room == 0:
        return Placement(cell_slot=reused, uploads=[], collisions=0, merged=0)
    return _place_fresh(scene, reused, _Fresh(cells=fresh, room=room, protected=protected))


@dataclass(frozen=True, slots=True)
class _Fresh:
    cells: npt.NDArray[np.intp]
    room: int
    protected: set[int]


def _place_fresh(scene: Scene, reused: npt.NDArray[np.int32], plan: _Fresh) -> Placement:
    placed, uploads, standing = _upload_fresh(scene, plan)
    cell_slot = reused.copy()
    cell_slot[plan.cells] = placed
    uploads = refined(scene, cell_slot, uploads)
    candidates = plan.protected | {int(slot) for slot in placed if slot >= 0}
    return Placement(
        cell_slot=closest_standins(scene, cell_slot, plan.cells[standing], candidates),
        uploads=uploads,
        collisions=sum(1 for slot, _ in uploads if slot in plan.protected),
        merged=int(standing.sum()),
    )


def _upload_fresh(
    scene: Scene, plan: _Fresh
) -> tuple[npt.NDArray[np.int32], list[tuple[int, bytes]], npt.NDArray[np.bool_]]:
    fitted, cells = scene.fitted, plan.cells
    fresh = sharing.Fresh(fitted.indices[cells], fitted.choice[cells], scene.view.at(cells))
    keep, mapping = sharing.shared_tiles(
        fresh, fitted, room=plan.room, strength=scene.rules.strength
    )
    keep, mapping = within_ceiling(keep, mapping, scene.rules.upload_ceiling)
    patterns = pattern.pack_patterns(keep)
    served = mapping >= 0
    _relabel_spoiled(scene, scene.cache.slots_of(patterns)[mapping[served]], cells[served])
    allocation = scene.cache.allocate(patterns, referenced=plan.protected)
    placed = np.full(mapping.shape, workingset.UNPLACED, dtype=np.int32)
    placed[served] = allocation.slots[mapping[served]]
    standing = served.copy()
    standing[served] = np.any(keep[mapping[served]] != fresh.tiles[served], axis=(1, 2))
    return placed, allocation.uploads, standing


def refined(
    scene: Scene, cell_slot: npt.NDArray[np.int32], uploads: list[tuple[int, bytes]]
) -> list[tuple[int, bytes]]:
    if not uploads or scene.rules.strength <= 0.0:
        return uploads
    slots = np.array([slot for slot, _ in uploads], dtype=np.int32)
    cells = np.flatnonzero(np.isin(cell_slot, slots))
    drawing, owner = np.unique(cell_slot[cells], return_inverse=True)
    rows, columns = np.divmod(cells, scene.fitted.columns)
    inks = scene.fitted.lattice.light()[scene.entries()]
    members = dots.cells(
        scene.view.picture,
        side=pattern.TILE_PX,
        rows=rows,
        columns=columns,
        owner=owner.reshape(-1),
        inks=inks[scene.fitted.choice[cells]],
    )
    before = scene.cache.drawn(drawing)
    after = dots.refine(before, members, weight=scene.rules.dot_weight(scene.fitted))
    for slot, payload in zip(drawing, pattern.pack_patterns(after), strict=True):
        scene.cache.redraw(int(slot), payload.tobytes())
    return [(slot, scene.cache.payload_of(slot)) for slot, _ in uploads]


def free_slots(cache: workingset.WorkingSet, protected: set[int]) -> int:
    allocatable = range(cache.reserved, cache.capacity)
    return sum(1 for slot in allocatable if slot not in protected)


def within_ceiling(
    keep: npt.NDArray[np.uint8],
    mapping: npt.NDArray[np.intp],
    ceiling: int | None,
) -> tuple[npt.NDArray[np.uint8], npt.NDArray[np.intp]]:
    if ceiling is None or keep.shape[0] <= ceiling:
        return keep, mapping

    demand = np.bincount(mapping, minlength=keep.shape[0])
    survivors = np.sort(np.argsort(-demand, kind="stable")[:ceiling])
    remap = np.full(keep.shape[0], -1, dtype=np.intp)
    remap[survivors] = np.arange(survivors.size)
    return keep[survivors], remap[mapping]


def reuse_residents(
    fitted: palettes.FramePalettes,
    features: npt.NDArray[np.float32],
    cache: workingset.WorkingSet,
    *,
    chroma_weight: float,
    threshold: float,
) -> npt.NDArray[np.int32]:
    slots, data = cache.residents()
    result = np.full(fitted.choice.shape[0], workingset.UNPLACED, dtype=np.int32)
    if slots.size == 0:
        return result

    lab = fitted.lattice.oklab(chroma_weight)
    table = fitted.cram.reshape(smscolor.PALETTE_COUNT, smscolor.PALETTE_ENTRIES)
    indices = pattern.unpack_patterns(data).reshape(data.shape[0], -1)

    for palette in range(smscolor.PALETTE_COUNT):
        members = np.flatnonzero(fitted.choice == palette)
        if members.size == 0:
            continue
        rendered = lab[table[palette][indices].astype(np.intp)].reshape(indices.shape[0], -1)
        matched = workingset.match_residents(
            features[members], rendered, threshold=threshold, contrast=fitted.lattice.reuse_contrast
        )
        found = matched != workingset.UNPLACED
        result[members[found]] = slots[matched[found]]

    return result


def _matched(scene: Scene, features: npt.NDArray[np.float32]) -> npt.NDArray[np.int32]:
    return reuse_residents(
        scene.fitted,
        features,
        scene.cache,
        chroma_weight=scene.rules.chroma_weight,
        threshold=scene.rules.reuse_threshold,
    )


def _still_good(scene: Scene, reused: npt.NDArray[np.int32]) -> npt.NDArray[np.int32]:
    cells = np.flatnonzero(reused >= 0)
    if cells.size == 0:
        return reused
    result = reused.copy()
    result[cells[_redraw_harm(scene, reused[cells], cells) > WORSE_BY]] = workingset.UNPLACED
    return result


def _relabel_spoiled(
    scene: Scene, slots: npt.NDArray[np.int32], cells: npt.NDArray[np.intp]
) -> None:
    held = slots >= 0
    if not np.any(held):
        return
    harm = _redraw_harm(scene, slots[held], cells[held])
    distinct, owner = np.unique(slots[held], return_inverse=True)
    mean = np.bincount(owner.reshape(-1), harm) / np.bincount(owner.reshape(-1))
    scene.cache.relabel(distinct[mean > WORSE_BY])


def _redraw_harm(
    scene: Scene, slots: npt.NDArray[np.int32], cells: npt.NDArray[np.intp]
) -> npt.NDArray[np.float64]:
    choice, source = scene.fitted.choice[cells], scene.view.seen[cells]
    drawn = sight.distance(_looks(scene, scene.cache.drawn(slots), choice), source)
    plain = sight.distance(_looks(scene, scene.cache.plain(slots), choice), source)
    harm: npt.NDArray[np.float64] = drawn - plain
    return harm


def _looks(
    scene: Scene, tiles: npt.NDArray[np.uint8], choice: npt.NDArray[np.uint8]
) -> npt.NDArray[np.float64]:
    light = scene.fitted.lattice.light()[scene.entries()]
    return sight.seen(light[choice[:, None, None], tiles])


def closest_standins(
    scene: Scene,
    cell_slot: npt.NDArray[np.int32],
    cells: npt.NDArray[np.intp],
    candidates: set[int],
) -> npt.NDArray[np.int32]:
    result = cell_slot.copy()
    slots = np.array(sorted(candidates), dtype=np.int32)
    tiles = scene.cache.drawn(slots)
    for palette in range(smscolor.PALETTE_COUNT):
        members = cells[scene.fitted.choice[cells] == palette]
        if members.size == 0:
            continue
        cost = _standin_cost(scene, members, tiles, palette=palette)
        result[members] = slots[np.argmin(cost, axis=1)]
    return result


def _standin_cost(
    scene: Scene, cells: npt.NDArray[np.intp], tiles: npt.NDArray[np.uint8], *, palette: int
) -> npt.NDArray[np.float64]:
    entries, space = scene.entries()[palette], scene.fitted.lattice
    near = space.oklab()[entries[tiles]].reshape(tiles.shape[0], -1).astype(np.float64)
    view = scene.view.at(cells)
    seen = _squared_distances(view.seen, sight.seen_tiles(tiles, entries, space))
    return seen + STANDIN_WEIGHT * _squared_distances(view.near(), near)


def _squared_distances(
    a: npt.NDArray[np.float64], b: npt.NDArray[np.float64]
) -> npt.NDArray[np.float64]:
    return (a * a).sum(axis=1)[:, None] - 2.0 * (a @ b.T) + (b * b).sum(axis=1)[None, :]
