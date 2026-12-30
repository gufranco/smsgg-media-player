from __future__ import annotations

import numpy as np
import pytest

from smsggmedia import voices

STEP = 10 ** (-2 / 20)


def played(encoded: bytes) -> np.ndarray:
    held = [0.0, 0.0, 0.0]
    heard = []
    for value in encoded:
        level = value & 0x0F
        held[(value >> 5) & 3] = 0.0 if level == 15 else STEP**level
        heard.append(sum(held))
    return np.array(heard)


def swinging(count: int, *, seed: int) -> np.ndarray:
    phase = np.random.default_rng(seed).uniform(0, 2 * np.pi)
    return 1.0 + 0.8 * np.sin(phase + np.arange(count) / 5)


class TestTheBytes:
    def test_each_is_an_attenuation_write_to_a_tone_voice(self):
        # Arrange
        wanted = swinging(200, seed=1)

        # Act
        encoded = voices.encode(wanted, np.ones(200), forced=[None] * 200)

        # Assert
        assert {value & 0x90 for value in encoded} == {0x90}
        assert {(value >> 5) & 3 for value in encoded} <= {0, 1, 2}

    def test_a_seek_point_sets_the_voices_it_names(self):
        # Arrange
        forced = [0, 1, 2, *[None] * 20]

        # Act
        encoded = voices.encode(swinging(23, seed=2), np.ones(23), forced=forced)

        # Assert
        assert [(value >> 5) & 3 for value in encoded[:3]] == [0, 1, 2]


class TestWhatIsHeard:
    def test_the_sum_follows_the_wanted_level(self):
        # Arrange
        wanted = swinging(400, seed=3)

        # Act
        encoded = voices.encode(wanted, np.ones(400), forced=[None] * 400)

        # Assert
        error = played(encoded)[3:] - voices.SWING * wanted[3:]
        assert np.sqrt((error**2).mean()) < 0.05

    def test_three_voices_follow_it_closer_than_one(self):
        # Arrange
        wanted = 0.5 * swinging(400, seed=4)
        ones = np.ones(400)

        def error(forced: list[int | None]) -> float:
            heard = played(voices.encode(wanted, ones, forced=forced))
            return float(np.abs(heard - voices.SWING * wanted)[3:].mean())

        # Act
        alone, together = error([0] * 400), error([None] * 400)

        # Assert
        assert together < 0.5 * alone

    def test_a_wider_search_is_never_worse(self):
        # Arrange
        wanted = swinging(300, seed=5)
        ones = np.ones(300)

        def cost(width: int) -> float:
            heard = played(voices.encode(wanted, ones, forced=[None] * 300, width=width))
            return float(((heard - voices.SWING * wanted) ** 2).sum())

        # Act
        costs = (cost(1), cost(voices.WIDTH))

        # Assert
        assert costs[1] <= costs[0]

    def test_silence_stays_silent(self):
        # Arrange
        wanted = np.zeros(50)

        # Act
        encoded = voices.encode(wanted, np.ones(50), forced=[None] * 50)

        # Assert
        assert played(encoded).tolist() == [0.0] * 50


class TestTheChoiceIsTheSameEverywhere:
    @pytest.mark.parametrize("width", [1, 2, 3, 4])
    def test_equal_costs_are_taken_in_order(self, width):
        # Arrange
        total = np.array([5.0, 1.0, 5.0, 5.0, 0.0])

        # Act
        kept = voices._cheapest(total, width)

        # Assert
        assert sorted(kept.tolist()) == [[4], [1, 4], [0, 1, 4], [0, 1, 2, 4]][width - 1]
