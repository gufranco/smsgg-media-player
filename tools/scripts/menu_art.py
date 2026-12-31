from __future__ import annotations

import argparse
import string
import sys
from itertools import batched
from pathlib import Path
from typing import Final

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fmvcore import font

from smsggmedia import console, menu

ROOT: Final = Path(__file__).resolve().parents[2]
HEADER: Final = ROOT / "include" / "fmv" / "menuart.h"
PLANES: Final = 4
TILE_BYTES: Final = font.SIZE * PLANES
NO_GLYPH: Final = "panel"
CELLS_A_LINE: Final = 8


def planar_row(indices: list[int]) -> list[int]:
    return [
        sum(((index >> plane) & 1) << (font.SIZE - 1 - x) for x, index in enumerate(indices))
        for plane in range(PLANES)
    ]


def tile_bytes(name: str) -> bytes:
    rows = font.glyph_art()[name]
    return bytes(
        value for row in rows for value in planar_row([menu.INDEX_OF[code] for code in row])
    )


def numbers() -> list[str]:
    named = menu.GLYPHS[len(string.digits) : -len(menu.LETTERS)]
    first = len(string.digits)
    return [
        f"#define FMV_GLYPH_{name.upper()} {first + index}u" for index, name in enumerate(named)
    ]


def table(name: str, kind: str, values: list[str]) -> list[str]:
    rows = [f"    {', '.join(row)}," for row in batched(values, CELLS_A_LINE, strict=False)]
    return [f"static const {kind} {name}[{len(values)}] = {{", *rows, "};", ""]


def cells() -> list[str]:
    return [f"0x{tile | console.PALETTE_BIT:04X}u" for tile in menu.TILES]


def letters() -> list[str]:
    held = {name: index for index, name in enumerate(menu.GLYPHS)}
    return [f"{held.get(name, held[NO_GLYPH])}u" for name in string.ascii_uppercase]


def header() -> str:
    lines = [
        "#ifndef FMV_MENUART_H",
        "#define FMV_MENUART_H",
        "",
        '#include "fmv/types.h"',
        "",
        f"#define FMV_GLYPHS {len(menu.GLYPHS)}u",
        f"#define FMV_GLYPH_BYTES {TILE_BYTES}u",
        *numbers(),
        "",
        *table("fmv_glyph_cell", "u16", cells()),
        *table("fmv_glyph_letter", "u8", letters()),
        "static const u8 fmv_glyph_art[FMV_GLYPHS][FMV_GLYPH_BYTES] = {",
        *(f"    {{{', '.join(f'0x{b:02X}u' for b in tile_bytes(name))}}}," for name in menu.GLYPHS),
        "};",
        "",
        "#endif",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="menu_art")
    parser.add_argument("--out", type=Path, default=HEADER)
    args = parser.parse_args(argv)
    args.out.write_text(header())
    return 0


if __name__ == "__main__":
    sys.exit(main())
