import io
import json
import logging
import sys

import pytest
from filmcases import header_of
from fmvcore.exits import Exit
from fmvcore.testing import seeded
from lavfi import bake_only_argv, film_in, lavfi_clip

from smsggmedia import (
    bake,
    bakereport,
    cartridge,
    dials,
    limits,
    target,
)

FAKE = seeded()
FILM = FAKE.file_name(extension="mp4")

pytestmark = pytest.mark.ffmpeg


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    return lavfi_clip(tmp_path_factory.mktemp("clip") / "source.mp4", size="320x240", rate=30)


class TestRoomPerFrame:
    def test_it_shares_the_cartridge_across_the_frames(self):
        # Arrange
        frame_count = 480

        # Act
        result = dials.room_per_frame(max_banks=62, frame_count=frame_count, fields=1)

        # Assert
        assert result == pytest.approx(62 * 16384 / 480)

    def test_padding_comes_out_of_the_share(self):
        # Arrange
        fields = 5

        # Act
        padded = dials.room_per_frame(max_banks=62, frame_count=480, fields=fields)

        # Assert
        assert padded == pytest.approx(62 * 16384 / 480 - 4)

    def test_a_longer_film_leaves_each_frame_less(self):
        # Arrange
        short = dials.room_per_frame(max_banks=62, frame_count=240, fields=5)

        # Act
        long = dials.room_per_frame(max_banks=62, frame_count=960, fields=5)

        # Assert
        assert long < short

    def test_it_never_returns_a_share_below_one_byte(self):
        # Arrange
        frame_count = 1_000_000

        # Act
        result = dials.room_per_frame(max_banks=1, frame_count=frame_count, fields=5)

        # Assert
        assert result >= 1.0

    def test_a_film_with_no_frames_is_refused(self):
        # Arrange
        frame_count = 0

        # Act
        with pytest.raises(ValueError) as refused:
            dials.room_per_frame(max_banks=62, frame_count=frame_count, fields=5)

        # Assert
        assert str(refused.value) == "a film needs at least one frame"


class TestGeometryFor:
    def test_the_picture_is_centred_in_the_visible_rows(self):
        # Arrange
        rows = 18

        # Act
        result = cartridge.geometry_for(32, rows, system=target.MASTER_SYSTEM)

        # Assert
        assert result.top_row == 3

    def test_a_full_height_picture_starts_at_the_top(self):
        # Arrange
        rows = 24

        # Act
        result = cartridge.geometry_for(32, rows, system=target.MASTER_SYSTEM)

        # Assert
        assert result.top_row == 0

    def test_the_geometry_carries_the_requested_shape(self):
        # Arrange
        rows = 18

        # Act
        result = cartridge.geometry_for(32, rows, system=target.MASTER_SYSTEM)

        # Assert
        assert (result.columns, result.rows) == (32, 18)


class TestWriteHeader:
    @pytest.mark.parametrize(
        "line",
        [
            "#define MOVIE_BANKS 7u",
            "#define MOVIE_FRAMES 3u",
            "#define MOVIE_FIRST_BANK movie_bin_PART0_bank",
        ],
    )
    def test_it_states_what_the_player_needs(self, tmp_path, line):
        # Arrange
        path = tmp_path / "movie.h"

        # Act
        text = header_of(path, banks=7, frames=3)

        # Assert
        assert line in text

    def test_it_creates_the_directory(self, tmp_path):
        # Arrange
        path = tmp_path / "generated" / "movie.h"

        # Act
        header_of(path)

        # Assert
        assert path.is_file() is True


