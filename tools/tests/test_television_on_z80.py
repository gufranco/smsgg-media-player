from __future__ import annotations

import filmz80
import numpy as np
import pytest
from consolez80 import DOWN
from z80vdp import CYCLES_PER_LINE

from smsggmedia import region

FIRST_BLANK_LINE = 192
MOST_LINES_APART = 9
SECONDS_WATCHED = 2.5
BOOT_FIELDS = 40
TAP_FIELDS = 4
DIAG_ROWS = 9
SAMPLES_A_SECOND = 7_800
STANDARDS = [("sms", region.NTSC), ("gg", region.NTSC), ("sms", region.PAL)]


@pytest.fixture(scope="module", params=STANDARDS, ids=lambda each: f"{each[0]}-{each[1].name}")
def television(request):
    system, timing = request.param
    place = filmz80.shelf(system)
    baked = filmz80.baked_film(system, field=timing.name)
    shown = filmz80.watching(place, filmz80.shelved(place, baked), timing=timing)
    shown.play(BOOT_FIELDS)
    shown.painted.clear()
    shown.tap(DOWN)
    shown.play(round(SECONDS_WATCHED * timing.field_hz) - BOOT_FIELDS - TAP_FIELDS)
    return shown


def diagnosed(television, name: str) -> int:
    words = " ".join(television.panel(top=0, rows=DIAG_ROWS)).split()
    return int(words[words.index(name) + 1])


class TestAFilmOnEachTelevision:
    def test_the_clock_keeps_real_time(self, television):
        # Arrange
        text_row = 3

        # Act
        text = television.menu()[text_row].replace(" ", "")

        # Assert
        assert text == ">00:02/00:03"

    def test_no_field_is_missed(self, television):
        # Arrange
        missed = "OVER"

        # Act
        count = diagnosed(television, missed)

        # Assert
        assert count == 0

    def test_every_palette_write_lands_in_the_vertical_blank(self, television):
        # Arrange
        lines = television.painted

        # Act
        earliest = min(lines)

        # Assert
        assert earliest >= FIRST_BLANK_LINE

    def test_samples_arrive_at_the_rate_the_film_was_baked_for(self, television):
        # Arrange
        timing = television.timing
        fields = round(timing.field_hz / 2)

        # Act
        heard = television.play(fields)

        # Assert
        gaps = np.diff([each.at for each in heard if each.is_sample])
        assert gaps.max() <= MOST_LINES_APART * CYCLES_PER_LINE
        assert 2 * len(gaps) == pytest.approx(SAMPLES_A_SECOND, rel=0.05)
