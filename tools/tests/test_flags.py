import pytest
from fmvcore.request import BadRequestError
from fmvcore.testing import seeded

from smsggmedia import flags, frames, limits, scout

FAKE = seeded()
FILM = FAKE.file_name(extension="mp4")
PAL_BUDGET = 2150


def refusal_code(parser, argv: list[str]) -> int | str | None:
    with pytest.raises(SystemExit) as refused:
        parser.parse_args(argv)
    return refused.value.code


class TestTheWindowFlags:
    @pytest.mark.parametrize("value", ["-1", "nan", "inf", "14401"])
    def test_an_out_of_range_start_is_refused(self, value):
        # Arrange
        parser = flags.build_parser()

        # Act
        code = refusal_code(parser, [FILM, "--start", value])

        # Assert
        assert code == 2

    @pytest.mark.parametrize("value", ["0", "-2", "nan", "0.01"])
    def test_a_duration_shorter_than_a_field_is_refused(self, value):
        # Arrange
        parser = flags.build_parser()

        # Act
        code = refusal_code(parser, [FILM, "--duration", value])

        # Assert
        assert code == 2

    def test_a_duration_of_one_field_is_accepted(self):
        # Arrange
        parser = flags.build_parser()

        # Act
        args = parser.parse_args([FILM, "--duration", "0.0202"])

        # Assert
        assert args.duration == 0.0202


def settled(*argv: str):
    return flags.settle(flags.build_parser().parse_args([FILM, *argv]))


class TestTheBudget:
    @pytest.mark.parametrize(
        ("system", "budget", "needs"),
        [("gg", "131", "132 to 1900"), ("sms", "1901", "68 to 1900")],
    )
    def test_a_budget_the_field_cannot_use_is_refused_by_name(self, system, budget, needs):
        # Arrange
        argv = ["--target", system, "--budget", budget]

        # Act
        with pytest.raises(BadRequestError) as refused:
            settled(*argv)

        # Assert
        assert f"--budget {budget} is outside {needs}" in str(refused.value)

    @pytest.mark.parametrize(("system", "budget"), [("gg", 132), ("sms", 68), ("sms", 1900)])
    def test_a_budget_at_either_end_is_accepted(self, system, budget):
        # Arrange
        argv = ["--target", system, "--budget", str(budget)]

        # Act
        args = settled(*argv)

        # Assert
        assert args.budget == budget

    def test_a_longer_field_writes_more_by_default(self):
        # Arrange
        ntsc = settled()

        # Act
        pal = settled("--region", "pal")

        # Assert
        assert (ntsc.budget, pal.budget) == (limits.DEFAULT_BUDGET, PAL_BUDGET)

    def test_a_budget_past_any_field_is_refused_by_the_parser(self):
        # Arrange
        parser = flags.build_parser()

        # Act
        code = refusal_code(parser, [FILM, "--budget", "99999"])

        # Assert
        assert code == 2


class TestTheRegion:
    def test_a_pal_master_system_draws_fifty_fields_a_second(self):
        # Arrange
        argv = ["--region", "pal"]

        # Act
        args = settled(*argv)

        # Assert
        assert args.target.timing.field_hz == pytest.approx(49.70, abs=0.005)

    def test_a_pal_game_gear_is_refused(self):
        # Arrange
        argv = ["--target", "gg", "--region", "pal"]

        # Act
        with pytest.raises(BadRequestError) as refused:
            settled(*argv)

        # Assert
        assert str(refused.value) == (
            "the Game Gear runs at 60 fields a second everywhere, so it has no pal"
        )


class TestTheCartridgeRoom:
    @pytest.mark.parametrize(
        ("argv", "banks"),
        [([], 62), (["--base-bank", "20"], 44), (["--base-bank", "20", "--max-banks", "60"], 44)],
    )
    def test_the_film_may_fill_what_follows_its_first_bank(self, argv, banks):
        # Arrange
        given = list(argv)

        # Act
        args = settled(*given)

        # Assert
        assert args.max_banks == banks


class TestTheScalerFlag:
    @pytest.mark.parametrize("build", [flags.build_parser, scout.build_parser])
    def test_a_filter_graph_in_place_of_a_scaler_is_refused(self, build):
        # Arrange
        parser = build()

        # Act
        code = refusal_code(parser, [FILM, "--scaler", "area,scale=128:96"])

        # Assert
        assert code == 2

    @pytest.mark.parametrize("build", [flags.build_parser, scout.build_parser])
    def test_a_known_scaler_is_accepted(self, build):
        # Arrange
        parser = build()

        # Act
        args = parser.parse_args([FILM, "--scaler", "lanczos"])

        # Assert
        assert args.scaler == "lanczos"

    def test_the_decoder_refuses_an_unknown_scaler_before_starting_ffmpeg(self):
        # Arrange
        decoding = frames.decode(FILM, width=256, height=192, fps=12.0, scaler="area,crop")

        # Act
        with pytest.raises(ValueError) as refused:
            next(decoding)

        # Assert
        assert str(refused.value).startswith("scaler 'area,crop' is not one of area, bicubic")