class TestMain:
    def test_it_writes_the_stream(self, clip, tmp_path):
        # Arrange
        argv = bake_only_argv(clip, tmp_path)

        # Act
        cartridge.main(argv)

        # Assert
        assert film_in(tmp_path).stat().st_size > 0

    def test_the_stream_is_a_whole_number_of_banks(self, clip, tmp_path):
        # Arrange
        argv = bake_only_argv(clip, tmp_path)

        # Act
        cartridge.main(argv)

        # Assert
        size = film_in(tmp_path).stat().st_size
        assert size % limits.BANK_BYTES == 0

    def test_it_writes_the_generated_header(self, clip, tmp_path):
        # Arrange
        argv = bake_only_argv(clip, tmp_path)

        # Act
        cartridge.main(argv)

        # Assert
        assert (tmp_path / "film" / "sms" / "movie.h").is_file() is True

    def test_the_report_counts_the_frames(self, clip, tmp_path):
        # Arrange
        argv = bake_only_argv(clip, tmp_path)

        # Act
        cartridge.main(argv)

        # Assert
        report = json.loads((tmp_path / "report.json").read_text())
        assert report["frames"] > 0

    def test_the_report_names_the_dither_it_baked_with(self, clip, tmp_path):
        # Arrange
        argv = [*bake_only_argv(clip, tmp_path), "--dither", "0.5"]

        # Act
        cartridge.main(argv)

        # Assert
        report = json.loads((tmp_path / "report.json").read_text())
        assert report["dither"] == 0.5

    def test_the_report_names_where_detail_was_merged_away(self, clip, tmp_path):
        # Arrange
        argv = bake_only_argv(clip, tmp_path)

        # Act
        cartridge.main(argv)

        # Assert
        report = json.loads((tmp_path / "report.json").read_text())
        named = report["most_merged_frames"]
        assert len(named) <= bakereport.MOST_MERGED_SHOWN
        assert all(0 <= frame < report["frames"] for frame in named)
        assert len(set(named)) == len(named)

    def test_a_preview_is_written_when_asked(self, clip, tmp_path):
        # Arrange
        path = tmp_path / "preview.png"

        # Act
        cartridge.main([*bake_only_argv(clip, tmp_path), "--preview", str(path)])

        # Assert
        assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

    def test_a_video_preview_is_written_when_the_name_asks_for_one(self, clip, tmp_path):
        # Arrange
        path = tmp_path / "preview.mp4"

        # Act
        cartridge.main([*bake_only_argv(clip, tmp_path), "--preview", str(path)])

        # Assert
        assert path.read_bytes()[4:8] == b"ftyp"

    def test_a_preview_of_a_kind_nobody_writes_is_refused(self, clip, tmp_path, capsys):
        # Arrange
        argv = [*bake_only_argv(clip, tmp_path), "--preview", "preview.gif"]

        # Act
        code = cartridge.main(argv)

        # Assert
        assert (code, capsys.readouterr().err) == (
            Exit.BAD_REQUEST,
            "error: --preview writes a .mp4, a .mkv or a .png, not preview.gif\n",
        )

    def test_subtitles_beside_the_film_are_announced(self, tmp_path, capsys):
        # Arrange
        film = lavfi_clip(tmp_path / "film.mp4", size="320x240", rate=30)
        film.with_suffix(".srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHello\n\n")

        # Act
        cartridge.main(bake_only_argv(film, tmp_path))

        # Assert
        assert "subtitles from film.srt" in capsys.readouterr().err

    def test_a_menu_build_says_what_the_menu_costs_the_picture(self, clip, tmp_path, capsys):
        # Arrange
        argv = [*bake_only_argv(clip, tmp_path), "--menu"]

        # Act
        cartridge.main(argv)

        # Assert
        assert f"{cartridge.MENU_WARNING}\n" in capsys.readouterr().err

    def test_no_report_is_written_unless_one_is_asked_for(self, clip, tmp_path):
        # Arrange
        asked = bake_only_argv(clip, tmp_path)
        at = asked.index("--report")

        # Act
        cartridge.main([*asked[:at], *asked[at + 2 :]])

        # Assert
        assert [path.name for path in tmp_path.iterdir()] == ["film"]

    def test_frames_the_clock_passed_at_the_end_are_told(self, clip, tmp_path, capsys):
        # Arrange
        starved = ["--columns", "32", "--rows", "24", "--fps", "15", "--budget", "200"]
        argv = [*bake_only_argv(clip, tmp_path), *starved, "--reuse", "0", "--denoise", "0"]

        # Act
        cartridge.main(argv)

        # Assert
        passed = json.loads((tmp_path / "report.json").read_text())["frames_unshown_at_end"]
        said = f"the clock passed the last {passed} decoded frames before they fit\n"
        assert said in capsys.readouterr().err

    def test_the_summary_names_the_film_and_the_room_it_took(self, clip, tmp_path, capsys):
        # Arrange
        argv = bake_only_argv(clip, tmp_path)

        # Act
        cartridge.main(argv)

        # Assert
        said = capsys.readouterr().out.splitlines()
        assert said[0] == "film       source.mp4, 0:00 to 0:01"
        assert said[1].startswith("picture    64x48 at ")
        assert said[5].startswith("cartridge  1 of 62 banks, 16 KB")

    def test_no_slot_collision_survives_a_bake(self, clip, tmp_path):
        # Arrange
        argv = bake_only_argv(clip, tmp_path)

        # Act
        cartridge.main(argv)

        # Assert
        report = json.loads((tmp_path / "report.json").read_text())
        assert report["slot_collisions"] == 0

    def test_a_clean_bake_reports_success(self, clip, tmp_path):
        # Arrange
        argv = bake_only_argv(clip, tmp_path)

        # Act
        result = cartridge.main(argv)

        # Assert
        assert result == 0


