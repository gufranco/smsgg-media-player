import json
import logging
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from fmvcore.exits import Exit
from fmvcore.testing import seeded
from fmvcore.traits import traits_of
from lavfi import bake_only_argv, film_in, lavfi_clip

from smsggmedia import (
    bakereport,
    cartridge,
    dials,
    fitting,
    flags,
    limits,
    pacing,
    psgplay,
    region,
    samples,
    target,
    tune,
)

FAKE = seeded()
FILM = FAKE.file_name(extension="mp4")

pytestmark = pytest.mark.ffmpeg


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    return lavfi_clip(tmp_path_factory.mktemp("clip") / "source.mp4", size="320x240", rate=30)


class TestShortfall:
    def test_it_names_what_is_needed_what_is_free_and_what_would_fit(self):
        # Arrange
        seconds = 120.0

        # Act
        result = cartridge.shortfall(200, max_banks=62, seconds=seconds)

        # Assert
        assert result == (
            "the film needs 200 banks of 16 KB and 62 are free; "
            "62 hold 0:37 of it, so try --duration 37"
        )

    def test_under_one_second_never_suggests_a_zero_duration(self):
        # Arrange
        seconds = 2.0

        # Act
        result = cartridge.shortfall(3, max_banks=1, seconds=seconds)

        # Assert
        assert result == (
            "the film needs 3 banks of 16 KB and 1 are free, "
            "not enough for one second of it; try a lower --fps"
        )


class TestResolveDenoise:
    def test_a_number_is_taken_as_given(self):
        # Arrange
        geometry = cartridge.geometry_for(8, 6, system=target.MASTER_SYSTEM)

        # Act
        result = dials.resolve_denoise(
            "4.5",
            tune.Footage(Path("unused.mp4"), start=0.0, duration=1.0),
            tune.EncodeSettings(geometry, budget=1400, cap=60, reuse=0.008),
            fps=12.0,
            max_per_frame=1000.0,
        )

        # Assert
        assert result == 4.5

    def test_it_reports_when_nothing_fits(self, clip, caplog):
        # Arrange
        caplog.set_level(logging.INFO, logger=dials.LOG.name)
        geometry = cartridge.geometry_for(8, 6, system=target.MASTER_SYSTEM)

        # Act
        dials.resolve_denoise(
            "auto",
            tune.Footage(clip, start=0.0, duration=1.0, scaler="area"),
            tune.EncodeSettings(geometry, budget=1400, cap=60, reuse=0.008),
            fps=6.0,
            max_per_frame=1.0,
        )

        # Assert
        assert "none fit" in caplog.text


OVERSIZED = [
    "--columns",
    "32",
    "--rows",
    "18",
    "--fps",
    "12",
    "--cap",
    "220",
    "--reuse",
    "0.0",
    "--max-banks",
    "1",
]


class TestOversizedFilm:
    def test_a_film_that_cannot_fit_is_refused(self, clip, tmp_path):
        # Arrange
        argv = bake_only_argv(clip, tmp_path) + OVERSIZED

        # Act
        result = cartridge.main(argv)

        # Assert
        assert result == Exit.DOES_NOT_FIT

    def test_a_film_too_big_for_one_second_asks_for_a_lower_rate(self, clip, tmp_path, capsys):
        # Arrange
        argv = bake_only_argv(clip, tmp_path) + OVERSIZED

        # Act
        cartridge.main(argv)

        # Assert
        said = capsys.readouterr().err
        assert "not enough for one second of it; try a lower --fps" in said
        assert "--duration 0" not in said


class TestTheFieldBudget:
    def test_the_capacity_is_the_whole_field_at_the_paced_rate(self):
        # Arrange
        expected = region.NTSC.field_cycles // limits.VDP_WRITE_CYCLES

        # Act
        capacity = limits.FIELD_PAYLOAD_BYTES

        # Assert
        assert capacity == expected

    def test_the_arithmetic_ceiling_is_only_an_upper_bound(self):
        # Arrange
        ceiling = limits.FIELD_PAYLOAD_BYTES

        # Act
        measured = limits.MEASURED_FIELD_BUDGET

        # Assert
        assert measured < ceiling

    def test_the_default_budget_is_under_what_was_measured(self):
        # Arrange
        measured = limits.MEASURED_FIELD_BUDGET

        # Act
        budget = limits.DEFAULT_BUDGET

        # Assert
        assert budget < measured

    def test_the_default_budget_keeps_headroom_below_the_highest_measured(self):
        # Arrange
        headroom = limits.MEASURED_FIELD_BUDGET * 0.95

        # Act
        budget = limits.DEFAULT_BUDGET

        # Assert
        assert budget <= headroom

    def test_the_budget_leaves_room_past_the_closing_run(self):
        # Arrange
        closing = limits.CLOSE_RESERVE * 4

        # Act
        budget = limits.DEFAULT_BUDGET

        # Assert
        assert budget > closing


