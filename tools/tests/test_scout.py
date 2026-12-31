from __future__ import annotations

import os

import pytest
from fmvcore.exits import Exit
from fmvcore.testing import seeded
from lavfi import lavfi_clip

from smsggmedia import limits, plan, scout

FAKE = seeded()
FILM = FAKE.file_name(extension="mp4")
SMALL = ["--columns", "8", "--rows", "6", "--cap", "60"]
needs_ffmpeg = pytest.mark.ffmpeg


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    return lavfi_clip(tmp_path_factory.mktemp("clip") / "source.mp4", size="320x240", rate=30)


@pytest.fixture
def broken_ffmpeg(tmp_path, monkeypatch):
    shim = tmp_path / "ffmpeg"
    shim.write_text("#!/bin/sh\nexit 1\n")
    shim.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")


def looking(clip, *extra: str) -> list[str]:
    window = ["--duration", "1", "--probe", "0.5", "--stride", "0.5", "--fps", "6"]
    return [str(clip), *window, *SMALL, *extra]


@needs_ffmpeg
class TestLooking:
    def test_it_ranks_every_window_and_says_the_figures_are_estimates(self, clip, capsys):
        # Arrange
        argv = looking(clip)

        # Act
        status = scout.main(argv)

        # Assert
        said = capsys.readouterr().out
        assert (status, said.splitlines()[0]) == (0, "cheapest 3 of 3 windows:")
        assert "These are estimates from samples" in said

    def test_an_end_keeps_it_from_looking_further(self, clip, capsys):
        # Arrange
        argv = looking(clip, "--end", "1.2")

        # Act
        status = scout.main(argv)

        # Assert
        assert (status, capsys.readouterr().out.splitlines()[0]) == (
            0,
            "cheapest 1 of 1 windows:",
        )

    def test_a_window_longer_than_the_film_finds_nothing(self, clip, capsys):
        # Arrange
        argv = looking(clip, "--duration", "999")

        # Act
        status = scout.main(argv)

        # Assert
        assert (status, capsys.readouterr().out) == (
            2,
            "no window of that length fits inside the film\n",
        )

    def test_a_beginning_past_the_film_is_refused(self, clip, capsys):
        # Arrange
        argv = looking(clip, "--begin", "50")

        # Act
        status = scout.main(argv)

        # Assert
        assert (status, "is past the end of the film" in capsys.readouterr().err) == (2, True)

    def test_a_sample_past_the_last_frame_is_dropped(self, clip):
        # Arrange
        args = scout.flags.settle(scout.build_parser().parse_args(looking(clip)))
        args.start, args.traits = 0.0, scout.traits_of(clip, start=0.0, duration=1.0)

        # Act
        found = scout._probe(args, scout.settings_of(args), 30.0)

        # Assert
        assert found is None


@needs_ffmpeg
class TestPlanning:
    def test_it_says_how_much_of_the_film_each_rate_fits(self, clip, capsys):
        # Arrange
        argv = [str(clip), "--duration", "1", *SMALL]

        # Act
        status = plan.main(argv)

        # Assert
        said = capsys.readouterr().out.splitlines()
        assert (status, said[0]) == (
            0,
            "source.mp4, 0:00 to 0:01, on a Master System with 62 banks of 16 KB",
        )
        assert [line.endswith("  fits") for line in said[1:-1]] == [True] * 7

    def test_a_missing_film_is_refused(self, tmp_path, capsys):
        # Arrange
        missing = tmp_path / "nothing.mp4"

        # Act
        status = plan.main([str(missing)])

        # Assert
        assert (status, capsys.readouterr().err) == (2, f"error: source not found: {missing}\n")


@needs_ffmpeg
@pytest.mark.usefixtures("broken_ffmpeg")
class TestAFailingTool:
    @pytest.mark.parametrize("tool", [scout, plan])
    def test_a_decode_that_fails_is_one_sentence_and_a_code(self, clip, capsys, tool):
        # Arrange
        argv = [str(clip), "--duration", "1", *SMALL]

        # Act
        status = tool.main(argv)

        # Assert
        said = capsys.readouterr().err.splitlines()
        assert (status, len(said)) == (Exit.TOOL_FAILED, 1)
        assert said[0].startswith("error: ")


class TestAPlanLine:
    def test_a_rate_that_does_not_fit_says_how_much_of_the_film_would(self):
        # Arrange
        row = plan.Row(fps=12.0, error=0.01, on_time=0.5, banks=124.0, holds=75.0)

        # Act
        line = plan._line(row, max_banks=62)

        # Assert
        assert line == "      12 fps  error 0.01000   50% on time   124.0 banks  1:15 of it fits"


class TestArguments:
    @pytest.mark.parametrize("build", [scout.build_parser, plan.build_parser])
    def test_a_dither_past_half_a_step_is_refused(self, build):
        # Arrange
        parser = build()

        # Act
        with pytest.raises(SystemExit) as refused:
            parser.parse_args([FILM, "--dither", "1.5"])

        # Assert
        assert refused.value.code == 2

    @pytest.mark.parametrize("build", [scout.build_parser, plan.build_parser])
    def test_the_defaults_match_the_bake(self, build):
        # Arrange
        parser = build()

        # Act
        args = scout.flags.settle(parser.parse_args([FILM]))

        # Assert
        assert (args.dither, args.scaler, args.max_banks) == (
            limits.DEFAULT_DITHER,
            limits.DEFAULT_SCALER,
            limits.DEFAULT_MAX_BANKS,
        )
