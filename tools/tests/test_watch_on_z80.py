from __future__ import annotations

import filmz80
import pytest
from consolez80 import BUTTON_1, BUTTON_2, LEFT, RELEASED, RIGHT, UP
from filmz80 import key_places, played_from

SILENCED = [15, 15, 15, 15]
TRAVEL_FIELDS = 30
SETTLED_FIELDS = 14
RED = {"sms": bytes([0x03]), "gg": bytes([0x0F, 0x00])}
BACKDROP = {"sms": 16, "gg": 32}
UNKNOWN_KIND = 0x06


@pytest.fixture(scope="module", params=filmz80.SYSTEMS)
def system(request) -> str:
    return request.param


@pytest.fixture
def television(system):
    return filmz80.opened(system)


@pytest.fixture
def paused(television, system):
    television.tap_pause(gg=system == "gg")
    return television


@pytest.fixture
def stopped(television):
    press(television, BUTTON_2)
    return television


def press(television, key: int) -> None:
    television.tap(key)
    television.play(SETTLED_FIELDS)


def is_black(television) -> bool:
    return not television.picture().any()


class TestButton1:
    def test_while_the_film_plays_it_starts_over(self, television, system):
        # Arrange
        before = played_from(television, system)

        # Act
        press(television, BUTTON_1)

        # Assert
        assert played_from(television, system) < before

    def test_while_paused_it_plays_on_from_there(self, paused, system):
        # Arrange
        before = played_from(paused, system)

        # Act
        paused.tap(BUTTON_1)

        # Assert
        assert before < played_from(paused, system) < key_places(system)[1]


class TestPause:
    def test_it_holds_the_film_where_it_is(self, paused, system):
        # Arrange
        before = played_from(paused, system)

        # Act
        heard = paused.play(5)

        # Assert
        assert (played_from(paused, system), heard, paused.levels()) == (before, [], SILENCED)

    def test_again_plays_on(self, paused, system):
        # Arrange
        before = played_from(paused, system)

        # Act
        paused.tap_pause(gg=system == "gg")

        # Assert
        assert played_from(paused, system) > before


class TestSeeking:
    @pytest.mark.parametrize(
        ("keys", "point"), [((RIGHT,), 1), ((RIGHT, RIGHT), 2), ((RIGHT, RIGHT, LEFT), 1)]
    )
    def test_left_and_right_jump_between_the_seek_points(self, television, system, keys, point):
        # Arrange
        places = [*key_places(system), (99, 0)]

        # Act
        for key in keys:
            press(television, key)

        # Assert
        assert places[point] <= played_from(television, system) < places[point + 1]

    def test_a_jump_while_paused_plays_from_the_point(self, paused, system):
        # Arrange
        press(paused, RIGHT)
        landed = played_from(paused, system)

        # Act
        paused.play(3)

        # Assert
        assert key_places(system)[1] <= landed < played_from(paused, system)

    def test_a_held_direction_travels_from_point_to_point(self, television, system):
        # Arrange
        television.pad = RELEASED & ~RIGHT

        # Act
        television.play(TRAVEL_FIELDS + 2 * SETTLED_FIELDS)

        # Assert
        assert played_from(television, system) >= key_places(system)[2]


class TestStopping:
    def test_button_2_leaves_a_black_and_silent_screen(self, stopped):
        # Arrange
        silent: list[object] = []

        # Act
        heard = stopped.play(5)

        # Assert
        assert (is_black(stopped), heard, stopped.levels()) == (True, silent, SILENCED)

    @pytest.mark.parametrize("key", [BUTTON_1, BUTTON_2])
    def test_button_1_or_2_plays_it_again_from_the_beginning(self, stopped, system, key):
        # Arrange
        stopped.tap(key)

        # Act
        stopped.play(30)

        # Assert
        assert is_black(stopped) is False
        assert played_from(stopped, system) < key_places(system)[1]

    def test_pause_plays_it_again_too(self, stopped, system):
        # Arrange
        stopped.tap_pause(gg=system == "gg")

        # Act
        stopped.play(30)

        # Assert
        assert is_black(stopped) is False

    def test_another_button_leaves_it_stopped(self, stopped):
        # Arrange
        stopped.tap(UP)

        # Act
        stopped.play(10)

        # Assert
        assert is_black(stopped) is True


class TestTheEndOfTheFilm:
    def test_it_holds_the_last_picture_then_starts_over(self, television, system):
        # Arrange
        press(television, RIGHT)
        press(television, RIGHT)
        reached = played_from(television, system)

        # Act
        places = [_place_after_a_field(television, system) for _ in range(90)]

        # Assert
        last = max(places)
        assert last > reached
        assert places.count(last) >= filmz80.baked_film(system).film.hold_fields
        assert places[-1] < key_places(system)[1]


class TestACorruptFilm:
    def test_the_screen_turns_red_and_stays_silent(self, system):
        # Arrange
        place, baked = filmz80.shelf(system), filmz80.baked_film(system)
        rom = bytearray(filmz80.shelved(place, baked))
        rom[filmz80.FILM_AT] = UNKNOWN_KIND
        television = filmz80.watching(place, bytes(rom))

        # Act
        television.play(40)

        # Assert
        at = BACKDROP[system]
        assert bytes(television.vdp.cram[at : at + len(RED[system])]) == RED[system]
        assert television.levels() == SILENCED


def _place_after_a_field(television, system: str) -> tuple[int, int]:
    television.play(1)
    return played_from(television, system)
