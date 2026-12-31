from __future__ import annotations

from itertools import pairwise

import filmz80
import pytest
from consolez80 import DOWN

DIAG_ROWS = 9
BLANK_FLOOR = 16
PAST_FOUR_DIGITS = 40_000
FIELDS_A_SECOND = 60
DRAWN_FIELDS = 30
PAST_A_SECOND = 45
TWO_SECONDS = 2 * FIELDS_A_SECOND
LABELS = [
    ("WIDTH", "HIGH"),
    ("FPS", "HOLD"),
    ("REUSE", "NOISE"),
    ("KEYS", "ROM"),
    ("HZ", "TILES"),
    ("FRAME", "OF"),
    ("KEY", "BANK"),
    ("UPDATE", "PEAK"),
    ("OVER", "SPARE"),
]


@pytest.fixture(scope="module", params=filmz80.SYSTEMS)
def system(request) -> str:
    return request.param


@pytest.fixture(scope="module")
def diagnosed(system):
    television = filmz80.opened(system)
    television.tap(DOWN)
    television.play(PAST_A_SECOND)
    return television


def spares_sampled(television, system: str, fields: int) -> list[int]:
    sampler = filmz80.shelf(system).names["_fmv_diag_spare"]
    end = television.cpu.cycles + fields * television.timing.field_cycles
    sampled = []
    while television.cpu.cycles < end:
        if television.cpu.registers.pc == sampler:
            sampled.append(television.cpu.registers.a)
        television.step()
    return sampled


def readings(television) -> dict[str, int]:
    words = " ".join(television.panel(top=0, rows=DIAG_ROWS)).split()
    return dict(zip(words[::2], (int(word) for word in words[1::2]), strict=True))


class TestTheDiagnostics:
    def test_every_row_carries_its_two_names(self, diagnosed):
        # Arrange
        rows = diagnosed.panel(top=0, rows=DIAG_ROWS)

        # Act
        names = [tuple(word for word in row.split() if word.isalpha()) for row in rows]

        # Assert
        assert names == LABELS

    def test_the_facts_are_the_ones_the_film_carries(self, diagnosed, system):
        # Arrange
        film = filmz80.baked_film(system).film
        facts = film.facts

        # Act
        read = readings(diagnosed)

        # Assert
        fixed = {name: read[name] for name in ("WIDTH", "HIGH", "FPS", "HOLD", "REUSE", "NOISE")}
        assert fixed == {
            "WIDTH": facts.width,
            "HIGH": facts.height,
            "FPS": facts.fps,
            "HOLD": facts.slot,
            "REUSE": facts.reuse,
            "NOISE": facts.noise,
        }
        assert (read["KEYS"], read["ROM"], read["HZ"], read["TILES"], read["OF"]) == (
            len(film.keys),
            facts.rom,
            facts.audio_hz,
            facts.tiles,
            film.frames,
        )

    def test_the_live_figures_follow_playback(self, diagnosed, system):
        # Arrange
        slot = filmz80.baked_film(system).film.facts.slot

        # Act
        read = readings(diagnosed)

        # Assert
        assert (read["KEY"], read["OVER"]) == (1, 0)
        assert (read["BANK"], read["UPDATE"]) == (filmz80.FIRST_BANK, slot)
        assert read["FRAME"] == pytest.approx(FIELDS_A_SECOND / slot, abs=1)
        assert slot <= read["PEAK"] <= 2 * slot

    def test_the_spare_lines_are_the_fewest_of_every_field(self, system):
        # Arrange
        television = filmz80.opened(system)
        television.tap(DOWN)

        # Act
        sampled = spares_sampled(television, system, TWO_SECONDS)

        # Assert
        assert len(sampled) == pytest.approx(TWO_SECONDS, abs=1)
        assert readings(television)["SPARE"] in sampled

    def test_a_count_past_four_digits_reads_9999(self, system):
        # Arrange
        place = filmz80.shelf(system)
        rom = filmz80.shelved(place, filmz80.baked_film(system), frames=PAST_FOUR_DIGITS)
        television = filmz80.watching(place, rom)
        television.play(filmz80.OPENING_FIELDS)

        # Act
        television.tap(DOWN)
        television.play(DRAWN_FIELDS)

        # Assert
        assert readings(television)["OF"] == 9999

    def test_their_accesses_keep_the_blanking_floor(self, system):
        # Arrange
        television = filmz80.opened(system)
        television.touched.clear()

        # Act
        television.tap(DOWN)
        television.play(DRAWN_FIELDS)

        # Assert
        assert min(after - before for before, after in pairwise(television.touched)) >= BLANK_FLOOR

    def test_down_again_takes_them_off_the_film(self, system):
        # Arrange
        television = filmz80.opened(system)
        television.tap(DOWN)
        television.play(DRAWN_FIELDS)

        # Act
        television.tap(DOWN)
        television.play(DRAWN_FIELDS)

        # Assert
        assert set("".join(television.panel(top=0, rows=DIAG_ROWS))) == {"?"}
