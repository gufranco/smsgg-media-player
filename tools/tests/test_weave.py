from __future__ import annotations

from itertools import pairwise

import numpy as np
import pytest

from smsggmedia import limits, pacing, region, replay, stream, weave

EIGHT_LINES = 8 * 228
FIELD_CYCLES = 59_736
SIZES = (0, 1, 15, 16, 17, 40, 255, 600, 1000, 1200, 1400, 1700)
REPEATED_PASS = range(217 - 193, 225 - 193)


def picture(size: int, *, end: int = stream.END_FRAME, address: int = 0x1000) -> bytes:
    data = bytes(index % 251 for index in range(size))
    runs = stream.encode_chunks([stream.Write(stream.VRAM, address, data)], budget=1 << 14)
    return runs[0][:-1] + bytes([end])


def closing(kind: int) -> bytes:
    return bytes([kind, 0xFD]) + bytes(index & 0x0F for index in range(stream.close_bytes(kind)))


@pytest.fixture(params=pacing.PACES, ids=["full", "half"])
def pace(request) -> pacing.Pace:
    return request.param


class TestTakingAChunkApart:
    def test_neighbouring_runs_join(self):
        # Arrange
        chunk = picture(600)

        # Act
        parts = weave.parts_of(chunk)

        # Assert
        assert [(run.address, len(run.data)) for run in parts.runs] == [(0x1000, 600)]

    def test_runs_apart_stay_apart(self):
        # Arrange
        chunk = picture(40)[:-1] + picture(8, address=0x2000)

        # Act
        parts = weave.parts_of(chunk)

        # Assert
        assert [run.address for run in parts.runs] == [0x1000, 0x2000]

    def test_the_closing_run_and_the_end_are_kept(self):
        # Arrange
        close = closing(stream.CLOSE)

        # Act
        parts = weave.parts_of(close + picture(8, end=stream.END_CHUNK))

        # Assert
        assert (parts.close, parts.end) == (close, stream.END_CHUNK)


class TestAWovenField:
    @pytest.mark.parametrize("size", SIZES)
    @pytest.mark.parametrize("kind", stream.CLOSE_KINDS)
    def test_the_picture_is_the_same(self, pace, size, kind):
        # Arrange
        plain = closing(kind) + picture(size)
        before, after = replay.Machine(), replay.Machine()
        before.apply(plain)

        # Act
        after.apply(weave.weave(plain, pace=pace).data)

        # Assert
        assert np.array_equal(before.vram, after.vram)
        assert np.array_equal(before.cram, after.cram)

    @pytest.mark.parametrize("size", SIZES)
    def test_samples_run_in_order_and_never_eight_lines_apart(self, pace, size):
        # Arrange
        chunk = closing(stream.CLOSE_WIDE) + picture(size)

        # Act
        woven = weave.weave(chunk, pace=pace)

        # Assert
        times = [slot.at for slot in woven.slots]
        times.append(times[0] + FIELD_CYCLES)
        gaps = [later - earlier for earlier, later in pairwise(times)]
        assert (min(gaps) > 0, max(gaps) <= EIGHT_LINES) == (True, True)

    @pytest.mark.parametrize("size", range(500, 1200, 20))
    def test_the_rest_never_waits_on_a_line_the_counter_repeats(self, pace, size):
        # Arrange
        chunk = picture(size)

        # Act
        woven = weave.weave(chunk, pace=pace)

        # Assert
        rest = woven.data[len(woven.data) - rest_samples(woven) - 3 :]
        first = woven.slots[-rest_samples(woven)].at // 228
        assert (rest[0], rest[1]) == (pace.rest, rest_samples(woven))
        assert first not in REPEATED_PASS

    def test_a_field_too_full_for_a_rest_has_none(self):
        # Arrange
        chunk = picture(1880)

        # Act
        woven = weave.weave(chunk, pace=pacing.FULL)

        # Assert
        assert woven.data[-1] == stream.END_FRAME

    def test_a_run_past_what_one_count_holds_is_divided(self):
        # Arrange
        size = 16 * 256
        chunk = b"".join(
            picture(255, address=0x1000 + at)[:-1] for at in range(0, size - 255, 255)
        ) + picture(size % 255 or 255, address=0x1000 + size - (size % 255 or 255))

        # Act
        woven = weave.weave(chunk, pace=pacing.FULL)

        # Assert
        blocks = [run[3] for run in runs_of(woven.data) if run[0] == pacing.VOICED]
        assert blocks == [255, 1]


