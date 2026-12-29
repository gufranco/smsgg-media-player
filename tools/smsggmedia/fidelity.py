from __future__ import annotations

import numpy as np
import numpy.typing as npt
from fmvcore import colour

from smsggmedia import palettes, pattern, sight, smscolor, workingset


def displayed_error(
    source: npt.NDArray[np.float32],
    view: sight.Sight,
    fitted: palettes.FramePalettes,
    *,
    shown_slot: npt.NDArray[np.int32],
    cache: workingset.WorkingSet,
    chroma_weight: float,
) -> tuple[float, float]:
    colours = _shown_colours(fitted, shown_slot=shown_slot, cache=cache)
    difference = source - fitted.lattice.oklab(chroma_weight)[colours]
    light = fitted.lattice.light()
    entries = fitted.cram.reshape(smscolor.PALETTE_COUNT, smscolor.PALETTE_ENTRIES)
    own = entries[fitted.choice[:, None, None], fitted.indices]
    shown_look = sight.distance(sight.seen(light[colours]), view.seen)
    own_look = sight.distance(sight.seen(light[own]), view.seen)
    return (
        float((difference * difference).sum(axis=-1).mean()),
        float(np.maximum(shown_look**2 - own_look**2, 0.0).mean()),
    )


def source_cells(frame: npt.NDArray[np.uint8], chroma_weight: float) -> npt.NDArray[np.float32]:
    source = colour.srgb_to_oklab(frame.astype(np.float32) / 255.0)
    source[..., 1] *= chroma_weight
    source[..., 2] *= chroma_weight
    source_cells = pattern.tile_frame(
        np.arange(frame.shape[0] * frame.shape[1], dtype=np.int32).reshape(frame.shape[:2])
    )
    return source.reshape(-1, 3)[source_cells]


def _shown_colours(
    fitted: palettes.FramePalettes,
    *,
    shown_slot: npt.NDArray[np.int32],
    cache: workingset.WorkingSet,
) -> npt.NDArray[np.uint16]:
    for cell in np.flatnonzero(shown_slot >= 0):
        if not cache.holds(int(shown_slot[cell])):
            msg = f"cell {cell} shows slot {shown_slot[cell]}, which holds no resident pattern"
            raise ValueError(msg)
    entries = fitted.cram.reshape(smscolor.PALETTE_COUNT, smscolor.PALETTE_ENTRIES)
    tiles = cache.drawn(np.maximum(shown_slot, 0))
    colours = entries[fitted.choice[:, None, None], tiles]
    return np.where((shown_slot >= 0)[:, None, None], colours, 0).astype(np.uint16)


def cell_colours(
    indices: npt.NDArray[np.uint8],
    fitted: palettes.FramePalettes,
    chroma_weight: float,
) -> npt.NDArray[np.float32]:
    lab = fitted.lattice.oklab(chroma_weight)
    table = fitted.cram.reshape(smscolor.PALETTE_COUNT, smscolor.PALETTE_ENTRIES)
    entries = table[fitted.choice]
    colours = np.take_along_axis(
        entries.reshape(-1, 1, 1, smscolor.PALETTE_ENTRIES),
        indices[..., None].astype(np.intp),
        axis=3,
    )[..., 0]
    return lab[colours.astype(np.intp)]