class TestBundle:
    def test_a_bundle_carries_the_film_the_cartridge_baked(self, clip, tmp_path):
        # Arrange
        argv = [*bake_only_argv(clip, tmp_path), "--bundle", str(tmp_path / "bundle")]

        # Act
        cartridge.main(argv)

        # Assert
        baked = film_in(tmp_path).read_bytes()
        assert (tmp_path / "bundle" / "movie" / "assets" / "movie.bin").read_bytes() == baked

    def test_the_bundle_guide_names_the_picture_it_was_baked_for(self, clip, tmp_path):
        # Arrange
        argv = [*bake_only_argv(clip, tmp_path), "--bundle", str(tmp_path / "bundle")]

        # Act
        cartridge.main(argv)

        # Assert
        assert "a picture of 8 by 6 cells" in (tmp_path / "bundle" / "README.md").read_text()


UNCAPPED_FPS = 12.0


class TestProgress:
    def test_progress_goes_to_the_error_stream_of_the_run_that_asked(self):
        # Arrange
        cartridge.LOG.addHandler(logging.StreamHandler(io.StringIO()))

        # Act
        cartridge.show_progress()

        # Assert
        assert [handler.stream for handler in cartridge.LOG.handlers] == [sys.stderr]


def _tight(clip, tmp_path, *extra: str) -> list[str]:
    return [
        str(clip),
        "--duration",
        "1",
        "--max-banks",
        "1",
        "--denoise",
        "0",
        "--reuse",
        "0.008",
        "--build-dir",
        str(tmp_path),
        "--report",
        str(tmp_path / "report.json"),
        "--bake-only",
        *extra,
    ]


class TestStepDown:
    def test_a_film_too_big_for_the_cartridge_steps_down_until_it_fits(self, clip, tmp_path):
        # Arrange
        argv = _tight(clip, tmp_path)

        # Act
        code = cartridge.main(argv)

        # Assert
        report = json.loads((tmp_path / "report.json").read_text())
        assert (code, report["banks"], report["fps"] < UNCAPPED_FPS) == (0, 1, True)

    def test_a_measured_reuse_never_buys_room_with_a_looser_threshold(self, clip, tmp_path):
        # Arrange
        argv = _tight(clip, tmp_path, "--reuse", "auto")

        # Act
        code = cartridge.main(argv)

        # Assert
        report = json.loads((tmp_path / "report.json").read_text())
        assert (code, report["banks"], report["reuse"] <= bake.DEFAULT_REUSE) == (0, 1, True)

    def test_a_film_no_rung_can_fit_is_refused_without_stepping_down(self, clip, tmp_path, capsys):
        # Arrange
        argv = [
            *_tight(clip, tmp_path),
            "--duration",
            "2",
            "--columns",
            "32",
            "--rows",
            "18",
            "--cap",
            "220",
            "--reuse",
            "0.0",
        ]

        # Act
        code = cartridge.main(argv)

        # Assert
        said = capsys.readouterr().err
        assert (code, "stepped down" in said, "not enough for one second" in said) == (
            Exit.DOES_NOT_FIT,
            False,
            True,
        )

    def test_a_fixed_frame_rate_is_never_stepped_down(self, clip, tmp_path, capsys):
        # Arrange
        argv = _tight(clip, tmp_path, "--fps", "12")

        # Act
        code = cartridge.main(argv)

        # Assert
        said = capsys.readouterr().err
        assert (code, "stepped down" in said) == (Exit.DOES_NOT_FIT, False)
