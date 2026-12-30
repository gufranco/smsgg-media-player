from __future__ import annotations

import pytest

from smsggmedia import pacing


class TestTheTwoRates:
    @pytest.mark.parametrize(
        ("pace", "hertz"), [(pacing.FULL, 7849.9), (pacing.HALF, 3924.9)], ids=["full", "half"]
    )
    def test_a_sample_every_two_or_four_lines_sets_the_rate(self, pace, hertz):
        # Arrange
        expected = pytest.approx(hertz, abs=0.1)

        # Act
        rate = pace.nominal_hz

        # Assert
        assert rate == expected

    @pytest.mark.parametrize("pace", pacing.PACES)
    def test_the_filter_keeps_only_what_the_rate_can_carry(self, pace):
        # Arrange
        nyquist = pace.nominal_hz / 2

        # Act
        cutoff = pace.cutoff_hz

        # Assert
        assert cutoff < nyquist

    @pytest.mark.parametrize("pace", pacing.PACES)
    def test_one_block_of_picture_takes_about_one_sample_period(self, pace):
        # Arrange
        expected = pytest.approx(pace.period, rel=0.16)

        # Act
        block = pace.block

        # Assert
        assert block == expected


class TestWhatARunCosts:
    @pytest.mark.parametrize(
        ("size", "cycles"), [(0, 0), (4, 125 + 120 + 35), (16, 76 + 134 + 10 + 525)]
    )
    def test_a_run_costs_what_the_replay_spends_on_it(self, size, cycles):
        # Arrange
        pace = pacing.FULL

        # Act
        cost = pace.run_cycles(size)

        # Assert
        assert cost == cycles

    def test_a_whole_run_and_its_tail_cost_both(self):
        # Arrange
        pace = pacing.FULL

        # Act
        cost = pace.run_cycles(20)

        # Assert
        assert cost == pace.run_cycles(16) + pace.run_cycles(4)


class TestReadingAKind:
    @pytest.mark.parametrize(
        ("kind", "pace"), [(0x0A, pacing.FULL), (0x0B, pacing.HALF), (0x02, None)]
    )
    def test_a_voiced_kind_names_its_pace(self, kind, pace):
        # Arrange
        expected = pace

        # Act
        found = pacing.voiced(kind)

        # Assert
        assert found == expected

    @pytest.mark.parametrize(
        ("kind", "pace"), [(0x0C, pacing.FULL), (0x0D, pacing.HALF), (0x01, None)]
    )
    def test_a_rest_kind_names_its_pace(self, kind, pace):
        # Arrange
        expected = pace

        # Act
        found = pacing.resting(kind)

        # Assert
        assert found == expected
