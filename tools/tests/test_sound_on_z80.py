from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from consolez80 import BUTTON_2, FIELD, LEFT, UP, Console, Heard, forked, playing, sounded_film
from z80vdp import CYCLES_PER_LINE, load, load_gg

BUILD = Path(__file__).resolve().parents[2] / "build"
LISTED = {"sms": BUILD / "main.sym", "gg": BUILD / "gg" / "main.sym"}
SYMBOL_FIELDS = 4
CODE_AREA = "0"
MOST_LINES_APART = 8
MOST_GAP = MOST_LINES_APART * CYCLES_PER_LINE
MENU_DRAWN_FIELDS = 30
FIELDS_A_SECOND = 60
MENU_SHOWN_FIELDS = 170
MOST_QUIET_SHARE = 0.1
SILENCED = [15, 15, 15, 15]


@pytest.fixture(scope="module", params=["sms", "gg"])
def system(request) -> str:
    return request.param


@pytest.fixture(scope="module")
def built(system) -> tuple[bytes, int]:
    rom, names = load_gg() if system == "gg" else load()
    offsets = module_offsets(LISTED[system])
    return rom, names["_main"] - offsets["_main"] + offsets["_movie_menu"]


@pytest.fixture(scope="module")
def rom(built) -> bytes:
    return with_menu(built, on=False)


@pytest.fixture(scope="module")
def started(rom) -> Console:
    return playing(rom, sounded_film())


@pytest.fixture
def console(started) -> Console:
    return forked(started)


def module_offsets(listing: Path) -> dict[str, int]:
    rows = [line.split() for line in listing.read_text().splitlines()]
    return {
        row[1]: int(row[2], 16) for row in rows if len(row) == SYMBOL_FIELDS and row[0] == CODE_AREA
    }


def with_menu(built: tuple[bytes, int], *, on: bool) -> bytes:
    rom, flag = built
    return rom[:flag] + bytes([on]) + rom[flag + 1 :]


def samples(heard: list[Heard]) -> list[Heard]:
    return [each for each in heard if each.is_sample]


class TestAFilmWithSound:
    def test_samples_never_fall_eight_lines_apart(self, console):
        # Arrange
        console.play(1)

        # Act
        heard = console.play(6)

        # Assert
        gaps = np.diff([each.at for each in heard])
        assert gaps.max() <= MOST_GAP

    def test_up_silences_every_channel_and_up_again_brings_the_sound_back(self, console):
        # Arrange
        console.tap(UP)
        muted, levels = console.play(3), console.levels()

        # Act
        console.tap(UP)

        # Assert
        assert (muted, levels) == ([], SILENCED)
        assert len(samples(console.play(1))) > 100

    def test_a_pause_is_silent_until_it_ends(self, console, system):
        # Arrange
        console.tap_pause(gg=system == "gg")
        paused, levels = console.play(3), console.levels()

        # Act
        console.tap_pause(gg=system == "gg")

        # Assert
        assert (paused, levels) == ([], SILENCED)
        assert len(samples(console.play(1))) > 100

    def test_button_2_stops_the_sound_with_the_picture(self, console):
        # Arrange
        console.tap(BUTTON_2)

        # Act
        heard = console.play(4)

        # Assert
        assert (heard, console.levels()) == ([], SILENCED)

    def test_a_jump_is_silent_until_the_point_plays(self, console):
        # Arrange
        before = len(console.sounds)

        # Act
        console.tap(LEFT)
        console.play(20)

        # Assert
        values = [each.value for each in console.sounds[before:]]
        quiet = values.index(0xFF)
        opening = [each.value for each in console.sounds[before + quiet :] if each.is_sample][:3]
        assert values[quiet - 3 : quiet + 1] == [0x9F, 0xBF, 0xDF, 0xFF]
        assert opening == [0x90, 0xB1, 0xD2]

    def test_a_stream_the_player_cannot_read_ends_in_silence(self, rom):
        # Arrange
        console = playing(rom, sounded_film(spoiled_at=3))

        # Act
        console.play(20)

        # Assert
        assert console.play(3) == []
        assert console.levels() == SILENCED


@pytest.fixture(scope="module")
def menued(built) -> Console:
    console = playing(with_menu(built, on=True), sounded_film())
    console.play(MENU_DRAWN_FIELDS)
    return console


class TestAFilmWithTheMenu:
    def test_the_clock_ticking_leaves_most_of_a_second_of_sound(self, menued):
        # Arrange
        console = forked(menued)

        # Act
        heard = console.play(FIELDS_A_SECOND)

        # Assert
        quiet = [gap for gap in np.diff([each.at for each in heard]) if gap > MOST_GAP]
        assert sum(quiet) <= MOST_QUIET_SHARE * FIELDS_A_SECOND * FIELD

    def test_a_hidden_menu_costs_no_sound(self, menued):
        # Arrange
        console = forked(menued)
        console.play(MENU_SHOWN_FIELDS)

        # Act
        heard = console.play(6)

        # Assert
        gaps = np.diff([each.at for each in heard])
        assert gaps.max() <= MOST_GAP
