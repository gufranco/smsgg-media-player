from __future__ import annotations

import argparse
import logging
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Final

from fmvcore import ffmpeg, request, video
from fmvcore.exits import Exit
from fmvcore.traits import traits_of

from smsggmedia import (
    bake,
    bakereport,
    bundle,
    captions,
    delivery,
    fitting,
    flags,
    output,
    target,
    verdict,
)

LOG: Final = logging.getLogger("smsggmedia")
VIDEO_SUFFIXES: Final = (".mp4", ".mkv")
MENU_WARNING: Final = (
    "warning: --menu keeps 4 of the film's 32 colours for the menu and diagnostics, "
    "so every frame of the picture has 28; leave it off for the best picture"
)


class DoesNotFitError(RuntimeError):
    pass


class LimitBrokenError(RuntimeError):
    pass


FAILURES: Final[tuple[tuple[type[Exception] | tuple[type[Exception], ...], Exit], ...]] = (
    (request.BadRequestError, Exit.BAD_REQUEST),
    (DoesNotFitError, Exit.DOES_NOT_FIT),
    (LimitBrokenError, Exit.LIMIT_BROKEN),
    ((subprocess.CalledProcessError, RuntimeError, OSError), Exit.TOOL_FAILED),
)
ANTICIPATED: Final = (
    request.BadRequestError,
    RuntimeError,
    OSError,
    subprocess.CalledProcessError,
)


def main(argv: list[str] | None = None) -> int:
    show_progress()
    args = flags.build_parser().parse_args(argv)
    try:
        run(flags.settle(args))
    except ANTICIPATED as error:
        return failed(error)
    return Exit.DONE


def failed(error: Exception) -> Exit:
    print(f"error: {error}", file=sys.stderr)
    return next(code for kinds, code in FAILURES if isinstance(error, kinds))


def show_progress() -> None:
    for stale in tuple(LOG.handlers):
        LOG.removeHandler(stale)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(message)s"))
    LOG.addHandler(handler)
    LOG.setLevel(logging.INFO)


def run(args: argparse.Namespace) -> None:
    span = checked(args)
    args.duration = span.seconds
    geometry = geometry_for(*flags.picture_size(args), system=args.target)
    analyse_source(args, geometry=geometry)
    attempt = fitting.voiced(
        args, fitting.bake_to_fit(args, geometry=geometry, wanted=span.seconds)
    )
    refuse(args, attempt)
    settled, baked, packed = attempt
    error = verdict.blurred_error(args, baked, packed.blob, geometry=geometry, settled=settled)
    report = bakereport.build_report(
        baked=baked, blob=packed.blob, banks=packed.banks, settled=settled, blurred=error
    )
    wrote = delivery.deliver(args, attempt, geometry=geometry, report=report)
    cartridge = () if args.bake_only else (build_cartridge(args),)
    facts = verdict.facts_of(args, attempt, span=span, geometry=geometry, blurred=error)
    request.say(request.summary(verdict.with_files(facts, (*cartridge, *wrote))))


def checked(args: argparse.Namespace) -> request.Span:
    request.check_files(args.source, args.subtitles)
    _check_choices(args)
    info = request.probed(args.source)
    span = request.span_of(info.duration, start=args.start, duration=args.duration)
    if span.note is not None:
        LOG.info(span.note)
    return span


def _check_choices(args: argparse.Namespace) -> None:
    if args.base_bank is not None and args.bundle is None:
        msg = "--base-bank places the film in your own game, so it needs --bundle"
        raise request.BadRequestError(msg)
    path: Path | None = args.preview
    if path is None or video.is_still(path) or path.suffix.lower() in VIDEO_SUFFIXES:
        return
    msg = f"--preview writes a .mp4, a .mkv or a .png, not {path.name}"
    raise request.BadRequestError(msg)


def geometry_for(columns: int, rows: int, *, system: target.Target) -> bake.Geometry:
    return bake.Geometry(
        columns=columns,
        rows=rows,
        top_row=(bake.VISIBLE_ROWS - rows) // 2,
        left_column=(bake.NAME_TABLE_COLUMNS - columns) // 2,
        pixel_aspect=system.pixel_aspect,
    )


def analyse_source(args: argparse.Namespace, *, geometry: bake.Geometry) -> None:
    args.traits = traits_of(args.source, start=args.start, duration=args.duration)
    margin = captions.margin_for(geometry, args.target, has_menu=args.menu)
    args.captions = captions.load(args.subtitles, args.source, width=geometry.width, margin=margin)
    told = request.announcements(
        args.traits, sidecar=args.captions.sidecar, split_cues=args.captions.split
    )
    for line in told:
        LOG.info(line)
    if args.menu:
        LOG.info(MENU_WARNING)
    if not args.silent and not ffmpeg.has_audio(args.source):
        LOG.info(f"{args.source.name} has no sound track, so the cartridge will be silent")


def refuse(args: argparse.Namespace, attempt: fitting.Attempt) -> None:
    settled, baked, packed = attempt
    if not fitting.fits(attempt, max_banks=args.max_banks):
        output.clear(delivery.film_folder(args.build_dir, args.target))
        seconds = baked.decoded / settled.fps
        raise DoesNotFitError(shortfall(packed.banks, max_banks=args.max_banks, seconds=seconds))
    if baked.encoded.collisions:
        output.clear(delivery.film_folder(args.build_dir, args.target))
        msg = (
            f"{baked.encoded.collisions} tiles landed in a slot the picture still shows, "
            "so no film was written; report this film as a bug"
        )
        raise LimitBrokenError(msg)


def shortfall(banks: int, *, max_banks: int, seconds: float) -> str:
    holds = int(seconds * max_banks / banks)
    needs = f"the film needs {banks} banks of 16 KB and {max_banks} are free"
    if holds < 1:
        return f"{needs}, not enough for one second of it; try a lower --fps"
    return f"{needs}; {max_banks} hold {request.clock(holds)} of it, so try --duration {holds}"


def build_cartridge(args: argparse.Namespace) -> Path:
    system: target.Target = args.target
    LOG.info(f"building the {system.console} cartridge")
    folder = delivery.film_folder(args.build_dir, args.target).resolve()
    command = ["make", "--no-print-directory", "rom", f"TARGET={system.name}", f"FILM_DIR={folder}"]
    subprocess.run(command, check=True, cwd=bundle.ROOT, stdout=sys.stderr)
    wanted = request.output_path(
        args.output, build_dir=args.build_dir, source=args.source, suffix=system.extension
    )
    wanted.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(bundle.ROOT / "build" / f"smsggmedia{system.extension}", wanted)
    return wanted


if __name__ == "__main__":
    raise SystemExit(main())
