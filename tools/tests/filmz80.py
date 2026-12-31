from __future__ import annotations

import struct
from dataclasses import astuple, dataclass, replace
from functools import cache
from pathlib import Path

import numpy as np
import numpy.typing as npt
from consolez80 import forked
from screenz80 import Television
from z80vdp import load, load_gg

from smsggmedia import (
    bake,
    cartridge,
    delivery,
    dials,
    film,
    flags,
    limits,
    output,
    pacing,
    region,
    stream,
    weave,
)

BUILD = Path(__file__).resolve().parents[2] / "build"
LISTED = {"sms": BUILD / "main.sym", "gg": BUILD / "gg" / "main.sym"}
SYMBOL_FIELDS = 4
CODE_AREA = "0"
MOVIE = "<HIHHHHBBBB9H"
KEY = "<BHHI"
KEYS_AT = 0x7000
WINDOW = 0x8000
FIRST_BANK = 2
FILM_AT = FIRST_BANK * limits.BANK_BYTES
FPS = 10
FRAMES = 30
OPENING_FIELDS = 40
SYSTEMS = ("sms", "gg")
TONES = 3
QUIETEST = 14
FLAT = (90, 120, 160)
MOVER = (230, 40, 40)
MOVER_SIZE = 24


@dataclass(frozen=True, slots=True)
class Shelf:
    system: str
    rom: bytes
    movie_at: int
    names: dict[str, int]

    @property
    def gg(self) -> bool:
        return self.system == "gg"


@dataclass(frozen=True, slots=True)
class Baked:
    blob: bytes
    film: output.Film


@cache
def shelf(system: str) -> Shelf:
    rom, names = load_gg() if system == "gg" else load()
    offsets = module_offsets(LISTED[system])
    movie_at = names["_main"] - offsets["_main"] + offsets["_movie"]
    return Shelf(system=system, rom=rom, movie_at=movie_at, names=names)


def module_offsets(listing: Path) -> dict[str, int]:
    rows = [line.split() for line in listing.read_text().splitlines()]
    return {
        row[1]: int(row[2], 16) for row in rows if len(row) == SYMBOL_FIELDS and row[0] == CODE_AREA
    }


def pictures(geometry: bake.Geometry) -> list[npt.NDArray[np.uint8]]:
    frames = []
    for index in range(FRAMES):
        frame = np.full((geometry.height, geometry.width, 3), FLAT, dtype=np.uint8)
        left = index * (geometry.width - MOVER_SIZE) // FRAMES
        frame[8 : 8 + MOVER_SIZE, left : left + MOVER_SIZE] = MOVER
        frames.append(frame)
    return frames


@cache
def baked_film(system: str, *, menu: bool = True, field: str = "ntsc") -> Baked:
    argv = ["film.mp4", "--target", system, "--region", field, "--seek-every", "1"]
    args = flags.build_parser().parse_args([*argv, "--fps", str(FPS), *["--menu"] * menu])
    args = flags.settle(args)
    geometry = cartridge.geometry_for(*flags.picture_size(args), system=args.target)
    pace = pacing.FULL.on(args.target.timing)
    settled = dials.Dials(fps=FPS, denoise=0.0, reuse=bake.DEFAULT_REUSE)
    made = film.bake_frames(
        args,
        pictures(geometry),
        geometry=geometry,
        settled=settled,
        pace=pace.with_menu() if menu else pace,
    )
    voices = bytes(0x90 | n % TONES << 5 | n % QUIETEST for n in range(made.samples))
    made = replace(made, fields=weave.filled(made.woven, voices))
    packed = stream.pack_frames(made.fields, bank_size=limits.BANK_BYTES)
    return Baked(
        blob=packed.blob,
        film=delivery.film_of(args, baked=made, packed=packed, settled=settled, geometry=geometry),
    )


def shelved(place: Shelf, baked: Baked, **changes: object) -> bytes:
    shown = replace(baked.film, **changes)
    rom = bytearray(place.rom[:FILM_AT] + baked.blob)
    keys = b"".join(
        struct.pack(KEY, FIRST_BANK + key.bank, key.offset, key.frame, key.field)
        for key in shown.keys
    )
    rom[KEYS_AT : KEYS_AT + len(keys)] = keys
    figures = (shown.fields, shown.frames, shown.hold_fields, shown.seconds, shown.field_milli)
    tail = (len(shown.keys), FIRST_BANK, shown.banks, shown.menu, *astuple(shown.facts))
    movie = struct.pack(MOVIE, KEYS_AT, *figures, *tail)
    rom[place.movie_at : place.movie_at + len(movie)] = movie
    return bytes(rom)


def watching(place: Shelf, rom: bytes, *, timing: region.Timing = region.NTSC) -> Television:
    return Television(rom, gg=place.gg, timing=timing)


@cache
def _opened(system: str, *, menu: bool) -> Television:
    place = shelf(system)
    television = watching(place, shelved(place, baked_film(system), menu=menu))
    television.play(OPENING_FIELDS)
    return television


def opened(system: str, *, menu: bool = True) -> Television:
    return forked(_opened(system, menu=menu))


def played_from(television: Television, system: str) -> tuple[int, int]:
    names = shelf(system).names
    cursor = names["_movie_cursor"]
    low, high = television.memory.read8(cursor), television.memory.read8(cursor + 1)
    bank = television.memory.read8(names["_movie_bank"]) - FIRST_BANK
    return bank, (high << 8 | low) - WINDOW


def key_places(system: str) -> list[tuple[int, int]]:
    return [(key.bank, key.offset) for key in baked_film(system).film.keys]
