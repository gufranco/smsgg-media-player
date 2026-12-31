from __future__ import annotations

from dataclasses import replace

from smsggmedia import output

VERSION = "1.3.0"
FACTS = output.Facts(
    width=256,
    height=192,
    fps=12,
    slot=5,
    reuse=4,
    noise=2,
    rom=5,
    audio_hz=6700,
    tiles=511,
)
ONE_FRAME = output.Film(
    banks=1, frames=2, fields=9, hold_fields=6, seconds=1, field_milli=59923, facts=FACTS
)


def film(**changes: object) -> output.Film:
    return replace(ONE_FRAME, **changes)


def header_of(path, **changes: object) -> str:
    output.write_header(path, film(**changes), version=VERSION)
    return path.read_text()
