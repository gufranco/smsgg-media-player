from __future__ import annotations

from typing import Final

from fmvcore import dither

from smsggmedia import region, stream, target

BANK_BYTES: Final = 16 * 1024

CYCLES_PER_LINE: Final = region.CYCLES_PER_LINE
FIELD_CYCLES: Final = region.NTSC.field_cycles
VDP_WRITE_CYCLES: Final = 30
FIELD_PAYLOAD_BYTES: Final = FIELD_CYCLES // VDP_WRITE_CYCLES
CLOSE_RESERVE: Final = stream.CLOSE_HEADER + stream.CLOSE_BYTES

DEFAULT_BUDGET: Final = 1800
MEASURED_FIELD_BUDGET: Final = 1900
DEFAULT_CAP: Final = 200
DEFAULT_DITHER: Final = 1.0
PALETTE_KEEP_MARGIN: Final = 0.3
MAX_DITHER: Final = dither.MAX_DITHER
DEFAULT_SCALER: Final = "area"
MAX_DENOISE: Final = 64.0
MAX_SOURCE_SECONDS: Final = 4 * 60 * 60
DEFAULT_FPS: Final = 12.0
DEFAULT_COLUMNS: Final = target.DEFAULT.columns
DEFAULT_ROWS: Final = target.DEFAULT.rows
MAX_FIELD_HZ: Final = region.NTSC.field_hz
FIELD_SECONDS: Final = 1.0 / region.PAL.field_hz
CODE_BANKS: Final = 2
CARTRIDGE_BANKS: Final = 64
DEFAULT_MAX_BANKS: Final = CARTRIDGE_BANKS - CODE_BANKS


def close_reserve(system: target.Target) -> int:
    return stream.CLOSE_HEADER + stream.close_bytes(system.close_kind)


def budget_floor(system: target.Target) -> int:
    return close_reserve(system) * 2


def field_budget(system: target.Target) -> int:
    return int(DEFAULT_BUDGET * system.field_share)


def most_budget(system: target.Target) -> int:
    return int(MEASURED_FIELD_BUDGET * system.field_share)
