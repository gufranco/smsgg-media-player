from __future__ import annotations

import wave

import numpy as np
import pytest

from smsggmedia import pacing, psgplay, samples, stream, weave

FIELD_CYCLES = 59_736
LINE_CYCLES = 228
CPU_HZ = 3_579_545
END = bytes([stream.END_FRAME])
TWO_DB = 10 ** (-2 / 20)


def picture(size: int) -> bytes:
    runs = stream.split_runs([stream.Write(stream.VRAM, 0x1000, bytes(size))])
    return stream.encode_chunks(runs, budget=1 << 14)[0]


def played(values: list[int], *, every: int = 456) -> list[psgplay.Sample]:
    return [psgplay.Sample(at=index * every, value=value) for index, value in enumerate(values)]


class TestWhenSamplesPlay:
    @pytest.mark.parametrize("pace", pacing.PACES)
    @pytest.mark.parametrize("size", [0, 5, 100, 900, 1700])
    def test_the_stream_is_read_back_at_the_times_the_baker_chose(self, pace, size):
        # Arrange
        woven = weave.weave(picture(size), pace=pace)

        # Act
        heard = psgplay.chunk_samples(woven.data)

        # Assert
        assert [sample.at for sample in heard] == [slot.at for slot in woven.slots]

    @pytest.mark.parametrize("kind", stream.CLOSE_KINDS)
    def test_a_palette_ahead_of_the_picture_delays_what_follows(self, kind):
        # Arrange
        close = bytes([kind, 0xFD]) + bytes(stream.close_bytes(kind))
        woven = weave.weave(close + picture(200), pace=pacing.FULL)

        # Act
        heard = psgplay.chunk_samples(woven.data)

        # Assert
        assert [sample.at for sample in heard] == [slot.at for slot in woven.slots]

    def test_name_table_entries_ahead_of_the_picture_delay_what_follows(self):
        # Arrange
        entries = stream.split_runs([stream.Write(stream.NAMES, 0x3000, bytes(64))])
        ahead = stream.encode_chunks(entries, budget=1 << 14)[0].removesuffix(END)
        woven = weave.weave(ahead + picture(200), pace=pacing.FULL)

        # Act
        heard = psgplay.chunk_samples(woven.data)

        # Assert
        assert [sample.at for sample in heard] == [slot.at for slot in woven.slots]

    def test_a_field_ends_with_no_rest_when_the_film_is_silent(self):
        # Arrange
        chunk = picture(100)

        # Act
        heard = psgplay.chunk_samples(chunk)

        # Assert
        assert heard == []

    def test_a_block_that_is_no_rest_after_the_end_is_refused(self):
        # Arrange
        chunk = END + bytes([0x06, 1, 0x9F])

        # Act
        with pytest.raises(ValueError) as refused:
            psgplay.chunk_samples(chunk)

        # Assert
        assert str(refused.value) == "run kind 0x06 at offset 0 is not one the player knows"

    def test_each_field_starts_one_field_after_the_last(self):
        # Arrange
        chunk = bytes([pacing.SAMPLE, 0x95]) + END

        # Act
        heard = psgplay.samples_of(chunk * 3)

        # Assert
        first = heard[0].at
        assert [sample.at - first for sample in heard] == [0, FIELD_CYCLES, 2 * FIELD_CYCLES]


class TestRendering:
    def test_no_samples_render_to_nothing(self):
        # Arrange
        heard: list[psgplay.Sample] = []

        # Act
        sound = psgplay.render(heard)

        # Assert
        assert len(sound) == 0

    def test_a_square_wave_on_one_voice_keeps_its_height(self):
        # Arrange
        heard = played([0x90, 0x9F] * 2000)

        # Act
        sound = psgplay.render(heard)

        # Assert
        middle = sound[len(sound) // 4 : -len(sound) // 4]
        assert np.ptp(middle) == pytest.approx(1 / 3, rel=0.01)

    def test_one_attenuation_step_is_two_decibels(self):
        # Arrange
        loud, quiet = played([0x90, 0x9F] * 2000), played([0x91, 0x9F] * 2000)

        # Act
        heights = [np.ptp(psgplay.render(heard)[5000:-5000]) for heard in (loud, quiet)]

        # Assert
        assert heights[1] / heights[0] == pytest.approx(TWO_DB, rel=0.01)

    def test_the_three_voices_add_up(self):
        # Arrange
        together = played([0x90, 0xB0, 0xD0, 0x9F, 0xBF, 0xDF] * 1000, every=1520)

        # Act
        sound = psgplay.render(together)

        # Assert
        assert np.ptp(sound[5000:-5000]) == pytest.approx(1.0, rel=0.02)

    def test_a_level_that_never_changes_fades_to_silence(self):
        # Arrange
        heard = played([0x90] * 4000)

        # Act
        sound = psgplay.render(heard)

        # Assert
        assert np.abs(sound[: len(sound) // 2]).max() < 1e-9

    def test_a_field_of_samples_lasts_as_long_as_the_console_takes(self):
        # Arrange
        heard = played([0x90] * 131)

        # Act
        sound = psgplay.render(heard)

        # Assert
        assert len(sound) / samples.RATE_HZ == pytest.approx(131 * 456 / CPU_HZ, abs=2e-4)


class TestTheWavFile:
    def test_it_is_mono_at_the_model_rate_with_room_above(self, tmp_path):
        # Arrange
        path = tmp_path / "sound.wav"

        # Act
        psgplay.write_wav(path, np.array([0.0, 1.0, -1.0, 2.0]))

        # Assert
        with wave.open(str(path)) as written:
            form = (written.getnchannels(), written.getsampwidth(), written.getframerate())
            frames = np.frombuffer(written.readframes(4), dtype="<i2")
        assert form == (1, 2, 48_000)
        assert frames.tolist() == [0, 26213, -26213, 32767]
