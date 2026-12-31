from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pytest

from smsggmedia import region, samples

RATE = 48_000
CUTOFF = 3500.0


def tone(hertz: float, *, seconds: float = 0.5, height: float = 0.5) -> np.ndarray:
    return height * np.sin(2 * np.pi * hertz * np.arange(int(RATE * seconds)) / RATE)


def steps(count: int, *, every: float = 6.1) -> np.ndarray:
    return np.arange(count + 1) * every


def middle(signal: np.ndarray) -> np.ndarray:
    return signal[2000:-2000]


@pytest.fixture(scope="module")
def beep(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("beep") / "beep.wav"
    source = "sine=frequency=440:duration=0.5:sample_rate=48000"
    command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", source, str(path)]
    subprocess.run(command, check=True)
    return path


class TestTheFilter:
    def test_a_note_below_the_cutoff_passes(self):
        # Arrange
        signal = tone(1000.0)

        # Act
        heard = samples.lowpass(signal, CUTOFF)

        # Assert
        assert np.abs(middle(heard - signal)).max() < 0.005

    def test_a_note_the_rate_cannot_carry_is_gone(self):
        # Arrange
        signal = tone(5000.0)

        # Act
        heard = samples.lowpass(signal, CUTOFF)

        # Assert
        assert np.abs(middle(heard)).max() < 0.005


@pytest.mark.ffmpeg
class TestReadingASoundtrack:
    def test_a_film_longer_than_its_sound_ends_in_silence(self, beep):
        # Arrange
        length = RATE

        # Act
        heard = samples.prepared(beep, start=0.0, duration=None, cutoff_hz=CUTOFF, length=length)

        # Assert
        assert (len(heard), np.abs(heard[5000:20000]).max() > 0.3) == (length, True)
        assert np.abs(heard[-10000:]).max() < 0.01

    def test_sound_past_the_film_is_left_out(self, beep):
        # Arrange
        length = 4800

        # Act
        heard = samples.prepared(beep, start=0.0, duration=None, cutoff_hz=CUTOFF, length=length)

        # Assert
        assert len(heard) == length


class TestHeldLevels:
    def test_times_become_positions_at_the_model_rate(self):
        # Arrange
        one_second = 3_579_545

        # Act
        edges = samples.edges_of([0, one_second], cpu_hz=region.NTSC.cpu_hz)

        # Assert
        assert edges.tolist() == [0.0, RATE, RATE + samples.LAST_HOLD]

    def test_a_held_level_is_the_mean_of_what_it_covers(self):
        # Arrange
        signal = np.array([1.0, 3.0, 5.0, 7.0])

        # Act
        levels = samples.held_mean(signal, np.array([0.0, 2.0, 4.0]))

        # Assert
        assert levels.tolist() == [2.0, 6.0]

    def test_a_level_that_ends_inside_a_step_is_shared(self):
        # Arrange
        edges = np.array([0.0, 1.5, 3.0])

        # Act
        heard = samples.staircase(np.array([2.0, 4.0]), edges, 3)

        # Assert
        assert heard.tolist() == [2.0, 3.0, 4.0]

    def test_solving_for_the_steps_follows_a_high_note_better_than_the_mean(self):
        # Arrange
        signal = tone(3000.0)
        edges = steps(3900)

        def error(levels: np.ndarray) -> float:
            heard = samples.lowpass(samples.staircase(levels, edges, len(signal)), CUTOFF)
            return float(np.abs(middle(heard - signal)[:20000]).mean())

        # Act
        levels = samples.solved(signal, edges, CUTOFF)

        # Assert
        assert error(levels) < 0.1 * error(samples.held_mean(signal, edges))


class TestTheEnvelope:
    def test_it_never_dips_below_a_steady_note(self):
        # Arrange
        signal = tone(200.0)

        # Act
        reach = samples.envelope(signal)

        # Assert
        assert middle(reach).min() == pytest.approx(0.5, abs=0.01)

    def test_it_falls_with_the_sound(self):
        # Arrange
        signal = np.concatenate([tone(200.0), np.zeros(RATE // 2)])

        # Act
        reach = samples.envelope(signal)

        # Assert
        assert reach[-1] == pytest.approx(0.0, abs=1e-6)

    def test_a_sound_shorter_than_one_block_is_its_own_envelope(self):
        # Arrange
        signal = np.array([0.5, -0.25])

        # Act
        reach = samples.envelope(signal)

        # Assert
        assert reach.tolist() == [0.5, 0.25]


class TestLevelsForTheChip:
    def test_no_level_is_below_silence(self):
        # Arrange
        edges = steps(3900)

        # Act
        levels = samples.wanted_levels(tone(440.0), edges, CUTOFF)

        # Assert
        assert levels.min() >= 0.0

    def test_silence_rests_near_the_quietest_level(self):
        # Arrange
        edges = steps(3900)

        # Act
        levels = samples.wanted_levels(np.zeros(RATE // 2), edges, CUTOFF)

        # Assert
        assert levels.tolist() == pytest.approx([samples.CENTRE_FLOOR] * 3900)

    def test_a_loud_note_rides_high_enough_to_keep_its_shape(self):
        # Arrange
        edges = steps(3900)

        # Act
        levels = samples.wanted_levels(tone(440.0, height=0.9), edges, CUTOFF)

        # Assert
        assert np.ptp(levels[500:3000]) == pytest.approx(1.8, abs=0.1)