class TestTheSourceCeiling:
    def test_the_frame_ceiling_is_four_hours_of_fields(self):
        # Arrange
        expected = 862_888

        # Act
        ceiling = frames.MAX_FRAMES

        # Assert
        assert ceiling == expected

    def test_the_source_ceiling_is_four_hours(self):
        # Arrange
        hours = 4

        # Act
        seconds = limits.MAX_SOURCE_SECONDS

        # Assert
        assert seconds == hours * 3600


class TestTheSeekEveryFlag:
    @pytest.mark.parametrize("value", ["0", "-10", "nan", "inf", "14401"])
    def test_an_interval_the_film_cannot_use_is_refused(self, value):
        # Arrange
        parser = flags.build_parser()

        # Act
        code = refusal_code(parser, [FILM, "--seek-every", value])

        # Assert
        assert code == 2

    def test_the_refusal_names_the_flag_and_its_range(self, capsys):
        # Arrange
        parser = flags.build_parser()

        # Act
        refusal_code(parser, [FILM, "--seek-every", "0"])

        # Assert
        assert "--seek-every must lie between" in capsys.readouterr().err

    def test_the_longest_film_is_accepted(self):
        # Arrange
        parser = flags.build_parser()

        # Act
        args = parser.parse_args([FILM, "--seek-every", "14400"])

        # Assert
        assert args.seek_every == 14400.0


class TestTheHelp:
    def test_every_flag_explains_itself(self):
        # Arrange
        parser = flags.build_parser()

        # Act
        bare = [action.dest for action in parser._actions if not action.help]

        # Assert
        assert bare == []

    @pytest.mark.parametrize(
        ("flag", "text"),
        [
            ("source", "the video file to put on the cartridge"),
            ("--start", "seconds to skip at the front"),
            ("--duration", "seconds to take; defaults to the whole film"),
            ("--subtitles", "a SubRip .srt file; defaults to one sitting beside the source"),
            ("--denoise", "a strength, or auto to measure it on the film. Default: auto"),
        ],
    )
    def test_a_flag_shared_with_the_neo_geo_baker_reads_the_same(self, flag, text):
        # Arrange
        parser = flags.build_parser()

        # Act
        helps = {
            (action.option_strings or [action.dest])[0]: action.help for action in parser._actions
        }

        # Assert
        assert helps[flag] == text


class TestTheTarget:
    def test_the_master_system_is_the_default(self):
        # Arrange
        parser = flags.build_parser()

        # Act
        args = parser.parse_args([FILM])

        # Assert
        assert args.target.name == "sms"

    def test_a_game_gear_bake_draws_its_window_by_default(self):
        # Arrange
        args = flags.build_parser().parse_args([FILM, "--target", "gg"])

        # Act
        size = flags.picture_size(args)

        # Assert
        assert size == (20, 18)

    def test_a_master_system_bake_draws_the_whole_raster_by_default(self):
        # Arrange
        args = flags.build_parser().parse_args([FILM])

        # Act
        size = flags.picture_size(args)

        # Assert
        assert size == (32, 24)

    def test_columns_and_rows_given_outright_win_over_the_target(self):
        # Arrange
        args = flags.build_parser().parse_args(
            [FILM, "--target", "gg", "--columns", "16", "--rows", "12"]
        )

        # Act
        size = flags.picture_size(args)

        # Assert
        assert size == (16, 12)

    def test_an_unknown_target_is_refused(self):
        # Arrange
        parser = flags.build_parser()

        # Act
        code = refusal_code(parser, [FILM, "--target", "nes"])

        # Assert
        assert code == 2


class TestTheMenuFlag:
    def test_the_menu_is_off_by_default(self):
        # Arrange
        parser = flags.build_parser()

        # Act
        args = parser.parse_args([FILM])

        # Assert
        assert args.menu is False

    def test_asking_for_the_menu_turns_it_on(self):
        # Arrange
        parser = flags.build_parser()

        # Act
        args = parser.parse_args([FILM, "--menu"])

        # Assert
        assert args.menu is True

    def test_its_help_says_what_it_costs_the_picture(self):
        # Arrange
        parser = flags.build_parser()

        # Act
        text = parser.format_help()

        # Assert
        assert "lowers picture quality" in " ".join(text.split())
