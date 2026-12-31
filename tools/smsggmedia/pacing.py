from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Final

from smsggmedia import region

SAMPLE: Final = 0x09
VOICED: Final = 0x0A
VOICED_SLOW: Final = 0x0B
REST: Final = 0x0C
REST_SLOW: Final = 0x0D

BYTE_CYCLES: Final = 30
CLOSE_BYTE_CYCLES: Final = 16
SAMPLE_CYCLES: Final = 76
SAMPLE_WRITE: Final = 50
ADDRESS_CYCLES: Final = 69
PLAIN_CYCLES: Final = 26 + ADDRESS_CYCLES + 20 + 10
NAMES_CYCLES: Final = 103 + 38 + ADDRESS_CYCLES + 20 + 10
VOICED_SETUP: Final = ADDRESS_CYCLES + 13
CLOSE_CYCLES: Final = 86 + 180 + 10
BLOCK_WRITE: Final = 11
BLOCK_LEAD: Final = 7 + 4 + 16 + 4
BLOCK_CYCLES: Final = BLOCK_LEAD + 14
LOOP_CYCLES: Final = 10
ENTRY_CYCLES: Final = 40
FIELD_MARKS: Final = 5
SAMPLE_BYTES: Final = 2
REST_HEADER: Final = 3
BANK_CYCLES: Final = 120 + 94
PLAYER_CYCLES: Final = 850
MENU_PLAYER_CYCLES: Final = 1240


@dataclass(frozen=True, slots=True)
class Pace:
    voiced: int
    rest: int
    segment: int
    lines: int
    cutoff_hz: float
    dispatch: int
    timing: region.Timing = region.NTSC
    player: int = PLAYER_CYCLES

    @property
    def period(self) -> int:
        return self.lines * region.CYCLES_PER_LINE

    @property
    def block(self) -> int:
        return BLOCK_CYCLES + BYTE_CYCLES * self.segment

    @property
    def header(self) -> int:
        return self.dispatch + VOICED_SETUP

    @property
    def nominal_hz(self) -> float:
        return self.timing.cpu_hz / self.period

    @property
    def field_bytes(self) -> int:
        return self.timing.field_cycles // self.period + FIELD_MARKS

    @property
    def slow(self) -> bool:
        return self.voiced == VOICED_SLOW

    def on(self, timing: region.Timing) -> Pace:
        return replace(self, timing=timing)

    def with_menu(self) -> Pace:
        return replace(self, player=MENU_PLAYER_CYCLES)

    @property
    def names_bytes(self) -> int:
        return self.segment * 3 // 4

    def names_cycles(self, size: int) -> int:
        plain = NAMES_CYCLES + BYTE_CYCLES * size
        return plain + plain * SAMPLE_CYCLES // self.block

    def run_cycles(self, size: int) -> int:
        blocks, rest = divmod(size, self.segment)
        lead = SAMPLE_CYCLES + self.header + LOOP_CYCLES
        woven = lead + self.block * blocks if blocks else 0
        plain = PLAIN_CYCLES + BYTE_CYCLES * rest if rest else 0
        return woven + plain + plain * SAMPLE_CYCLES // self.block


FULL: Final = Pace(VOICED, REST, 16, 2, 3500.0, 52)
HALF: Final = Pace(VOICED_SLOW, REST_SLOW, 32, 4, 1750.0, 69)
PACES: Final = (FULL, HALF)


def voiced(kind: int) -> Pace | None:
    return next((pace for pace in PACES if pace.voiced == kind), None)


def resting(kind: int) -> Pace | None:
    return next((pace for pace in PACES if pace.rest == kind), None)
