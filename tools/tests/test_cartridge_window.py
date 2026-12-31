import json
import subprocess

import pytest
from fmvcore.exits import Exit
from fmvcore.testing import seeded
from lavfi import bake_only_argv, lavfi_clip

from smsggmedia import (
    cartridge,
)

FAKE = seeded()
FILM = FAKE.file_name(extension="mp4")

pytestmark = pytest.mark.ffmpeg


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    return lavfi_clip(tmp_path_factory.mktemp("clip") / "source.mp4", size="320x240", rate=30)


class TestTheWindowOnTheCommand:
    def test_a_start_past_the_end_of_the_source_stops_the_bake(self, clip, tmp_path, capsys):
        # Arrange
        argv = [*bake_only_argv(clip, tmp_path), "--start", "5"]

        # Act
        code = cartridge.main(argv)

        # Assert
        assert code == Exit.BAD_REQUEST
        assert "--start 5 is past the end of the film, which lasts 2.0 s" in capsys.readouterr().err

    def test_a_duration_past_the_end_is_cut_to_the_film_and_said(self, clip, tmp_path, capsys):
        # Arrange
        argv = [*bake_only_argv(clip, tmp_path), "--start", "1.5", "--duration", "9"]

        # Act
        cartridge.main(argv)

        # Assert
        assert "so this bakes 0.5 seconds, not 9" in capsys.readouterr().err


@pytest.fixture(scope="module")
def boxed_clip(tmp_path_factory):
    path = tmp_path_factory.mktemp("boxed") / "source.mp4"
    chain = "testsrc2=size=320x240:rate=30:duration=2,scale=320:160,pad=320:240:0:40:black"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            chain,
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
    )
    return path


class TestBars:
    def test_bars_in_the_source_are_found_and_reported(self, boxed_clip, tmp_path):
        # Arrange
        argv = bake_only_argv(boxed_clip, tmp_path)

        # Act
        cartridge.main(argv)

        # Assert
        report = json.loads((tmp_path / "report.json").read_text())
        assert report["bars"] == [320, 160, 0, 40]

    def test_a_source_without_bars_reports_none(self, clip, tmp_path):
        # Arrange
        argv = bake_only_argv(clip, tmp_path)

        # Act
        cartridge.main(argv)

        # Assert
        report = json.loads((tmp_path / "report.json").read_text())
        assert report["bars"] is None
