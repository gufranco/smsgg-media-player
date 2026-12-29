from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt
from fmvcore import colour

from smsggmedia import palettes, pattern, sight, smscolor

CLUSTER_ROUNDS: Final = 6
DRAWN_ROUNDS: Final = 3
AXIS_ROUNDS: Final = 4
NO_SPREAD: Final = 1e-12

Cells = npt.NDArray[np.intp]
Features = npt.NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class Fresh:
    tiles: npt.NDArray[np.uint8]
    choice: npt.NDArray[np.uint8]
    view: sight.Sight


@dataclass(frozen=True, slots=True)
class _Clusters:
    of_cell: Cells
    palette: npt.NDArray[np.uint8]


def shared_tiles(
    fresh: Fresh, fitted: palettes.FramePalettes, *, room: int, strength: float
) -> tuple[npt.NDArray[np.uint8], Cells]:
    flat = fresh.tiles.reshape(fresh.tiles.shape[0], -1)
    unique, inverse = np.unique(flat, axis=0, return_inverse=True)
    if unique.shape[0] <= room:
        return unique.reshape(-1, *fresh.tiles.shape[1:]), inverse.reshape(-1).astype(np.intp)
    clusters = _settled(fresh, _split(fresh, room))
    return _drawn(fresh, clusters, fitted, strength=strength)


def _split(fresh: Fresh, room: int) -> _Clusters:
    features = fresh.view.seen
    held = [np.flatnonzero(fresh.choice == palette) for palette in range(smscolor.PALETTE_COUNT)]
    groups = [group for group in held if group.size]
    spread = [_spread(features[group]) for group in groups]
    for _ in range(max(0, room - len(groups))):
        widest = int(np.argmax(spread))
        if spread[widest] <= NO_SPREAD:
            break
        near, far = _halves(features, groups[widest])
        groups = [*groups[:widest], near, *groups[widest + 1 :], far]
        spread = [
            *spread[:widest],
            _spread(features[near]),
            *spread[widest + 1 :],
            _spread(features[far]),
        ]
    of_cell = np.empty(fresh.choice.size, dtype=np.intp)
    for index, group in enumerate(groups):
        of_cell[group] = index
    return _Clusters(of_cell, np.array([fresh.choice[group[0]] for group in groups], np.uint8))


def _spread(features: Features) -> float:
    return float(((features - features.mean(axis=0)) ** 2).sum())


def _halves(features: Features, group: Cells) -> tuple[Cells, Cells]:
    offsets = features[group] - features[group].mean(axis=0)
    axis = offsets[int(np.argmax((offsets**2).sum(axis=1)))]
    for _ in range(AXIS_ROUNDS):
        axis = offsets.T @ (offsets @ axis)
        axis = axis / np.linalg.norm(axis)
    side = offsets @ axis > 0.0
    return group[side], group[~side]


def _settled(fresh: Fresh, clusters: _Clusters) -> _Clusters:
    for _ in range(CLUSTER_ROUNDS):
        centres = _means(fresh.view.seen, clusters.of_cell, clusters.palette.size)
        moved = _nearest(fresh, centres, clusters.palette)
        if np.array_equal(moved, clusters.of_cell):
            break
        clusters = _without_empty(_Clusters(moved, clusters.palette))
    return clusters


def _without_empty(clusters: _Clusters) -> _Clusters:
    held, of_cell = np.unique(clusters.of_cell, return_inverse=True)
    return _Clusters(of_cell.reshape(-1).astype(np.intp), clusters.palette[held])


def _means(values: Features, of_cell: Cells, count: int) -> Features:
    total = np.zeros((count, *values.shape[1:]), dtype=np.float64)
    np.add.at(total, of_cell, values)
    held = np.bincount(of_cell, minlength=count).astype(np.float64)
    mean: Features = total / held.reshape(-1, *([1] * (values.ndim - 1)))
    return mean


def _nearest(fresh: Fresh, centres: Features, palette: npt.NDArray[np.uint8]) -> Cells:
    cells = fresh.view.seen
    cost = (centres**2).sum(axis=1) - 2.0 * (cells @ centres.T)
    allowed = fresh.choice[:, None] == palette[None]
    return np.argmin(np.where(allowed, cost, np.inf), axis=1).astype(np.intp)


def _drawn(
    fresh: Fresh, clusters: _Clusters, fitted: palettes.FramePalettes, *, strength: float
) -> tuple[npt.NDArray[np.uint8], Cells]:
    table = fitted.cram.reshape(smscolor.PALETTE_COUNT, smscolor.PALETTE_ENTRIES)
    for _ in range(DRAWN_ROUNDS):
        light = _means(fresh.view.light, clusters.of_cell, clusters.palette.size)
        keep = np.zeros((clusters.palette.size, *fresh.tiles.shape[1:]), dtype=np.uint8)
        look = np.zeros((clusters.palette.size, fresh.view.seen.shape[1]), dtype=np.float64)
        for palette in np.unique(clusters.palette):
            own = np.flatnonzero(clusters.palette == palette)
            keep[own] = _dithered(light[own], table[palette], fitted, strength=strength)
            look[own] = sight.seen_tiles(keep[own], table[palette], fitted.lattice)
        served = _nearest(fresh, look, clusters.palette)
        if np.array_equal(served, clusters.of_cell):
            break
        clusters = _without_empty(_Clusters(served, clusters.palette))
        keep = keep[np.unique(served)]
    return _distinct(keep, clusters.of_cell)


def _dithered(
    light: npt.NDArray[np.float64],
    entries: npt.NDArray[np.uint16],
    fitted: palettes.FramePalettes,
    *,
    strength: float,
) -> npt.NDArray[np.uint8]:
    strip = np.rint(colour.linear_to_srgb(light) * colour.BYTE_MAX).astype(np.uint8)
    space = fitted.lattice
    levels = space.quantise(strip.reshape(-1, *strip.shape[2:]), dither=strength)
    pixels = space.pack(levels).reshape(light.shape[0], -1)
    drawn, _ = palettes.dithered(pixels, entries, space.oklab(), strength=strength)
    return drawn.reshape(-1, pattern.TILE_PX, pattern.TILE_PX)


def _distinct(keep: npt.NDArray[np.uint8], of_cell: Cells) -> tuple[npt.NDArray[np.uint8], Cells]:
    unique, inverse = np.unique(keep.reshape(keep.shape[0], -1), axis=0, return_inverse=True)
    return unique.reshape(-1, *keep.shape[1:]), inverse.reshape(-1)[of_cell].astype(np.intp)
