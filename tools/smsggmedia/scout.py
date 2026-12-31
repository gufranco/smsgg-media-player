from __future__ import annotations

import argparse
import functools
from pathlib import Path
from typing import Final

import numpy as np
from fmvcore import arguments, request, scout
from fmvcore.exits import Exit
from fmvcore.traits import traits_of

from smsggmedia import cartridge, dials, flags, limits, tune

SCOUT_DENOISE: Final = 4.0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="smsggmedia.scout",
        description="Sample a film and list the windows that cost least and look best.",
    )
    parser.add_argument("source", type=Path, help="the video file to look through")
    scout.add_flags(parser)
    parser.add_argument(
        "--fps",
        type=arguments.number(low=0.1, high=limits.MAX_FIELD_HZ, name="--fps"),
        default=limits.DEFAULT_FPS,
        help=f"the frame rate to sample at. Default: {limits.DEFAULT_FPS:g}",
    )
    flags.add_picture_flags(parser)
    flags.add_stream_flags(parser)
    parser.set_defaults(reuse=arguments.AUTO)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return look(flags.settle(args))
    except cartridge.ANTICIPATED as error:
        return cartridge.failed(error)


def look(args: argparse.Namespace) -> int:
    request.check_files(args.source)
    length = request.probed(args.source).duration
    span = request.span_of(
        length if args.end is None else min(args.end, length), start=args.begin, duration=None
    )
    args.start = span.start
    args.traits = traits_of(args.source, start=span.start, duration=span.seconds)
    end = span.start + span.seconds
    probes = scout.scan(
        functools.partial(_probe, args, settings_of(args)),
        begin=args.begin,
        end=end,
        span=args.probe,
        stride=args.stride,
    )
    room = scout.Room("banks", limits.BANK_BYTES, args.max_banks)
    ranked = scout.rank(
        probes, room, begin=args.begin, end=end, duration=args.duration, stride=args.stride
    )
    request.say(scout.report(ranked, room, top=args.top))
    return Exit.DONE if ranked else Exit.BAD_REQUEST


def settings_of(args: argparse.Namespace) -> tune.EncodeSettings:
    geometry = cartridge.geometry_for(*flags.picture_size(args), system=args.target)
    return dials.settings_of(args, geometry=geometry)


def _probe(
    args: argparse.Namespace, settings: tune.EncodeSettings, start: float
) -> scout.Probe | None:
    decoded = tune.decode_windows(
        dials.footage_of(args, wanted=args.probe),
        geometry=settings.geometry,
        fps=args.fps,
        denoise=SCOUT_DENOISE,
        windows=[(start, args.probe)],
    )
    if not decoded:
        return None
    costs = tune.window_costs(decoded, settings=settings)
    size = float(np.mean([cost.size for cost in costs]))
    return scout.Probe(
        start=start,
        error=float(np.mean([cost.error for cost in costs])),
        per_second=size * args.fps + dials.sound_bytes(settings),
    )


if __name__ == "__main__":
    raise SystemExit(main())
