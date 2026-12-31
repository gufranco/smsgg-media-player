from __future__ import annotations

import os

import pytest
from consolez80 import BUTTON_1, BUTTON_2, forked
from screenz80 import Television
from z80vdp import ROOT

from smsggmedia import console

REQUIRED_ENV = "SMSGGMEDIA_EXAMPLE_REQUIRED"
GAMES = {name: ROOT / "build" / f"example-{name}.sms" for name in ("plain", "gg", "menu")}
FIRST_LETTER = 32
OPENING_FIELDS = 60
FILM_FIELDS = 180
SETTLED_FIELDS = 20
PROMPT = "PRESS 1 TO REPLAY"


def inserted(name: str) -> Television:
    game = GAMES[name]
    if game.exists():
        television = Television(game.read_bytes(), gg=name == "gg")
        television.play(OPENING_FIELDS)
        return television
    message = f"{game.name} is not built; tools/scripts/rom_gate.sh builds it"
    if os.environ.get(REQUIRED_ENV) == "1":
        pytest.fail(message)
    pytest.skip(message)


@pytest.fixture(scope="module", params=["plain", "gg"])
def started(request) -> Television:
    return inserted(request.param)


@pytest.fixture
def game(started) -> Television:
    return forked(started)


def letters(television: Television) -> str:
    base = television.base()
    cells = television.vdp.vram[base : base + console.VISIBLE_ROWS * console.ROW_BYTES : 2]
    return "".join(chr(cell + FIRST_LETTER) for cell in cells)


class TestTheCutscene:
    def test_a_button_ends_it_and_the_game_draws_its_own_title(self, game):
        # Arrange
        playing = PROMPT in letters(game)

        # Act
        game.tap(BUTTON_2)
        game.play(SETTLED_FIELDS)

        # Assert
        shown = letters(game)
        assert (playing, PROMPT in shown, "CUTSCENE SKIPPED" in shown) == (False, True, True)

    def test_left_alone_it_reaches_the_end_and_says_so(self, game):
        # Arrange
        fields = FILM_FIELDS

        # Act
        game.play(fields)

        # Assert
        assert "CUTSCENE FINISHED" in letters(game)

    def test_button_1_plays_it_again(self, game):
        # Arrange
        game.tap(BUTTON_2)
        game.play(SETTLED_FIELDS)

        # Act
        game.tap(BUTTON_1)
        game.play(SETTLED_FIELDS)

        # Assert
        assert PROMPT not in letters(game)


class TestTheCutsceneWithTheMenuAndWithoutSound:
    def test_the_viewer_gets_the_menu_and_the_psg_is_never_touched(self):
        # Arrange
        television = inserted("menu")

        # Act
        clock = television.menu()[3]

        # Assert
        assert clock.rstrip().endswith("/ 00:02")
        assert television.sounds == []
