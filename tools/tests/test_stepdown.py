from __future__ import annotations

from collections.abc import Callable

import pytest

from smsggmedia import pacing, stepdown

Rung = stepdown.Rung
HALF = pacing.HALF


def banks_at(rung: stepdown.Rung) -> int:
    return round(rung.fps) - (2 if rung.silent else 0)


class TestRungs:
    def test_half_the_sound_rate_comes_first_then_slower_pictures_then_silence(self):
        # Arrange
        settled = 10.0

        # Act
        steps = stepdown.rungs(settled, sound=True)

        # Assert
        assert steps == [
            Rung(10.0, False, HALF),
            Rung(8.0, False, HALF),
            Rung(6.0, False, HALF),
            Rung(5.0, False, HALF),
            Rung(4.0, False, HALF),
            Rung(3.0, False, HALF),
            Rung(3.0, True),
        ]

    def test_a_silent_film_steps_down_the_rate_alone(self):
        # Arrange
        settled = 5.0

        # Act
        steps = stepdown.rungs(settled, sound=False)

        # Assert
        assert steps == [Rung(4.0, True), Rung(3.0, True)]

    def test_at_the_slowest_rate_sound_is_halved_before_it_is_dropped(self):
        # Arrange
        settled = 3.0

        # Act
        steps = stepdown.rungs(settled, sound=True)

        # Assert
        assert steps == [Rung(3.0, False, HALF), Rung(3.0, True)]

    def test_a_silent_film_at_the_slowest_rate_has_nowhere_to_go(self):
        # Arrange
        settled = 3.0

        # Act
        steps = stepdown.rungs(settled, sound=False)

        # Assert
        assert steps == []


class TestSearch:
    def test_the_best_rung_that_fits_is_chosen(self):
        # Arrange
        steps = stepdown.rungs(12.0, sound=True)

        # Act
        found = stepdown.search(steps, banks_at, lambda banks: banks <= 5)

        # Assert
        assert found == (Rung(5.0, False, HALF), 5)

    def test_dropping_sound_is_the_last_resort(self):
        # Arrange
        steps = stepdown.rungs(12.0, sound=True)

        # Act
        found = stepdown.search(steps, banks_at, lambda banks: banks <= 1)

        # Assert
        assert found == (Rung(3.0, True), 1)

    def test_nothing_fitting_finds_nothing(self):
        # Arrange
        steps = stepdown.rungs(12.0, sound=True)

        # Act
        found = stepdown.search(steps, banks_at, lambda banks: banks <= 0)

        # Assert
        assert found is None

    def test_each_rung_is_baked_at_most_once(self):
        # Arrange
        steps = stepdown.rungs(12.0, sound=True)
        baked: list[stepdown.Rung] = []

        def bake(rung: stepdown.Rung) -> int:
            baked.append(rung)
            return banks_at(rung)

        # Act
        stepdown.search(steps, bake, lambda banks: banks <= 4)

        # Assert
        assert len(baked) == len(set(baked))


class TestDescribing:
    @pytest.mark.parametrize(
        ("pace", "banks", "expected"),
        [
            (pacing.FULL, 62, "stepped down to 8 fps to fit 62 banks"),
            (pacing.HALF, 62, "stepped down to 8 fps with 3925 Hz sound to fit 62 banks"),
            (None, 1, "stepped down to 8 fps without sound to fit 1 bank"),
        ],
    )
    def test_it_names_the_rate_and_what_happened_to_the_sound(self, pace, banks, expected):
        # Arrange
        rung = Rung(8.0, pace is None, HALF)

        # Act
        said = stepdown.describe(rung, pace=pace, banks=banks)

        # Assert
        assert said == expected


CANDIDATES = (0.008, 0.004, 0.002, 0.001)
BANKS_AT_REUSE = {0.008: 1, 0.004: 3, 0.002: 4}


def recording_bakes() -> tuple[list[float], Callable[[float], int]]:
    baked: list[float] = []

    def bake(reuse: float) -> int:
        baked.append(reuse)
        return BANKS_AT_REUSE[reuse]

    return baked, bake


class TestCoarsened:
    def test_an_overrun_is_baked_again_coarser_until_one_fits(self):
        # Arrange
        baked, bake = recording_bakes()

        # Act
        result = stepdown.coarsened(
            4, tried=0.002, candidates=CANDIDATES, attempt=bake, fits=lambda banks: banks <= 1
        )

        # Assert
        assert (result, baked) == (1, [0.004, 0.008])

    def test_a_bake_that_fits_is_kept_without_another(self):
        # Arrange
        baked, bake = recording_bakes()

        # Act
        result = stepdown.coarsened(
            4, tried=0.002, candidates=CANDIDATES, attempt=bake, fits=lambda banks: banks <= 4
        )

        # Assert
        assert (result, baked) == (4, [])

    def test_when_nothing_coarser_fits_the_coarsest_bake_is_returned(self):
        # Arrange
        baked, bake = recording_bakes()

        # Act
        result = stepdown.coarsened(
            4, tried=0.002, candidates=CANDIDATES, attempt=bake, fits=lambda banks: banks <= 0
        )

        # Assert
        assert (result, baked) == (1, [0.004, 0.008])

    def test_a_bake_already_at_the_coarsest_reuse_is_not_retried(self):
        # Arrange
        baked, bake = recording_bakes()

        # Act
        result = stepdown.coarsened(
            2, tried=0.008, candidates=CANDIDATES, attempt=bake, fits=lambda banks: banks <= 1
        )

        # Assert
        assert (result, baked) == (2, [])
