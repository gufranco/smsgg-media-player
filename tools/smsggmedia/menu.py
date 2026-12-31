from __future__ import annotations

from typing import Final

import numpy as np
import numpy.typing as npt
from fmvcore import font

from smsggmedia import console, lattice, smscolor, target

ORDER: Final = (font.PANEL, font.INK, font.ACCENT, font.DIM)
FILM_ENTRIES: Final = smscolor.PALETTE_ENTRIES - len(ORDER)
ENTRIES: Final = tuple(range(FILM_ENTRIES, smscolor.PALETTE_ENTRIES))
TRANSPARENT: Final = " "
INDEX_OF: Final = {
    **dict(zip(ORDER, ENTRIES, strict=True)),
    font.EDGE: ENTRIES[ORDER.index(font.DIM)],
    TRANSPARENT: 0,
}
MENU_PALETTE: Final = 1

ROWS: Final = 5
DIAGNOSTIC_ROWS: Final = 9
SUBTITLE_GAP: Final = 1
LETTERS: Final = "ABDEFGHIKLMNOPRSTUVWYZ"
GLYPHS: Final = (
    *(str(digit) for digit in range(10)),
    "colon",
    "slash",
    "panel",
    "play",
    "pause",
    "forward",
    "rewind",
    "panel_top",
    "bar_cap_left",
    "bar_cap_right",
    "bar_filled",
    "bar_empty",
    "bar_knob",
    *LETTERS,
)
HIDDEN_ROWS: Final = range(console.VISIBLE_ROWS, console.NAME_TABLE_ROWS)
SPARE_SPRITE_BYTES: Final = 64


def _tiles(start: int, size: int) -> range:
    return range(start // console.PATTERN_BYTES, (start + size) // console.PATTERN_BYTES)


HIDDEN_TILES: Final = (
    *_tiles(
        console.BACK_TABLE_BASE + HIDDEN_ROWS.start * console.ROW_BYTES,
        console.NAME_TABLE_BASE - console.BACK_TABLE_BASE - HIDDEN_ROWS.start * console.ROW_BYTES,
    ),
    *_tiles(
        console.NAME_TABLE_BASE + HIDDEN_ROWS.start * console.ROW_BYTES,
        len(HIDDEN_ROWS) * console.ROW_BYTES,
    ),
    *_tiles(console.SAT_BASE + console.SPRITE_SLOTS, SPARE_SPRITE_BYTES),
)
FILM_SLOTS: Final = console.PATTERN_SLOTS - (len(GLYPHS) - len(HIDDEN_TILES))
TILES: Final = (*range(FILM_SLOTS, console.PATTERN_SLOTS), *HIDDEN_TILES)


def covered_rows(system: target.Target) -> frozenset[int]:
    top = (console.VISIBLE_ROWS - system.rows) // 2
    bottom = top + system.rows
    return frozenset((*range(top, top + DIAGNOSTIC_ROWS), *range(bottom - ROWS, bottom)))


def colours(space: lattice.Lattice) -> npt.NDArray[np.unsignedinteger]:
    levels = np.array([font.MENU_COLOURS[code] for code in ORDER], dtype=np.float64)
    scaled = np.rint(levels * space.top / font.MENU_LEVELS).astype(np.uint8)
    return space.pack(scaled)
