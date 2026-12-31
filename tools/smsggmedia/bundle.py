from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from fmvcore import bundle

from smsggmedia import limits, output
from smsggmedia import target as targets

ROOT: Final = Path(__file__).resolve().parents[2]
TEMPLATES: Final = Path(__file__).resolve().parent / "templates"
PLAYER_SOURCES: Final = (
    "replay.s",
    "vdp.s",
    "vdpcopy.s",
    "fmv.c",
    "play.c",
    "held.c",
    "screen.c",
    "assert.c",
    "seek.c",
)
MENU_SOURCES: Final = ("watch.c", "transport.c", "menu.c", "diag.c", "panel.c", "budget.s")
SOUND_SOURCE: Final = "psg.s"
QUIET: Final = "quiet"
BARE: Final = "bare"
LIBRARY_SOURCES: Final = (*PLAYER_SOURCES, *MENU_SOURCES, SOUND_SOURCE)
LIBRARY_HEADERS: Final = (
    "types.h",
    "fmv.h",
    "version.h",
    "seek.h",
    "psg.h",
    "pause.h",
    "stats.h",
    "watch.h",
    "held.h",
    "screen.h",
    "assert.h",
    "console.h",
    "vdp.h",
    "vdpcopy.h",
    "transport.h",
    "menu.h",
    "menuart.h",
    "diag.h",
    "panel.h",
    "budget.h",
)
MAKEFILE: Final = "fmv.mk"
TARGET_FILES: Final = ("target.inc", "fmv_target.h", "pause.c")
TARGET_MAKEFILE: Final = "target.mk"
LIBRARIES: Final = {
    targets.MASTER_SYSTEM.name: "SMSlib.lib",
    targets.GAME_GEAR.name: "SMSlib_GG.lib",
}
GUIDE: Final = "README.md"
GUIDE_TEMPLATE: Final = "bundle_readme.md"
VERSION_HEADER: Final = ROOT / "include" / "fmv" / "version.h"
VERSION_LINE: Final = re.compile(r'#define FMV_VERSION "([^"]+)"')


@dataclass(frozen=True, slots=True)
class Figures:
    seconds: float
    frames: int
    fields: int
    banks: int
    columns: int
    rows: int
    keys: int
    sound: bool
    menu: bool = False


def write(
    *,
    target: Path,
    film: Path,
    figures: Figures,
    system: targets.Target = targets.DEFAULT,
    base_bank: int = limits.CODE_BANKS,
) -> Path:
    bundle.copy_files(LIBRARY_SOURCES, ROOT / "src", target / "src", required=True)
    bundle.copy_files((SOUND_SOURCE,), ROOT / "src" / QUIET, target / "src" / QUIET, required=True)
    bundle.copy_files(("watch.c",), ROOT / "src" / BARE, target / "src" / BARE, required=True)
    bundle.copy_files(TARGET_FILES, ROOT / "src" / system.name, target / "src", required=True)
    bundle.copy_files(
        LIBRARY_HEADERS, ROOT / "include" / "fmv", target / "include" / "fmv", required=True
    )
    bundle.copy_files((output.HEADER,), film, target / "movie", required=True)
    bundle.copy_files(
        (output.FILM,), film / output.ASSETS, target / "movie" / output.ASSETS, required=True
    )
    bundle.copy_files((MAKEFILE,), TEMPLATES, target, required=True)
    (target / TARGET_MAKEFILE).write_text(
        f"FMV_TARGET := {system.name}\nFMV_FIRST_BANK ?= {base_bank}\n", encoding="utf-8"
    )
    guide = target / GUIDE
    fields = _fields(figures, system, base_bank=base_bank)
    guide.write_text(bundle.render(TEMPLATES / GUIDE_TEMPLATE, fields), encoding="utf-8")
    return guide


def _fields(figures: Figures, system: targets.Target, *, base_bank: int) -> dict[str, object]:
    return {
        "console": system.console,
        "library": LIBRARIES[system.name],
        "seconds": f"{figures.seconds:.1f}",
        "frames": figures.frames,
        "fields": figures.fields,
        "banks": figures.banks,
        "columns": figures.columns,
        "rows": figures.rows,
        "keys": figures.keys,
        "sound": "on" if figures.sound else "off",
        "menu": "with" if figures.menu else "without",
        "base_bank": base_bank,
        "version": version(),
    }


def version(header: Path = VERSION_HEADER) -> str:
    found = VERSION_LINE.search(header.read_text(encoding="utf-8"))
    if found is None:
        msg = f"{header} does not define FMV_VERSION"
        raise ValueError(msg)
    return found.group(1)
