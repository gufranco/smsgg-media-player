from __future__ import annotations

from itertools import pairwise

import filmz80
import pytest
from consolez80 import UP

from smsggmedia import capture

MENU_FIELDS = 180
FIELDS_A_SECOND = 60
DRAWN_FIELDS = 8
BLANK_FLOOR = 16
HELD_AT, HELD_BYTES = 0xD000, 0x0E00
EDGE = {"sms": "_" * 32, "gg": "_" * 20}
CLOCKS = {
    "sms": "  {icon}    {mute}      {at} / 00:03  ",
    "gg": " {icon} {mute} {at}/00:03 ",
}
BARS = {"sms": (2, 28), "gg": (1, 18)}


@pytest.fixture(scope="module", params=filmz80.SYSTEMS)
def system(request) -> str:
    return request.param


@pytest.fixture
def television(system):
    return filmz80.opened(system)


@pytest.fixture(scope="module")
def film_alone(system) -> list[bytes]:
    played = capture.replay_fields(filmz80.baked_film(system).blob)
    return [frame.tobytes() for frame in played.fields]


def clock_row(system: str, *, icon: str, at: str, mute: str = "    ") -> str:
    return CLOCKS[system].format(icon=icon, mute=mute, at=at)


def opened_with(system: str, **figures: int):
    place = filmz80.shelf(system)
    television = filmz80.watching(
        place, filmz80.shelved(place, filmz80.baked_film(system), **figures)
    )
    television.play(filmz80.OPENING_FIELDS)
    return television


def bar_of(television, system: str) -> str:
    margin, cells = BARS[system]
    return television.menu()[1][margin : margin + cells]


def knob(row: str) -> int:
    return row.index("O")


class TestTheMenuWhileTheFilmPlays:
    def test_it_reads_edge_bar_panel_clock_panel(self, television, system):
        # Arrange
        margin, cells = BARS[system]

        # Act
        edge, bar, middle, clock, last = television.menu()

        # Assert
        inside = bar[margin : margin + cells]
        assert (edge, middle, last) == (EDGE[system], " " * len(edge), " " * len(edge))
        assert clock == clock_row(system, icon=">", at="00:00")
        assert inside == "#" * knob(inside) + "O" + "-" * (cells - knob(inside) - 2) + ")"

    def test_the_clock_and_the_knob_move_with_the_film(self, television, system):
        # Arrange
        before = knob(television.menu()[1])

        # Act
        television.play(60)

        # Assert
        after = television.menu()
        assert after[3] == clock_row(system, icon=">", at="00:01")
        assert knob(after[1]) > before

    def test_sound_off_reads_mute(self, television, system):
        # Arrange
        television.tap(UP)

        # Act
        television.play(DRAWN_FIELDS)

        # Assert
        assert television.menu()[3] == clock_row(system, icon=">", at="00:00", mute="MUTE")

    def test_it_hides_after_three_seconds_and_the_film_is_whole(self, television, film_alone):
        # Arrange
        shown = [row for row in television.menu() if "?" not in row]

        # Act
        television.play(MENU_FIELDS + DRAWN_FIELDS)

        # Assert
        assert (len(shown), set("".join(television.menu()))) == (5, {"?"})
        assert television.picture().tobytes() in film_alone

    def test_its_accesses_keep_the_blanking_floor(self, television):
        # Arrange
        television.touched.clear()

        # Act
        television.play(30)

        # Assert
        assert min(after - before for before, after in pairwise(television.touched)) >= BLANK_FLOOR


class TestTheLengthOfAFilm:
    @pytest.mark.parametrize(
        ("seconds", "shown"),
        [(59, "00:59"), (60, "01:00"), (725, "12:05"), (5999, "99:59"), (6000, "99:59")],
    )
    def test_it_reads_minutes_and_seconds_and_holds_at_the_last_one(self, system, seconds, shown):
        # Arrange
        television = opened_with(system, seconds=seconds)

        # Act
        clock = television.menu()[3]

        # Assert
        assert clock.split("/")[1].strip() == shown

    def test_the_knob_waits_at_the_first_cell_of_a_long_film(self, system):
        # Arrange
        cells = BARS[system][1]

        # Act
        television = opened_with(system, fields=100_000)

        # Assert
        assert bar_of(television, system) == "O" + "-" * (cells - 2) + ")"

    def test_the_knob_stops_at_the_last_cell(self, system):
        # Arrange
        cells = BARS[system][1]
        television = opened_with(system, fields=FIELDS_A_SECOND + 1)

        # Act
        television.play(FIELDS_A_SECOND)

        # Assert
        assert bar_of(television, system) == "#" * (cells - 1) + "O"


class TestTheMenuWhilePaused:
    def test_it_shows_the_pause_mark(self, television, system):
        # Arrange
        television.tap_pause(gg=system == "gg")

        # Act
        television.play(2)

        # Assert
        assert television.menu()[3] == clock_row(system, icon="=", at="00:00")

    def test_it_hides_over_the_still_picture_and_a_button_brings_it_back(
        self, television, system, film_alone
    ):
        # Arrange
        television.tap_pause(gg=system == "gg")
        television.play(MENU_FIELDS + 2)
        still = television.picture().tobytes()

        # Act
        television.tap(UP)

        # Assert
        assert still in film_alone
        assert television.menu()[3] == clock_row(system, icon="=", at="00:00", mute="MUTE")


class TestAFilmBakedWithoutTheMenu:
    def test_nothing_is_drawn_over_it_and_its_memory_is_left_alone(self, system, film_alone):
        # Arrange
        television = filmz80.opened(system, menu=False)

        # Act
        television.tap(UP)

        # Assert
        copied = bytes(television.memory.read8(HELD_AT + at) for at in range(HELD_BYTES))
        assert television.picture().tobytes() in film_alone
        assert copied == bytes(len(copied))
