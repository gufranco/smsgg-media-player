from __future__ import annotations

from itertools import pairwise

import pytest
from replayz80 import (
    ACTIVE_FLOOR,
    DATA_PORT,
    INSIDE,
    SOUND_FLOOR,
    picture_field,
    replay,
    sounded,
)
from z80vdp import load, load_gg

from smsggmedia import pacing, psgplay, stream
from smsggmedia.replay import run_bytes

BUILDS = {stream.CLOSE: load, stream.CLOSE_WIDE: load_gg}
EIGHT_LINES = 1824
TOLERANCE = 12
SIZES = (0, 5, 40, 200, 700)


@pytest.fixture(params=sorted(BUILDS), ids=["sms", "gg"])
def close(request) -> int:
    return request.param


@pytest.fixture(params=pacing.PACES, ids=["full", "half"])
def pace(request) -> pacing.Pace:
    return request.param


def before_the_rest(chunk: bytes) -> list[psgplay.Sample]:
    pos = 0
    while chunk[pos] not in stream.ENDS:
        pos += run_bytes(chunk, pos)
    heard = psgplay.chunk_samples(chunk)
    return heard[: len(heard) - chunk[pos + 2]]


class TestAFieldThatCarriesSound:
    @pytest.mark.parametrize("size", SIZES)
    def test_every_sample_plays_when_the_baker_says(self, close, pace, size):
        # Arrange
        chunk = sounded(picture_field(size, close=close), pace=pace)
        expected = before_the_rest(chunk)

        # Act
        ports, _, _ = replay(BUILDS[close](), [INSIDE], data=chunk)

        # Assert
        played = ports.sound()
        assert [value for _, value in played] == [sample.value for sample in expected]
        drift = [cycle - sample.at for (cycle, _), sample in zip(played, expected, strict=True)]
        assert max(drift) - min(drift) <= TOLERANCE

    @pytest.mark.parametrize("size", SIZES)
    def test_the_picture_arrives_whole(self, close, pace, size):
        # Arrange
        plain = picture_field(size, close=close)
        expected, _, _ = replay(BUILDS[close](), [INSIDE], data=plain)

        # Act
        ports, _, _ = replay(BUILDS[close](), [INSIDE], data=sounded(plain, pace=pace))

        # Assert
        assert ports.data() == expected.data()

    def test_no_two_samples_are_eight_lines_apart(self, close, pace):
        # Arrange
        chunk = sounded(picture_field(1400, close=close), pace=pace)

        # Act
        ports, _, _ = replay(BUILDS[close](), [INSIDE], data=chunk)

        # Assert
        stamps = [cycle for cycle, _ in ports.sound()]
        assert max(later - earlier for earlier, later in pairwise(stamps)) <= EIGHT_LINES

    def test_picture_writes_keep_the_active_display_floor(self, close, pace):
        # Arrange
        chunk = sounded(picture_field(700, close=close), pace=pace)

        # Act
        ports, _, _ = replay(BUILDS[close](), [INSIDE], data=chunk)

        # Assert
        stamps = [cycle for cycle, port, _ in ports.writes if port == DATA_PORT]
        picture = stamps[stream.close_bytes(close) :]
        assert min(later - earlier for earlier, later in pairwise(picture)) >= ACTIVE_FLOOR

    def test_sound_writes_keep_their_own_floor(self, close, pace):
        # Arrange
        chunk = sounded(picture_field(700, close=close), pace=pace)

        # Act
        ports, _, _ = replay(BUILDS[close](), [INSIDE], data=chunk)

        # Assert
        stamps = [cycle for cycle, _ in ports.sound()]
        assert min(later - earlier for earlier, later in pairwise(stamps)) >= SOUND_FLOOR


class TestAMutedField:
    def test_nothing_reaches_the_sound_port(self, close, pace):
        # Arrange
        chunk = sounded(picture_field(200, close=close), pace=pace)

        # Act
        ports, _, _ = replay(BUILDS[close](), [INSIDE], data=chunk, muted=True)

        # Assert
        assert ports.sound() == []

    def test_the_picture_keeps_its_timing(self, close, pace):
        # Arrange
        chunk = sounded(picture_field(200, close=close), pace=pace)
        heard, _, _ = replay(BUILDS[close](), [INSIDE], data=chunk)

        # Act
        muted, _, _ = replay(BUILDS[close](), [INSIDE], data=chunk, muted=True)

        # Assert
        picture = [write for write in heard.writes if write[1] == DATA_PORT]
        assert [write for write in muted.writes if write[1] == DATA_PORT] == picture


class TestARestThePlayerNeverReached:
    def test_the_next_field_steps_over_it(self, close, pace):
        # Arrange
        late = bytes([pace.rest, 3, 0xC4, 0x91, 0xB2, 0xD3])

        # Act
        ports, memory, names = replay(BUILDS[close](), [INSIDE], data=late + bytes([1]))

        # Assert
        assert (ports.writes, memory.read8(names["_movie_kind"])) == ([], stream.END_FRAME)
