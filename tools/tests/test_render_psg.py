from __future__ import annotations

import importlib.util
import subprocess
import sys
import wave
from pathlib import Path

import pytest

from smsggmedia import pacing, samples, stream, weave

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "scripts" / "render_psg.py"
FIELDS = 30
FIELD_SECONDS = 1 / 59.9227


def load():
    spec = importlib.util.spec_from_file_location("render_psg", SCRIPT)
    if spec is None or spec.loader is None:
        msg = f"cannot import {SCRIPT}"
        raise AssertionError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules["render_psg"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def script():
    return load()


def movie(tmp_path: Path) -> Path:
    empty = weave.weave(bytes([stream.END_FRAME]), pace=pacing.FULL)
    fields = weave.filled([[empty]] * FIELDS, bytes([0x90]) * len(empty.slots) * FIELDS)
    path = tmp_path / "movie.bin"
    path.write_bytes(b"".join(chunk for frame in fields for chunk in frame))
    return path


class TestRenderingABakedFilm:
    def test_the_audio_is_mono_and_lasts_as_long_as_the_fields(self, script, tmp_path):
        # Arrange
        out = tmp_path / "film.wav"

        # Act
        script.main([str(movie(tmp_path)), "--out", str(out)])

        # Assert
        with wave.open(str(out)) as written:
            form = (written.getnchannels(), written.getframerate())
            seconds = written.getnframes() / written.getframerate()
        assert form == (1, samples.RATE_HZ)
        assert seconds == pytest.approx(FIELDS * FIELD_SECONDS, abs=1e-3)

    def test_it_says_how_many_samples_it_played(self, script, tmp_path, capsys):
        # Arrange
        film = movie(tmp_path)
        played = film.read_bytes().count(0x90)

        # Act
        script.main([str(film), "--out", str(tmp_path / "film.wav")])

        # Assert
        assert capsys.readouterr().out.endswith(f"film.wav: {played} samples\n")

    def test_a_missing_film_is_refused_by_name(self, script, tmp_path):
        # Arrange
        missing = tmp_path / "nothing.bin"

        # Act
        with pytest.raises(SystemExit) as refused:
            script.main([str(missing), "--out", str(tmp_path / "film.wav")])

        # Assert
        assert str(missing) in str(refused.value)

    def test_the_script_runs_from_the_command_line(self, tmp_path):
        # Arrange
        out = tmp_path / "film.wav"
        command = [sys.executable, str(SCRIPT), str(movie(tmp_path)), "--out", str(out)]

        # Act
        done = subprocess.run(command, capture_output=True, text=True, check=False)

        # Assert
        assert (done.returncode, out.is_file()) == (0, True)
