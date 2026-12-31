from __future__ import annotations

from dataclasses import dataclass, field
from itertools import pairwise

import pytest
from replayz80 import (
    HALT,
    NOWHERE,
    RETURN,
    SOUND_PORT,
    STACK,
    STEP_LIMIT,
    V_COUNTER,
    WINDOW,
    cursor_of,
)
from z80 import Cpu, Memory
from z80vdp import CYCLES_PER_LINE, LINES_PER_FIELD, counter, load, load_gg

from smsggmedia import pacing, region, weave

BUILDS = {"sms": load, "gg": load_gg}
VALUES = bytes(range(0x90, 0x9C))
TARGET_LINE = 40
SPACING_SLACK = 4
END_OF_STREAM = 0x00


@dataclass(slots=True)
class Raster:
    line: int
    phase: int = 0
    clock: Cpu | None = None
    sounds: list[tuple[int, int]] = field(default_factory=list)
    elsewhere: list[int] = field(default_factory=list)

    def read(self, address: int) -> int:
        if self.clock is None or address & 0xFF != V_COUNTER:
            return 0xFF
        return counter(self.line + (self.clock.cycles + self.phase) // CYCLES_PER_LINE)

    def write(self, address: int, value: int) -> None:
        if self.clock is None:
            return
        if address & 0xFF == SOUND_PORT:
            self.sounds.append((self.clock.cycles, value))
        else:
            self.elsewhere.append(address & 0xFF)


@dataclass(frozen=True, slots=True)
class Rested:
    raster: Raster
    memory: Memory
    names: dict[str, int]
    cycles: int

    def lines(self) -> list[float]:
        start = self.raster.phase
        return [self.raster.line + (at + start) / CYCLES_PER_LINE for at, _ in self.raster.sounds]

    def values(self) -> list[int]:
        return [value for _, value in self.raster.sounds]


def rest(
    built,
    data: bytes,
    *,
    line: int,
    blank_after: int,
    blank: bool = False,
    muted: bool = False,
    phase: int = 0,
) -> Rested:
    rom, names = built
    image = bytearray(0x10000)
    image[:WINDOW] = rom[:WINDOW]
    image[WINDOW : WINDOW + len(data)] = data
    image[RETURN] = HALT
    image[STACK : STACK + 2] = RETURN.to_bytes(2, "little")
    image[names["_movie_cursor"] : names["_movie_cursor"] + 2] = WINDOW.to_bytes(2, "little")
    image[names["_movie_voice_port"]] = NOWHERE if muted else SOUND_PORT
    image[names["_VDPBlank"]] = int(blank)
    memory = Memory(image=bytes(image))
    raster = Raster(line, phase)
    cpu = Cpu("z80", memory, ports=raster)
    cpu.reset()
    cpu.registers.pc, cpu.registers.sp = names["_movie_rest"], STACK
    raster.clock = cpu
    for _ in range(STEP_LIMIT):
        if cpu.halted:
            return Rested(raster, memory, names, cpu.cycles)
        before = cpu.cycles
        cpu.step()
        if before < blank_after <= cpu.cycles:
            memory.write8(names["_VDPBlank"], 1)
    pytest.fail(f"the rest did not return within {STEP_LIMIT} steps")
    return Rested(raster, memory, names, cpu.cycles)


def resting(pace: pacing.Pace, line: int = TARGET_LINE) -> bytes:
    return bytes([pace.rest, len(VALUES), line]) + VALUES + bytes([END_OF_STREAM])


@pytest.fixture(params=sorted(BUILDS))
def built(request):
    return BUILDS[request.param]()


@pytest.fixture(params=pacing.PACES, ids=["full", "half"])
def pace(request) -> pacing.Pace:
    return request.param


@pytest.fixture
def field_end() -> int:
    return 150 * CYCLES_PER_LINE


class TestTheRestOfAField:
    def test_every_sample_plays_in_order(self, built, pace, field_end):
        # Arrange
        data = resting(pace)

        # Act
        played = rest(built, data, line=TARGET_LINE - 5, blank_after=field_end)

        # Assert
        assert played.values() == list(VALUES)

    @pytest.mark.parametrize("phase", range(0, 60, 7))
    def test_the_first_plays_on_the_line_the_baker_named(self, built, pace, field_end, phase):
        # Arrange
        data = resting(pace)

        # Act
        played = rest(built, data, line=TARGET_LINE - 5, blank_after=field_end, phase=phase)

        # Assert
        assert int(played.lines()[0]) == TARGET_LINE

    def test_they_are_one_period_apart(self, built, pace, field_end):
        # Arrange
        data = resting(pace)

        # Act
        played = rest(built, data, line=TARGET_LINE - 5, blank_after=field_end)

        # Assert
        gaps = [later - earlier for (earlier, _), (later, _) in pairwise(played.raster.sounds)]
        assert all(abs(gap - pace.period) <= SPACING_SLACK for gap in gaps)

    def test_a_late_player_skips_the_samples_whose_time_has_passed(self, built, pace, field_end):
        # Arrange
        late = TARGET_LINE + 3 * pace.lines

        # Act
        played = rest(built, resting(pace), line=late, blank_after=field_end)

        # Assert
        assert played.values() == list(VALUES[3:])

    def test_a_player_past_the_last_sample_plays_none(self, built, pace, field_end):
        # Arrange
        late = TARGET_LINE + len(VALUES) * pace.lines

        # Act
        played = rest(built, resting(pace), line=late, blank_after=field_end)

        # Assert
        assert played.values() == []

    def test_it_returns_when_the_blank_begins(self, built, pace, field_end):
        # Arrange
        data = resting(pace)

        # Act
        played = rest(built, data, line=TARGET_LINE - 5, blank_after=field_end)

        # Assert
        assert 0 <= played.cycles - field_end <= CYCLES_PER_LINE

    def test_the_blank_cuts_the_samples_short(self, built, pace):
        # Arrange
        early = 7 * CYCLES_PER_LINE + pace.period

        # Act
        played = rest(built, resting(pace), line=TARGET_LINE - 5, blank_after=early)

        # Assert
        assert played.values() == list(VALUES[: len(played.values())])
        assert len(played.values()) < len(VALUES)

    def test_the_cursor_moves_past_them_even_when_cut_short(self, built, pace, field_end):
        # Arrange
        data = resting(pace)

        # Act
        played = rest(built, data, line=TARGET_LINE, blank_after=field_end, blank=True)

        # Assert
        assert cursor_of(played.memory, played.names) == WINDOW + len(data) - 1

    def test_a_blank_already_seen_is_taken_up_at_once(self, built, pace, field_end):
        # Arrange
        data = resting(pace)

        # Act
        played = rest(built, data, line=TARGET_LINE, blank_after=field_end, blank=True)

        # Assert
        assert (played.values(), played.memory.read8(played.names["_VDPBlank"])) == ([], 0)

    def test_a_muted_rest_writes_only_to_a_port_with_no_effect(self, built, pace, field_end):
        # Arrange
        data = resting(pace)

        # Act
        played = rest(built, data, line=TARGET_LINE - 5, blank_after=field_end, muted=True)

        # Assert
        assert (played.values(), set(played.raster.elsewhere)) == ([], {NOWHERE})


class TestAFieldWithoutARest:
    def test_a_silent_film_waits_for_the_blank(self, built, field_end):
        # Arrange
        data = bytes([END_OF_STREAM])

        # Act
        played = rest(built, data, line=TARGET_LINE, blank_after=field_end)

        # Assert
        assert (played.values(), played.cycles >= field_end) == ([], True)

    def test_it_leaves_the_cursor_where_it_was(self, built, field_end):
        # Arrange
        data = bytes([END_OF_STREAM])

        # Act
        played = rest(built, data, line=TARGET_LINE, blank_after=field_end)

        # Assert
        assert cursor_of(played.memory, played.names) == WINDOW


class TestTheCounterOfTheRaster:
    @pytest.mark.parametrize("line", [weave.FIRST_LINE, 212, 225, 261, 262, 454])
    def test_the_baker_names_lines_as_the_console_counts_them(self, line):
        # Arrange
        expected = counter(line % LINES_PER_FIELD)

        # Act
        named = region.NTSC.counter(line)

        # Assert
        assert named == expected
