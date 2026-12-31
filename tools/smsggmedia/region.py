from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Final

CYCLES_PER_LINE: Final = 228
DOTS_PER_LINE: Final = 342


@dataclass(frozen=True, slots=True)
class Timing:
    name: str
    cpu_hz: int
    lines: int
    first_repeated: int
    second_pass: int
    square_pixel_hz: float

    @property
    def field_cycles(self) -> int:
        return self.lines * CYCLES_PER_LINE

    @property
    def field_rate(self) -> Fraction:
        return Fraction(self.cpu_hz, self.field_cycles)

    @property
    def field_hz(self) -> float:
        return self.cpu_hz / self.field_cycles

    @property
    def repeated_lines(self) -> int:
        return self.second_pass - self.first_repeated

    @property
    def pixel_aspect(self) -> float:
        return self.square_pixel_hz * CYCLES_PER_LINE / (self.cpu_hz * DOTS_PER_LINE)

    def counter(self, line: int) -> int:
        within = line % self.lines
        return within if within < self.second_pass else within - self.repeated_lines


NTSC: Final = Timing(
    name="ntsc",
    cpu_hz=3_579_545,
    lines=262,
    first_repeated=0xD5,
    second_pass=0xDB,
    square_pixel_hz=135_000_000 / 22,
)
PAL: Final = Timing(
    name="pal",
    cpu_hz=3_546_893,
    lines=313,
    first_repeated=0xBA,
    second_pass=0xF3,
    square_pixel_hz=7_375_000.0,
)
REGIONS: Final = {each.name: each for each in (NTSC, PAL)}
