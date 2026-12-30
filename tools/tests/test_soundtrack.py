from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pytest

from smsggmedia import pacing, psgplay, samples, soundtrack, stream, weave

pytestmark = pytest.mark.ffmpeg

FIELD_SAMPLES = samples.RATE_HZ / 59.9227
FIELDS = 60
SILENT_SECONDS = 0.25


@pytest.fixture(scope="module")
def delayed(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("delayed") / "delayed.wav"
    graph = (
        f"sine=frequency=700:duration=1:sample_rate=48000,volume=0:enable='lt(t,{SILENT_SECONDS})'"
    )
    command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", graph, str(path)]
    subprocess.run(command, check=True)
    return path


def empty_film(pace: pacing.Pace = pacing.FULL) -> list[list[weave.Woven]]:
    return weave.weave_film([[bytes([stream.END_FRAME])]] * FIELDS, pace=pace)


def begins(fields: list[list[bytes]]) -> float:
    blob = b"".join(chunk for frame in fields for chunk in frame)
    sound = np.abs(psgplay.render(psgplay.samples_of(blob)))
    return int(np.argmax(sound > 0.25 * sound.max())) / FIELD_SAMPLES


def played(source: Path, *, lead: int, pace: pacing.Pace = pacing.FULL) -> list[list[bytes]]:
    return soundtrack.play(
        source,
        empty_film(pace),
        pace=pace,
        start=0.0,
        duration=None,
        lead=lead,
        restarts=frozenset({0, 30}),
    )


class TestPlayingASoundtrack:
    @pytest.mark.parametrize("pace", pacing.PACES)
    def test_it_starts_when_the_source_does(self, delayed, pace):
        # Arrange
        expected = SILENT_SECONDS * 59.9227

        # Act
        fields = played(delayed, lead=0, pace=pace)

        # Assert
        assert begins(fields) == pytest.approx(expected, abs=0.5)

    def test_it_waits_for_a_picture_that_starts_late(self, delayed):
        # Arrange
        lead = 7

        # Act
        shift = begins(played(delayed, lead=lead)) - begins(played(delayed, lead=0))

        # Assert
        assert shift == pytest.approx(lead, abs=0.2)

    def test_a_seek_point_sets_every_voice_first(self, delayed):
        # Arrange
        restart = 30

        # Act
        fields = played(delayed, lead=0)

        # Assert
        first = psgplay.chunk_samples(fields[restart][0])[:3]
        assert [(sample.value >> 5) & 3 for sample in first] == [0, 1, 2]


class TestForcingVoices:
    def test_only_the_first_three_samples_of_a_seek_point_are_forced(self):
        # Arrange
        film = empty_film()[:2]
        own = [len(frame[0].slots) for frame in film]

        # Act
        forced = soundtrack.forced_voices(film, restarts={1})

        # Assert
        assert forced == [None] * own[0] + [0, 1, 2] + [None] * (own[1] - 3)
