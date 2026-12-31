from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from fmvcore import request
from fmvcore.arguments import AUTO
from fmvcore.exits import Exit
from fmvcore.traits import traits_of

from smsggmedia import cartridge, dials, flags, limits, rate, scout, tune


@dataclass(frozen=True, slots=True)
class Row:
    fps: float
    error: float
    on_time: float
    banks: float
    holds: float


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="smsggmedia.plan",
        description="Measure samples of a film and say how much of it each frame rate fits.",
    )
    parser.add_argument("source", type=Path, help="the video file to measure")
    flags.add_window_flags(parser)
    flags.add_picture_flags(parser)
    flags.add_stream_flags(parser)
    parser.set_defaults(reuse=AUTO)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        request.say(estimate(flags.settle(args)))
    except cartridge.ANTICIPATED as error:
        return cartridge.failed(error)
    return Exit.DONE


def estimate(args: argparse.Namespace) -> list[str]:
    request.check_files(args.source)
    length = request.probed(args.source).duration
    span = request.span_of(length, start=args.start, duration=args.duration)
    args.traits = traits_of(args.source, start=span.start, duration=span.seconds)
    settings = scout.settings_of(args)
    footage = dials.footage_of(args, wanted=span.seconds)
    rows = [
        _row(footage, settings, fps=fps, max_banks=args.max_banks)
        for fps in rate.DEFAULT_RATE_CANDIDATES
    ]
    return report(rows, args=args, span=span)


def _row(
    footage: tune.Footage, settings: tune.EncodeSettings, *, fps: float, max_banks: int
) -> Row:
    score = rate.score_rate(
        footage,
        fps,
        settings=settings,
        denoise=dials.RATE_SEARCH_DENOISE,
        windows=rate.RATE_SAMPLING.spread(footage),
    )
    per_second = score.per_frame * fps + dials.sound_bytes(settings)
    return Row(
        fps=fps,
        error=score.error,
        on_time=score.on_time,
        banks=per_second * footage.duration / limits.BANK_BYTES,
        holds=max_banks * limits.BANK_BYTES / per_second,
    )


def report(rows: list[Row], *, args: argparse.Namespace, span: request.Span) -> list[str]:
    end = request.clock(span.start + span.seconds)
    return [
        f"{args.source.name}, {request.clock(span.start)} to {end}, "
        f"on a {args.target.console} with {args.max_banks} banks of 16 KB",
        *(_line(row, max_banks=args.max_banks) for row in rows),
        "These are estimates from samples. Bake the film to get the real figure.",
    ]


def _line(row: Row, *, max_banks: int) -> str:
    fit = "fits" if row.banks <= max_banks else f"{request.clock(row.holds)} of it fits"
    return (
        f"    {row.fps:4g} fps  error {row.error:.5f}  {row.on_time * 100:3.0f}% on time  "
        f"{row.banks:6.1f} banks  {fit}"
    )


if __name__ == "__main__":
    raise SystemExit(main())