class TestTheCommand:
    def test_running_the_module_reaches_the_baker(self):
        # Arrange
        command = [sys.executable, "-m", "smsggmedia.cartridge", "--help"]

        # Act
        result = subprocess.run(command, capture_output=True, text=True, check=False)

        # Assert
        assert result.returncode == 0
        assert "--fps" in result.stdout

    def test_running_the_module_without_a_source_fails(self):
        # Arrange
        command = [sys.executable, "-m", "smsggmedia.cartridge"]

        # Act
        result = subprocess.run(command, capture_output=True, text=True, check=False)

        # Assert
        assert result.returncode == 2


class TestTheDitherFlag:
    def test_the_default_is_the_measured_strength(self):
        # Arrange
        parser = flags.build_parser()

        # Act
        args = parser.parse_args([FILM])

        # Assert
        assert args.dither == limits.DEFAULT_DITHER

    def test_it_can_be_turned_off(self):
        # Arrange
        parser = flags.build_parser()

        # Act
        args = parser.parse_args([FILM, "--dither", "0"])

        # Assert
        assert args.dither == 0.0

    def test_a_strength_past_half_a_step_is_refused(self):
        # Arrange
        parser = flags.build_parser()

        # Act
        with pytest.raises(SystemExit) as refused:
            parser.parse_args([FILM, "--dither", "1.5"])

        # Assert
        assert refused.value.code == 2


class TestMostMerged:
    def test_the_worst_frames_come_first(self):
        # Arrange
        per_frame = [4, 0, 9, 2, 7]

        # Act
        result = bakereport.most_merged(per_frame)

        # Assert
        assert result == [2, 4, 0]

    def test_a_frame_that_merged_nothing_is_not_named(self):
        # Arrange
        per_frame = [0, 3, 0]

        # Act
        result = bakereport.most_merged(per_frame)

        # Assert
        assert result == [1]


def with_sound(path: Path, *, late: float = 0.0) -> Path:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x240:rate=30:duration=2",
            "-itsoffset",
            f"{late}",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(path),
        ],
        check=True,
    )
    return path


@pytest.fixture(scope="module")
def sounded_clip(tmp_path_factory):
    return with_sound(tmp_path_factory.mktemp("sounded") / "source.mp4")


def loudness(folder: Path) -> list[float]:
    heard = psgplay.render(psgplay.samples_of(film_in(folder).read_bytes()))
    tenth = samples.RATE_HZ // 10
    return [
        float(np.abs(heard[at : at + tenth]).mean())
        for at in range(0, len(heard) - tenth + 1, tenth)
    ]


class TestSound:
    def test_a_sound_track_that_starts_late_is_heard_late(self, tmp_path):
        # Arrange
        film = with_sound(tmp_path / "late.mkv", late=0.5)

        # Act
        cartridge.main(bake_only_argv(film, tmp_path))

        # Assert
        tenths = loudness(tmp_path)
        assert max(tenths[:4]) < 0.1 * min(tenths[5:])

    def test_a_film_with_a_soundtrack_bakes_samples_at_the_full_rate(self, sounded_clip, tmp_path):
        # Arrange
        argv = bake_only_argv(sounded_clip, tmp_path)

        # Act
        cartridge.main(argv)

        # Assert
        report = json.loads((tmp_path / "report.json").read_text())
        assert report["sample_hz"] == pytest.approx(pacing.FULL.nominal_hz, rel=0.08)

    def test_a_silent_build_bakes_no_sound(self, sounded_clip, tmp_path):
        # Arrange
        argv = [*bake_only_argv(sounded_clip, tmp_path), "--silent"]

        # Act
        cartridge.main(argv)

        # Assert
        report = json.loads((tmp_path / "report.json").read_text())
        assert (report["samples"], report["sample_hz"]) == (0, 0)

    def test_a_game_gear_build_carries_samples_too(self, sounded_clip, tmp_path):
        # Arrange
        argv = [*bake_only_argv(sounded_clip, tmp_path), "--target", "gg"]

        # Act
        cartridge.main(argv)

        # Assert
        report = json.loads((tmp_path / "report.json").read_text())
        assert report["sample_hz"] == pytest.approx(pacing.FULL.nominal_hz, rel=0.08)

    def test_every_field_of_the_film_carries_sound(self, sounded_clip, tmp_path):
        # Arrange
        argv = bake_only_argv(sounded_clip, tmp_path)

        # Act
        cartridge.main(argv)

        # Assert
        blob = film_in(tmp_path).read_bytes()
        gaps = np.diff([sample.at for sample in psgplay.samples_of(blob)])
        assert gaps.max() <= 8 * region.CYCLES_PER_LINE

    def test_a_film_without_a_soundtrack_bakes_no_sound(self, clip, tmp_path):
        # Arrange
        argv = bake_only_argv(clip, tmp_path)

        # Act
        cartridge.main(argv)

        # Assert
        report = json.loads((tmp_path / "report.json").read_text())
        assert (report["samples"], report["sample_hz"]) == (0, 0)


