from __future__ import annotations

import argparse
from pathlib import Path
from typing import Final

from fmvcore import arguments, ffmpeg
from fmvcore.arguments import AUTO
from fmvcore.request import BadRequestError
from fmvcore.traits import PLAIN

from smsggmedia import bake, captions, limits, pacing, region, target

SEEK_EVERY_SECONDS: Final = 10.0
ON: Final = "on"
OFF: Final = "off"
LOWEST_BUDGET: Final = limits.CLOSE_RESERVE * 2
HIGHEST_BUDGET: Final = limits.most_budget(target.in_region(target.MASTER_SYSTEM, "pal"))
LAST_BANK: Final = limits.CARTRIDGE_BANKS - 1


def add_picture_flags(parser: argparse.ArgumentParser) -> None:
    slots = bake.PATTERN_SLOTS
    parser.add_argument(
        "--cap",
        type=arguments.count(low=1, high=slots, name="--cap"),
        default=limits.DEFAULT_CAP,
        help=f"patterns one frame may upload. Default: {limits.DEFAULT_CAP}",
    )
    parser.add_argument(
        "--upload-ceiling",
        type=arguments.count(low=1, high=slots, name="--upload-ceiling"),
        default=None,
        help="the most new patterns a frame keeps after merging; defaults to no ceiling",
    )
    parser.add_argument(
        "--dither",
        type=arguments.number(low=0.0, high=limits.MAX_DITHER, name="--dither"),
        default=limits.DEFAULT_DITHER,
        help="ordered dither strength across palette entries, to break up banding; 0 turns it off",
    )
    parser.add_argument(
        "--scaler",
        choices=ffmpeg.SCALERS,
        default=limits.DEFAULT_SCALER,
        help=f"the ffmpeg filter that shrinks the source. Default: {limits.DEFAULT_SCALER}",
    )
    parser.add_argument(
        "--max-banks",
        type=arguments.count(low=1, high=limits.DEFAULT_MAX_BANKS, name="--max-banks"),
        default=None,
        help="16 KB banks the film may fill. Default: every bank from --base-bank to the "
        f"end of the cartridge, {limits.DEFAULT_MAX_BANKS} unless --base-bank moves it",
    )
    add_size_flags(parser)


def add_size_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--target",
        type=_named_target,
        default=target.DEFAULT,
        help=f"the console to build for: {', '.join(sorted(target.TARGETS))}. "
        f"Default: {target.DEFAULT.name}",
    )
    parser.add_argument(
        "--region",
        choices=sorted(region.REGIONS),
        default=region.NTSC.name,
        help="the Master System's television standard: ntsc draws 59.92 fields a second, "
        f"pal 49.70. Default: {region.NTSC.name}",
    )
    parser.add_argument(
        "--columns",
        type=arguments.count(low=1, high=limits.DEFAULT_COLUMNS, name="--columns"),
        default=None,
        help="picture width in 8-pixel cells. Default: the target's whole screen",
    )
    parser.add_argument(
        "--rows",
        type=arguments.count(low=1, high=bake.VISIBLE_ROWS, name="--rows"),
        default=None,
        help="picture height in 8-pixel cells. Default: the target's whole screen",
    )


def picture_size(args: argparse.Namespace) -> tuple[int, int]:
    system: target.Target = args.target
    columns = args.columns if args.columns is not None else system.columns
    rows = args.rows if args.rows is not None else system.rows
    return columns, rows


def settle(args: argparse.Namespace) -> argparse.Namespace:
    try:
        system = target.in_region(args.target, args.region)
    except ValueError as error:
        raise BadRequestError(str(error)) from error
    room = limits.CARTRIDGE_BANKS - first_bank(args)
    budget = limits.field_budget(system) if args.budget is None else args.budget
    _check_budget(budget, system=system)
    wanted = {
        "target": system,
        "max_banks": room if args.max_banks is None else min(args.max_banks, room),
        "budget": budget,
    }
    return argparse.Namespace(**{**vars(args), **wanted})


def first_bank(args: argparse.Namespace) -> int:
    chosen: int | None = getattr(args, "base_bank", None)
    return limits.CODE_BANKS if chosen is None else chosen


def _check_budget(budget: int, *, system: target.Target) -> None:
    floor, most = limits.budget_floor(system), limits.most_budget(system)
    if not floor <= budget <= most:
        msg = (
            f"--budget {budget} is outside {floor} to {most}, "
            f"what one field of this {system.console} can use"
        )
        raise BadRequestError(msg)


