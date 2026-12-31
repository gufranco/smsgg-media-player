from __future__ import annotations

import struct

import pytest
from z80vdp import WHERE, Session, load

UP, DOWN, LEFT, RIGHT = 0x0001, 0x0002, 0x0004, 0x0008
BUTTON_1, BUTTON_2 = 0x0010, 0x0020
PAUSE, PLAY, STOP, BACK, AHEAD = 0x0001, 0x0002, 0x0004, 0x0008, 0x0010
SOUND, DIAG, SHOW, HIDE = 0x0020, 0x0040, 0x0080, 0x0100
MENU_FIELDS = 180
TRAVEL_FIELDS = 30
MENU_AT = WHERE + 5
TRAVEL_AT = WHERE + 6
EVERY_KEY = [UP, DOWN, LEFT, RIGHT, BUTTON_1, BUTTON_2]


@pytest.fixture(scope="module")
def built():
    return load()


def state(
    *, pressed: int = 0, held: int = 0, pause: int = 0, menu: int = 0, travel: int = 0
) -> bytes:
    return struct.pack("<HHBBB", pressed, held or pressed, pause, menu, travel)


def step(built, payload: bytes) -> tuple[int, Session]:
    session = Session(built, payload)
    session.call("_fmv_transport_step")
    return session.cpu.registers.de, session


def answer(built, routine: str, payload: bytes) -> int:
    session = Session(built, payload)
    session.call(routine)
    return session.cpu.registers.a & 1


class TestTheButtons:
    @pytest.mark.parametrize(
        ("key", "action"),
        [
            (BUTTON_1, PLAY),
            (BUTTON_2, STOP),
            (LEFT, BACK),
            (RIGHT, AHEAD),
            (UP, SOUND),
            (DOWN, DIAG),
        ],
    )
    def test_each_button_does_one_thing(self, built, key, action):
        # Arrange
        payload = state(pressed=key)

        # Act
        actions, _ = step(built, payload)

        # Assert
        assert actions & ~SHOW == action

    def test_the_pause_button_pauses(self, built):
        # Arrange
        payload = state(pause=1)

        # Act
        actions, _ = step(built, payload)

        # Assert
        assert actions == PAUSE | SHOW


class TestTheMenuTimer:
    @pytest.mark.parametrize("key", EVERY_KEY)
    def test_every_button_shows_the_menu_for_180_fields(self, built, key):
        # Arrange
        payload = state(pressed=key, menu=5)

        # Act
        actions, session = step(built, payload)

        # Assert
        assert (actions & SHOW, session.memory.read8(MENU_AT)) == (SHOW, MENU_FIELDS)

    @pytest.mark.parametrize(
        ("left", "action", "after"),
        [(MENU_FIELDS, 0, MENU_FIELDS - 1), (2, 0, 1), (1, HIDE, 0), (0, 0, 0)],
    )
    def test_it_counts_down_and_hides_once(self, built, left, action, after):
        # Arrange
        payload = state(menu=left)

        # Act
        actions, session = step(built, payload)

        # Assert
        assert (actions, session.memory.read8(MENU_AT)) == (action, after)

    def test_a_film_begins_with_the_menu_up(self, built):
        # Arrange
        session = Session(built, state(travel=9))

        # Act
        session.call("_fmv_transport_begin")

        # Assert
        shown = (session.memory.read8(MENU_AT), session.memory.read8(TRAVEL_AT))
        assert shown == (MENU_FIELDS, 0)


class TestTravelling:
    @pytest.mark.parametrize(("key", "action"), [(LEFT, BACK), (RIGHT, AHEAD)])
    def test_a_held_direction_jumps_again_every_30_fields(self, built, key, action):
        # Arrange
        payload = state(held=key, travel=TRAVEL_FIELDS - 1)

        # Act
        actions, session = step(built, payload)

        # Assert
        assert (actions, session.memory.read8(TRAVEL_AT)) == (action | SHOW, 0)

    def test_it_waits_out_the_fields_between(self, built):
        # Arrange
        payload = state(held=RIGHT, travel=3)

        # Act
        actions, session = step(built, payload)

        # Assert
        assert (actions, session.memory.read8(TRAVEL_AT)) == (0, 4)

    @pytest.mark.parametrize("payload", [state(travel=12), state(pressed=LEFT, travel=12)])
    def test_letting_go_or_pressing_again_starts_the_wait_over(self, built, payload):
        # Arrange
        begun = 0

        # Act
        _, session = step(built, payload)

        # Assert
        assert session.memory.read8(TRAVEL_AT) == begun


class TestAfterAStop:
    @pytest.mark.parametrize(
        ("payload", "woken"),
        [
            (state(pressed=BUTTON_1), 1),
            (state(pressed=BUTTON_2), 1),
            (state(pause=1), 1),
            (state(), 0),
            (state(pressed=UP), 0),
            (state(pressed=DOWN), 0),
            (state(pressed=LEFT), 0),
            (state(pressed=RIGHT), 0),
        ],
        ids=["1", "2", "pause", "nothing", "up", "down", "left", "right"],
    )
    def test_1_2_and_pause_play_again_and_nothing_else_does(self, built, payload, woken):
        # Arrange
        routine = "_fmv_transport_wakes"

        # Act
        said = answer(built, routine, payload)

        # Assert
        assert said == woken