TOO_LONG_FOR_ONE_BANK = ["--duration", "1.4", "--fps", "12", "--reuse", "0.004", "--max-banks", "1"]


class TestAFilmTooLongForItsSound:
    def test_the_sound_rate_is_halved_and_the_picture_keeps_its_frames(
        self, sounded_clip, tmp_path, capsys
    ):
        # Arrange
        argv = [*bake_only_argv(sounded_clip, tmp_path), *TOO_LONG_FOR_ONE_BANK]

        # Act
        cartridge.main(argv)

        # Assert
        report = json.loads((tmp_path / "report.json").read_text())
        assert (report["fps"], report["banks"]) == (12.0, 1)
        assert report["sample_hz"] == pytest.approx(pacing.HALF.nominal_hz, rel=0.08)
        assert "stepped down to 12 fps with 3925 Hz sound to fit 1 bank" in capsys.readouterr().err

    @pytest.mark.parametrize(("banks", "kept"), [(1, pacing.HALF), (2, pacing.FULL)])
    def test_the_full_rate_comes_back_when_the_kept_dials_leave_room(
        self, sounded_clip, tmp_path, banks, kept
    ):
        # Arrange
        length = ["--duration", "1.4", "--fps", "12", "--denoise", "0", "--reuse", "0.004"]
        ceiling = ["--max-banks", str(banks)]
        argv = [*bake_only_argv(sounded_clip, tmp_path), *length, *ceiling]
        args = flags.settle(flags.build_parser().parse_args(argv))
        args.traits = traits_of(args.source, start=0.0, duration=1.4)
        args.pace = pacing.HALF
        geometry = cartridge.geometry_for(8, 6, system=target.MASTER_SYSTEM)
        halved = fitting.bake_attempt(args, geometry=geometry, wanted=1.4)

        # Act
        _, baked, _ = fitting.with_full_sound(args, halved, geometry=geometry, wanted=1.4)

        # Assert
        assert baked.pace == kept


SILENCE = "has no sound track, so the cartridge will be silent"


def streams_in(path: Path) -> list[str]:
    listed = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", path],
        check=True,
        capture_output=True,
        text=True,
    )
    return listed.stdout.split()


class TestAVideoPreview:
    def test_it_carries_the_sound_the_console_plays(self, sounded_clip, tmp_path):
        # Arrange
        path = tmp_path / "preview.mp4"

        # Act
        cartridge.main([*bake_only_argv(sounded_clip, tmp_path), "--preview", str(path)])

        # Assert
        assert streams_in(path) == ["video", "audio"]


class TestASourceWithoutSound:
    def test_the_bake_says_why_the_cartridge_will_be_silent(self, clip, tmp_path, capsys):
        # Arrange
        argv = bake_only_argv(clip, tmp_path)

        # Act
        cartridge.main(argv)

        # Assert
        assert f"{clip.name} {SILENCE}\n" in capsys.readouterr().err

    def test_a_source_with_sound_raises_no_notice(self, sounded_clip, tmp_path, capsys):
        # Arrange
        argv = bake_only_argv(sounded_clip, tmp_path)

        # Act
        cartridge.main(argv)

        # Assert
        assert SILENCE not in capsys.readouterr().err

    def test_a_silent_build_raises_no_notice(self, clip, tmp_path, capsys):
        # Arrange
        argv = [*bake_only_argv(clip, tmp_path), "--silent"]

        # Act
        cartridge.main(argv)

        # Assert
        assert SILENCE not in capsys.readouterr().err