def _named_target(name: str) -> target.Target:
    try:
        return target.named(name)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def add_window_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--start",
        type=arguments.number(low=0.0, high=limits.MAX_SOURCE_SECONDS, name="--start"),
        default=0.0,
        help="seconds to skip at the front",
    )
    parser.add_argument(
        "--duration",
        type=arguments.number(
            low=limits.FIELD_SECONDS, high=limits.MAX_SOURCE_SECONDS, name="--duration"
        ),
        default=None,
        help="seconds to take; defaults to the whole film",
    )


def add_dial_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--fps",
        type=arguments.number_or_auto(low=0.1, high=limits.MAX_FIELD_HZ, name="--fps"),
        default=AUTO,
        help="a frame rate, or auto to measure it on the film. Default: auto",
    )
    parser.add_argument(
        "--reuse",
        type=arguments.number_or_auto(low=0.0, high=1.0, name="--reuse"),
        default=AUTO,
        help="how far a tile may differ from a pattern in video memory and still reuse it, "
        "or auto. Default: auto",
    )
    parser.add_argument(
        "--denoise",
        type=arguments.number_or_auto(low=0.0, high=limits.MAX_DENOISE, name="--denoise"),
        default=AUTO,
        help="a strength, or auto to measure it on the film. Default: auto",
    )


def add_stream_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--budget",
        type=arguments.count(low=LOWEST_BUDGET, high=HIGHEST_BUDGET, name="--budget"),
        default=None,
        help="bytes the player may write to video memory in one field. "
        f"Default: {limits.DEFAULT_BUDGET}, and more on --region pal, whose fields are longer",
    )
    parser.add_argument(
        "--no-pace",
        action="store_true",
        help="send each frame as soon as it is ready instead of padding it to its slot",
    )
    parser.add_argument(
        "--menu",
        action="store_true",
        help="draw the media-player menu and the diagnostics; they keep 4 of the film's "
        "32 colours, which lowers picture quality. Default: off",
    )
    parser.set_defaults(pace=pacing.FULL)
    parser.add_argument(
        "--silent",
        action="store_true",
        help="leave sound out and give its room and its share of each field to the picture",
    )
    parser.add_argument(
        "--condition",
        choices=(ON, OFF),
        default=ON,
        help="even out the loudness before the sound is cut to the PSG's 4 bits. "
        f"Default: {ON}, because a quiet film loses more to rounding",
    )
    parser.add_argument(
        "--seek-every",
        type=arguments.number(
            low=limits.FIELD_SECONDS, high=limits.MAX_SOURCE_SECONDS, name="--seek-every"
        ),
        default=SEEK_EVERY_SECONDS,
        help=f"seconds between the points Left and Right jump to. Default: {SEEK_EVERY_SECONDS:g}",
    )


def add_output_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--build-dir",
        type=Path,
        default=Path("build"),
        help="where the baked film and the cartridge go. Default: build",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="the cartridge to write. Default: the film's name, in --build-dir",
    )
    parser.add_argument(
        "--cache",
        type=Path,
        default=None,
        help="a file that remembers the settings measured for each film and window, "
        "so that baking it again skips the search",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=None,
        help="a .json file to write every figure of the bake to",
    )
    parser.add_argument(
        "--preview",
        type=Path,
        default=None,
        help="a .mp4 or .mkv of every field the console draws, with its sound, "
        "or a .png of four frames",
    )


def add_library_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--bake-only", action="store_true", help="stop after the bake, before the ROM build"
    )
    parser.add_argument(
        "--bundle",
        type=Path,
        default=None,
        help="a folder to write a drop-in copy of the player library and this film into",
    )
    parser.add_argument(
        "--base-bank",
        type=arguments.count(low=limits.CODE_BANKS, high=LAST_BANK, name="--base-bank"),
        default=None,
        help="the first 16 KB bank the film takes in your game, with --bundle. "
        f"Default: {limits.CODE_BANKS}",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="smsggmedia.cartridge",
        description="Bake a movie and build the cartridge that plays it.",
    )
    parser.add_argument("source", type=Path, help="the video file to put on the cartridge")
    parser.add_argument(
        "--subtitles",
        type=Path,
        default=None,
        help="a SubRip .srt file; defaults to one sitting beside the source",
    )
    add_dial_flags(parser)
    add_window_flags(parser)
    add_stream_flags(parser)
    add_picture_flags(parser)
    add_output_flags(parser)
    add_library_flags(parser)
    parser.set_defaults(traits=PLAIN, captions=captions.NONE)
    return parser