def rest_samples(woven: weave.Woven) -> int:
    return woven.data[resting_at(woven.data) + 1]


def resting_at(data: bytes) -> int:
    pos = 0
    while data[pos] not in stream.ENDS:
        pos += replay.run_bytes(data, pos)
    return pos + 1


def runs_of(data: bytes) -> list[bytes]:
    found: list[bytes] = []
    pos = 0
    while data[pos] not in stream.ENDS:
        size = replay.run_bytes(data, pos)
        found.append(data[pos : pos + size])
        pos += size
    return found


def packed_film(woven: list[list[weave.Woven]]) -> stream.Packed:
    fields = [[chunk.data for chunk in frame] for frame in woven]
    return stream.pack_frames(fields, bank_size=limits.BANK_BYTES)


class TestTheLineCounter:
    @pytest.mark.parametrize(
        ("line", "counted"), [(193, 193), (218, 218), (219, 213), (261, 255), (262, 0), (400, 138)]
    )
    def test_it_repeats_six_lines_after_218(self, line, counted):
        # Arrange
        expected = counted

        # Act
        value = region.NTSC.counter(line)

        # Assert
        assert value == expected


class TestAWholeFilm:
    def test_a_field_that_opens_a_bank_starts_later(self):
        # Arrange
        frames = [[picture(1500)] for _ in range(24)]

        # Act
        woven = weave.weave_film(frames, pace=pacing.FULL)

        # Assert
        packed = packed_film(woven)
        starts = [frame[0].slots[0].at for frame in woven]
        opened = [index for index, start in enumerate(starts) if start > starts[0]]
        banks = [bank for bank, _ in packed.starts]
        expected = [index for index in range(1, 24) if banks[index] != banks[index - 1]]
        assert (opened, starts[opened[0]] - starts[0]) == (expected, 214)

    def test_the_marker_and_a_chunk_always_fit_a_bank(self):
        # Arrange
        frames = [[picture(size)] for size in (1500, 1700, 900, 1200) * 8]

        # Act
        woven = weave.weave_film(frames, pace=pacing.FULL)

        # Assert
        packed = packed_film(woven)
        assert len(packed.blob) <= packed.banks * limits.BANK_BYTES

    def test_times_run_on_from_field_to_field(self):
        # Arrange
        one = weave.weave(picture(40), pace=pacing.FULL)

        # Act
        times = weave.film_times([[one, one], [one]], timing=region.NTSC)

        # Assert
        own = [slot.at for slot in one.slots]
        assert times == [at + field * FIELD_CYCLES for field in range(3) for at in own]

    def test_samples_land_in_their_slots_in_order(self):
        # Arrange
        one = weave.weave(picture(40), pace=pacing.FULL)
        voices = bytes(index % 251 for index in range(2 * len(one.slots)))

        # Act
        fields = weave.filled([[one], [one]], voices)

        # Assert
        machine = replay.Machine()
        machine.apply(fields[0][0])
        machine.apply(fields[1][0])
        assert bytes(machine.voices) == voices

    def test_a_count_that_does_not_match_the_slots_is_refused(self):
        # Arrange
        one = weave.weave(picture(0), pace=pacing.HALF)

        # Act
        with pytest.raises(ValueError) as refused:
            weave.filled([[one]], b"")

        # Assert
        assert str(refused.value) == (
            f"0 samples for a film with {len(one.slots)} places to play one"
        )
