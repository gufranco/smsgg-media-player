from __future__ import annotations

import subprocess

import numpy as np
import pytest
from fmvcore.testing import SEED

from smsggmedia import captions, cartridge, menu, target

HEIGHT = 48
WIDTH = 64
ONE = (
    "........",
    "...##...",
    "..###...",
    "...##...",
    "...##...",
    "...##...",
    "..####..",
    "........",
)
GLYPH_TOP = HEIGHT - captions.BOTTOM_MARGIN - 8
GLYPH_LEFT = (WIDTH - 8) // 2


def picture() -> np.ndarray:
    rng = np.random.default_rng(SEED)
    return rng.integers(60, 200, (HEIGHT, WIDTH, 3), dtype=np.uint8)


def cue(start: float, end: float, text: str) -> captions.subtitles.Cue:
    return captions.subtitles.Cue(start=start, end=end, lines=(text,))


def srt(start: str, end: str, text: str) -> str:
    return f"1\n{start} --> {end}\n{text}\n"


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    path = tmp_path_factory.mktemp("clip") / "source.mp4"
    chain = "testsrc2=size=320x240:rate=30:duration=2"
    command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", chain]
    subprocess.run([*command, "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


class TestBurn:
    def test_the_ink_is_white_where_the_glyph_art_has_marks(self):
        # Arrange
        frame = picture()

        # Act
        burned = captions.burn(frame, ("1",))

        # Assert
        cell = burned[GLYPH_TOP : GLYPH_TOP + 8, GLYPH_LEFT : GLYPH_LEFT + 8]
        lit = ["".join("#" if pixel.min() == 255 else "." for pixel in row) for row in cell]
        assert lit == list(ONE)

    def test_a_pixel_beside_the_ink_is_outlined_in_black(self):
        # Arrange
        frame = picture()

        # Act
        burned = captions.burn(frame, ("1",))

        # Assert
        assert burned[GLYPH_TOP + 1, GLYPH_LEFT + 2].tolist() == [0, 0, 0]

    def test_the_picture_away_from_the_text_is_untouched(self):
        # Arrange
        frame = picture()

        # Act
        burned = captions.burn(frame, ("1",))

        # Assert
        assert np.array_equal(burned[: GLYPH_TOP - 1], frame[: GLYPH_TOP - 1])

    def test_two_lines_stack_above_the_margin(self):
        # Arrange
        frame = picture()

        # Act
        burned = captions.burn(frame, ("11111111", "1"))

        # Assert
        second_row = burned[GLYPH_TOP : GLYPH_TOP + 8]
        first_row = burned[GLYPH_TOP - 8 : GLYPH_TOP]
        assert (np.any(first_row == 255), np.any(second_row == 255)) == (True, True)


class TestCaptioned:
    @pytest.mark.parametrize(("seconds", "changed"), [(10.0, False), (10.5, True), (11.0, False)])
    def test_only_frames_inside_a_cue_carry_text(self, seconds, changed):
        # Arrange
        frame = picture()
        loaded = captions.Captions(cues=(cue(10.5, 11.0, "1"),))

        # Act
        shown = captions.captioned(frame, loaded, seconds)

        # Assert
        assert np.array_equal(shown, frame) is not changed

    def test_no_cues_leaves_the_frame_as_it_is(self):
        # Arrange
        frame = picture()

        # Act
        shown = captions.captioned(frame, captions.NONE, 0.0)

        # Assert
        assert shown is frame


class TestLoad:
    def test_an_explicit_file_is_read(self, tmp_path):
        # Arrange
        path = tmp_path / "chosen.srt"
        path.write_text(srt("00:00:01,000", "00:00:02,000", "1"))

        # Act
        loaded = captions.load(path, tmp_path / "film.mp4", width=WIDTH)

        # Assert
        assert [(c.start, c.end, c.lines) for c in loaded.cues] == [(1.0, 2.0, ("1",))]

    def test_a_file_beside_the_source_is_used_and_named_when_none_is_given(self, tmp_path):
        # Arrange
        beside = tmp_path / "film.srt"
        beside.write_text(srt("00:00:03,000", "00:00:04,000", "1"))

        # Act
        loaded = captions.load(None, tmp_path / "film.mp4", width=WIDTH)

        # Assert
        assert ([c.start for c in loaded.cues], loaded.sidecar) == ([3.0], beside)

    def test_no_file_anywhere_gives_no_cues(self, tmp_path):
        # Arrange
        source = tmp_path / "film.mp4"

        # Act
        loaded = captions.load(None, source, width=WIDTH)

        # Assert
        assert loaded == captions.NONE

    def test_a_cue_longer_than_two_lines_is_split_and_keeps_every_word(self, tmp_path):
        # Arrange
        words = "one two three four five six seven"
        path = tmp_path / "long.srt"
        path.write_text(srt("00:00:00,000", "00:00:04,000", words))

        # Act
        loaded = captions.load(path, tmp_path / "film.mp4", width=WIDTH)

        # Assert
        shown = [line for each in loaded.cues for line in each.lines]
        assert (" ".join(shown), loaded.split) == (words, 1)
        assert max(len(each.lines) for each in loaded.cues) == captions.MAX_LINES


class TestTheMenuBelow:
    @pytest.mark.parametrize("system", [target.MASTER_SYSTEM, target.GAME_GEAR])
    def test_text_stands_above_the_panel_of_a_film_with_the_menu(self, system):
        # Arrange
        geometry = cartridge.geometry_for(system.columns, system.rows, system=system)

        # Act
        margin = captions.margin_for(geometry, system, has_menu=True)

        # Assert
        assert margin == menu.ROWS * 8 + captions.BOTTOM_MARGIN

    def test_a_film_without_the_menu_keeps_its_text_at_the_bottom(self):
        # Arrange
        geometry = cartridge.geometry_for(32, 24, system=target.MASTER_SYSTEM)

        # Act
        margin = captions.margin_for(geometry, target.MASTER_SYSTEM, has_menu=False)

        # Assert
        assert margin == captions.BOTTOM_MARGIN

    def test_a_picture_that_ends_above_the_panel_keeps_its_text_at_its_own_bottom(self):
        # Arrange
        geometry = cartridge.geometry_for(16, 8, system=target.MASTER_SYSTEM)

        # Act
        margin = captions.margin_for(geometry, target.MASTER_SYSTEM, has_menu=True)

        # Assert
        assert margin == captions.BOTTOM_MARGIN


@pytest.mark.ffmpeg
class TestTheCartridgeCommand:
    def test_a_missing_subtitle_file_stops_the_bake(self, clip, tmp_path, capsys):
        # Arrange
        argv = [str(clip), "--subtitles", str(tmp_path / "missing.srt")]

        # Act
        code = cartridge.main(argv)

        # Assert
        assert (code, "subtitle file not found" in capsys.readouterr().err) == (
            2,
            True,
        )
