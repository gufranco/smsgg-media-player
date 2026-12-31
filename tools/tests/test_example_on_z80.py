from __future__ import annotations

import os

import pytest
from consolez80 import BUTTON_1, BUTTON_2, forked
from screenz80 import GG_COLUMNS, GG_LEFT, GG_ROWS, GG_TOP, Television
from z80vdp import ROOT

from smsggmedia import console

REQUIRED_ENV = "SMSGGMEDIA_EXAMPLE_REQUIRED"
GAMES = {name: ROOT / "build" / f"example-{name}.sms" for name in ("plain", "gg", "menu")}
FIRST_LETTER = 32
OPENING_FIELDS = 60
FILM_FIELDS = 180
SETTLED_FIELDS = 20
TITLE = ["SMSGG MEDIA PLAYER", "CUTSCENE EXAMPLE"]
PLAY = "PRESS 1 TO PLAY"
REPLAY = "PRESS 1 TO REPLAY"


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


@pytest.fixture
def film(game) -> Television:
    game.tap(BUTTON_1)
    game.play(SETTLED_FIELDS)
    return game


def letters(television: Television) -> list[str]:
    base = television.base()
    cells = television.vdp.vram[base : base + console.VISIBLE_ROWS * console.ROW_BYTES : 2]
    text = "".join(chr(cell + FIRST_LETTER) for cell in cells)
    columns = len(text) // console.VISIBLE_ROWS
    rows = [text[start : start + columns] for start in range(0, len(text), columns)]
    if television.vdp.gg:
        window = slice(GG_LEFT, GG_LEFT + GG_COLUMNS)
        rows = [row[window] for row in rows[GG_TOP : GG_TOP + GG_ROWS]]
    return [row.strip() for row in rows if row.strip()]


class TestTheCutscene:
    def test_the_game_opens_on_its_own_title_and_waits(self, game):
        # Arrange
        fields = FILM_FIELDS

        # Act
        game.play(fields)

        # Assert
        assert letters(game) == [*TITLE, PLAY]

    def test_button_1_plays_the_film(self, game):
        # Arrange
        title = letters(game)

        # Act
        game.tap(BUTTON_1)
        game.play(SETTLED_FIELDS)

        # Assert
        assert (title, PLAY in letters(game)) == ([*TITLE, PLAY], False)

    def test_a_button_ends_it_and_the_game_draws_its_own_title(self, film):
        # Arrange
        playing = REPLAY in letters(film)

        # Act
        film.tap(BUTTON_2)
        film.play(SETTLED_FIELDS)

        # Assert
        assert (playing, letters(film)) == (False, [*TITLE, REPLAY, "CUTSCENE SKIPPED"])

    def test_left_alone_it_reaches_the_end_and_says_so(self, film):
        # Arrange
        fields = FILM_FIELDS

        # Act
        film.play(fields)

        # Assert
        assert letters(film) == [*TITLE, REPLAY, "CUTSCENE FINISHED"]

    def test_button_1_plays_it_again(self, film):
        # Arrange
        film.tap(BUTTON_2)
        film.play(SETTLED_FIELDS)

        # Act
        film.tap(BUTTON_1)
        film.play(SETTLED_FIELDS)

        # Assert
        assert REPLAY not in letters(film)


class TestTheCutsceneWithTheMenuAndWithoutSound:
    def test_the_viewer_gets_the_menu_and_the_psg_is_never_touched(self):
        # Arrange
        television = inserted("menu")
        television.tap(BUTTON_1)
        television.play(OPENING_FIELDS)

        # Act
        clock = television.menu()[3]

        # Assert
        assert clock.rstrip().endswith("/ 00:02")
        assert television.sounds == []
