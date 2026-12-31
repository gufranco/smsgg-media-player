from __future__ import annotations

import math
from dataclasses import astuple, dataclass
from pathlib import Path
from typing import Final

ASSETS: Final = "assets"
FILM: Final = "movie.bin"
HEADER: Final = "movie.h"
STAGED: Final = ".tmp"
FIRST_BANK_SYMBOL: Final = "movie_bin_PART0_bank"
MAX_HOLD_FIELDS: Final = 0xFFFF
MAX_FRAME_INDEX: Final = 0xFFFF
MAX_KEYS: Final = 254


@dataclass(frozen=True, slots=True)
class Key:
    bank: int
    offset: int
    frame: int
    field: int


@dataclass(frozen=True, slots=True)
class Facts:
    width: int
    height: int
    fps: int
    slot: int
    reuse: int
    noise: int
    rom: int
    audio_hz: int
    tiles: int


@dataclass(frozen=True, slots=True)
class Film:
    banks: int
    frames: int
    fields: int
    hold_fields: int
    seconds: int
    field_milli: int
    facts: Facts
    keys: tuple[Key, ...] = (Key(bank=0, offset=0, frame=0, field=0),)
    menu: bool = False


def write_header(
    path: Path, film: Film, *, version: str, first_bank_symbol: str = FIRST_BANK_SYMBOL
) -> None:
    check_header(film)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "#ifndef FMV_MOVIE_H",
        "#define FMV_MOVIE_H",
        "",
        '#include "assets.h"',
        '#include "fmv/fmv.h"',
        "",
        *_version_check(version),
        "",
        *_figures(film, first_bank_symbol),
        "",
        *_tables(film, first_bank_symbol),
        "",
        "#endif",
    ]
    path.write_text("\n".join(lines) + "\n")


def _version_check(version: str) -> list[str]:
    major, minor, *_ = version.split(".")
    return [
        f"#if FMV_VERSION_MAJOR != {major} || FMV_VERSION_MINOR != {minor}",
        f"#error this film was baked by smsggmedia {major}.{minor} and the fmv library beside it "
        "is another version, bake the film again",
        "#endif",
    ]


def _figures(film: Film, first_bank_symbol: str) -> list[str]:
    return [
        f"#define MOVIE_BANKS {film.banks}u",
        f"#define MOVIE_FRAMES {film.frames}u",
        f"#define MOVIE_FIELDS {film.fields}ul",
        f"#define MOVIE_HOLD_FIELDS {film.hold_fields}u",
        f"#define MOVIE_FIRST_BANK {first_bank_symbol}",
        f"#define MOVIE_KEYS {len(film.keys)}u",
        f"#define MOVIE_MENU {int(film.menu)}u",
    ]


def _tables(film: Film, first_bank_symbol: str) -> list[str]:
    rows = _key_table(film.keys, first_bank_symbol)
    facts = ", ".join(f"{value}u" for value in astuple(film.facts))
    return [
        f"static const fmv_key movie_keys[MOVIE_KEYS] = {rows};",
        "",
        "static const fmv_movie movie = {",
        "    movie_keys, MOVIE_FIELDS, MOVIE_FRAMES, MOVIE_HOLD_FIELDS,",
        f"    {film.seconds}u, {film.field_milli}u, MOVIE_KEYS, MOVIE_FIRST_BANK,",
        "    MOVIE_BANKS, MOVIE_MENU,",
        f"    {{{facts}}},",
        "};",
    ]


def check_header(film: Film) -> None:
    _check_keys(film.keys)
    if not 1 <= film.frames <= MAX_FRAME_INDEX:
        msg = f"the player counts frames in 16 bits, so a film of {film.frames} cannot play"
        raise ValueError(msg)
    if film.fields < 1:
        msg = "a film needs at least one field"
        raise ValueError(msg)
    if not 1 <= film.hold_fields <= MAX_HOLD_FIELDS:
        msg = f"the player counts the hold in 16 bits, so {film.hold_fields} fields cannot be held"
        raise ValueError(msg)


def _check_keys(keys: tuple[Key, ...]) -> None:
    if not keys:
        msg = "a film needs at least one seek point, its first frame"
        raise ValueError(msg)
    if len(keys) > MAX_KEYS:
        msg = f"the player indexes seek points in one byte, so {len(keys)} is more than {MAX_KEYS}"
        raise ValueError(msg)
    if any(key.frame > MAX_FRAME_INDEX for key in keys):
        msg = f"the player counts frames in 16 bits, so no seek point can pass {MAX_FRAME_INDEX}"
        raise ValueError(msg)


def _key_table(keys: tuple[Key, ...], first_bank_symbol: str) -> str:
    rows = ", ".join(
        f"{{{first_bank_symbol} + {key.bank}u, 0x{key.offset:04X}u, {key.frame}u, {key.field}ul}}"
        for key in keys
    )
    return f"{{{rows}}}"


def nearest_rank(values: list[int], share: float) -> int:
    if not values:
        msg = "a percentile needs at least one value"
        raise ValueError(msg)
    ordered = sorted(values)
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)]


def clear(folder: Path) -> None:
    for path in (folder / ASSETS / FILM, folder / HEADER):
        path.unlink(missing_ok=True)
        path.with_name(path.name + STAGED).unlink(missing_ok=True)


def publish(*, folder: Path, blob: bytes, film: Film, version: str) -> None:
    clear(folder)
    check_header(film)
    assets = folder / ASSETS
    assets.mkdir(parents=True, exist_ok=True)
    staged = assets / (FILM + STAGED)
    staged.write_bytes(blob)
    header = folder / (HEADER + STAGED)
    write_header(header, film, version=version)
    header.replace(folder / HEADER)
    staged.replace(assets / FILM)
