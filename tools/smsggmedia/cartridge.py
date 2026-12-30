from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import asdict, replace
from pathlib import Path
from typing import Final

import numpy as np
from fmvcore import ffmpeg
from fmvcore.arguments import AUTO
from fmvcore.traits import traits_of

from smsggmedia import (
    bake,
    bakereport,
    bundle,
    captions,
    dials,
    film,
    flags,
    limits,
    output,
    pacing,
    preview,
    rate,
    soundtrack,
    stepdown,
    stream,
    target,
    tune,
)

MENU_WARNING: Final = (
    "warning: --menu keeps 4 of the film's 32 colours for the menu and diagnostics, "
    "so every frame of the picture has 28; leave it off for the best picture"
)


def rom_for(system: target.Target) -> Path:
    return Path("build") / f"smsggmedia{system.extension}"


def fits(*, banks: int, max_banks: int) -> bool:
    return banks <= max_banks


def shortfall(*, banks: int, max_banks: int, seconds: float) -> str:
    if seconds <= 0.0:
        msg = "a source duration must be positive"
        raise ValueError(msg)
    holds = seconds * max_banks / banks
    if holds < 1.0:
        return (
            f"the stream needs {banks} banks and the ceiling is {max_banks}, "
            f"so not even one second of this film fits. Re-run with a lower --fps; "
            "nothing here will shorten the film for you."
        )
    return (
        f"the stream needs {banks} banks and the ceiling is {max_banks}, "
        f"over by {banks - max_banks} banks. "
        f"At this rate {max_banks} banks hold {int(holds) // 60}m{int(holds) % 60:02d}s. "
        f"Re-run with --duration {int(holds)} or a lower --fps; "
        "nothing here will shorten the film for you."
    )


def geometry_for(columns: int, rows: int, *, pixel_aspect: float = 1.0) -> bake.Geometry:
    top = (bake.VISIBLE_ROWS - rows) // 2
    left = (bake.NAME_TABLE_COLUMNS - columns) // 2
    return bake.Geometry(
        columns=columns,
        rows=rows,
        top_row=max(top, 0),
        left_column=max(left, 0),
        pixel_aspect=pixel_aspect,
    )


def show_dial_reports() -> None:
    for stale in tuple(dials.LOG.handlers):
        dials.LOG.removeHandler(stale)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    dials.LOG.addHandler(handler)
    dials.LOG.setLevel(logging.INFO)


def window_seconds(*, start: float, duration: float | None, source_seconds: float) -> float:
    if start >= source_seconds:
        msg = f"--start {start:g} s is past the end of a {source_seconds:.1f} s source"
        raise ValueError(msg)
    remaining = source_seconds - start
    return remaining if duration is None else min(duration, remaining)


def check_budget(*, budget: int, system: target.Target) -> None:
    floor = limits.budget_floor(system)
    if budget < floor:
        msg = (
            f"--budget {budget} is below the {floor} bytes a {system.console} field "
            "needs for its closing run"
        )
        raise ValueError(msg)


def main(argv: list[str] | None = None) -> int:
    parser = flags.build_parser()
    args = parser.parse_args(argv)
    print(f"baking {args.source}", file=sys.stderr)
    status = bake_cartridge(parser, args)
    if status != 0:
        return status
    if args.bake_only:
        print(f"baked into {args.assets}", file=sys.stderr)
        return 0
    return _build_cartridge(args.target)


def _build_cartridge(system: target.Target) -> int:
    print(f"building the {system.console} cartridge", file=sys.stderr)
    command = ["make", "--no-print-directory", "rom", f"TARGET={system.name}"]
    completed = subprocess.run(command, check=False)
    if completed.returncode != 0:
        return completed.returncode
    rom = rom_for(system)
    print(f"{rom}  {rom.stat().st_size} bytes")
    return 0


def bake_cartridge(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    show_dial_reports()
    info = ffmpeg.probe(args.source)
    geometry = geometry_for(
        *flags.picture_size(args), pixel_aspect=limits.PIXEL_ASPECT[args.target.name]
    )
    _describe_source(args.source, info=info, geometry=geometry)
    _announce_silence(args)
    _announce_menu(args)

    wanted = _checked_window(parser, args, source_seconds=info.duration)
    _analyse_source(parser, args, wanted=wanted)
    fitted = bake_to_fit(args, geometry=geometry, wanted=wanted)
    settled, baked, packed = voiced(args, fitted)
    blob, banks = packed.blob, packed.banks
    report = bakereport.build_report(baked=baked, blob=blob, banks=banks, settled=settled)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n")

    refused = _refusal(args, baked=baked, banks=banks, settled=settled)
    if refused is not None:
        output.clear(assets=args.assets, generated=args.generated)
        return refused
    _publish(args, baked=baked, packed=packed, settled=settled, geometry=geometry)
    _summarise(baked.encoded, blob=blob, banks=banks, report=report)
    return 0


def _checked_window(
    parser: argparse.ArgumentParser, args: argparse.Namespace, *, source_seconds: float
) -> float:
    try:
        check_budget(budget=args.budget, system=args.target)
        return window_seconds(
            start=args.start, duration=args.duration, source_seconds=source_seconds
        )
    except ValueError as error:
        parser.error(str(error))


Attempt = tuple[dials.Dials, bakereport.Baked, stream.Packed]


def bake_to_fit(args: argparse.Namespace, *, geometry: bake.Geometry, wanted: float) -> Attempt:
    first = _coarsened_attempt(args, geometry=geometry, wanted=wanted)
    if _fits_cartridge(args, first):
        return first
    steps = stepdown.rungs(first[0].fps, sound=dials.has_sound(args))
    found = stepdown.search(
        steps if args.fps == AUTO else steps[:1],
        lambda rung: _coarsened_attempt(_on_rung(args, rung), geometry=geometry, wanted=wanted),
        lambda attempt: _fits_cartridge(args, attempt),
    )
    if found is None:
        return first
    attempt = with_full_sound(args, found[1], geometry=geometry, wanted=wanted)
    print(stepdown.describe(found[0], pace=attempt[1].pace, banks=args.max_banks))
    return attempt


def with_full_sound(
    args: argparse.Namespace, attempt: Attempt, *, geometry: bake.Geometry, wanted: float
) -> Attempt:
    settled, baked, _ = attempt
    if baked.pace != pacing.HALF:
        return attempt
    held = {key: str(value) for key, value in asdict(settled).items()}
    louder = argparse.Namespace(**{**vars(args), **held, "pace": pacing.FULL})
    tried = bake_attempt(louder, geometry=geometry, wanted=wanted)
    return tried if _fits_cartridge(args, tried) else attempt


def _coarsened_attempt(
    args: argparse.Namespace, *, geometry: bake.Geometry, wanted: float
) -> Attempt:
    first = bake_attempt(args, geometry=geometry, wanted=wanted)
    if args.reuse != AUTO:
        return first
    return stepdown.coarsened(
        first,
        tried=first[0].reuse,
        candidates=tune.DEFAULT_REUSE_CANDIDATES,
        attempt=lambda reuse: bake_attempt(
            argparse.Namespace(**{**vars(args), "reuse": str(reuse)}),
            geometry=geometry,
            wanted=wanted,
        ),
        fits=lambda attempt: _fits_cartridge(args, attempt),
    )


def bake_attempt(args: argparse.Namespace, *, geometry: bake.Geometry, wanted: float) -> Attempt:
    settled = dials.settle_dials(args, geometry=geometry, wanted=wanted)
    baked = film.bake_film(args, geometry=geometry, settled=settled)
    _describe_bake(baked, fps=settled.fps)
    return settled, baked, stream.pack_frames(baked.fields, bank_size=limits.BANK_BYTES)


def voiced(args: argparse.Namespace, attempt: Attempt) -> Attempt:
    settled, baked, _ = attempt
    if baked.pace is None:
        return attempt
    print(f"encoding {baked.samples} samples of sound")
    fields = soundtrack.play(
        args.source,
        baked.woven,
        pace=baked.pace,
        start=args.start,
        duration=args.duration,
        lead=baked.lead,
        restarts=frozenset(key_fields(baked.fields, baked.keys)),
    )
    filled = replace(baked, fields=fields)
    return settled, filled, stream.pack_frames(fields, bank_size=limits.BANK_BYTES)


def _fits_cartridge(args: argparse.Namespace, attempt: Attempt) -> bool:
    return fits(banks=attempt[2].banks, max_banks=args.max_banks)


def _on_rung(args: argparse.Namespace, rung: stepdown.Rung) -> argparse.Namespace:
    changes = {"fps": str(rung.fps), "silent": rung.silent, "pace": rung.pace}
    return argparse.Namespace(**{**vars(args), **changes})


def _analyse_source(
    parser: argparse.ArgumentParser, args: argparse.Namespace, *, wanted: float
) -> None:
    args.traits = traits_of(args.source, start=args.start, duration=wanted)
    if args.traits.bars is not None:
        print("cropping bars baked into the source: {}x{} at {},{}".format(*args.traits.bars))
    if args.traits.interlaced:
        print("the source is interlaced; joining its fields back into whole frames")
    try:
        args.cues = captions.load(args.subtitles, args.source)
    except FileNotFoundError as error:
        parser.error(str(error))
    if args.cues:
        print(f"burning {len(args.cues)} subtitles into the picture")


def _describe_bake(baked: bakereport.Baked, *, fps: float) -> None:
    print(f"decoded {baked.decoded} frames at {fps} fps")
    if baked.unshown_tail:
        print(f"the clock passed the last {baked.unshown_tail} decoded frames before they fit")


def _announce_menu(args: argparse.Namespace) -> None:
    if args.menu:
        print(MENU_WARNING, file=sys.stderr)


def _announce_silence(args: argparse.Namespace) -> None:
    if not args.silent and not ffmpeg.has_audio(args.source):
        print(
            f"{args.source} carries no audio track, so the cartridge will be silent. "
            "Nothing is wrong with the video; there is simply no soundtrack to encode.",
            file=sys.stderr,
        )


def _describe_source(source: Path, *, info: ffmpeg.SourceInfo, geometry: bake.Geometry) -> None:
    print(
        f"source {source.name}: {info.width}x{info.height}, "
        f"{info.fps:.2f} fps, {info.duration:.1f} s"
    )
    print(
        f"picture {geometry.width}x{geometry.height} "
        f"at row {geometry.top_row}, column {geometry.left_column}"
    )


def _refusal(
    args: argparse.Namespace, *, baked: bakereport.Baked, banks: int, settled: dials.Dials
) -> int | None:
    if not fits(banks=banks, max_banks=args.max_banks):
        print(shortfall(banks=banks, max_banks=args.max_banks, seconds=baked.decoded / settled.fps))
        return 2
    if baked.encoded.collisions:
        print(f"{baked.encoded.collisions} slot collisions; no film was written")
        return 1
    return None


def _publish(
    args: argparse.Namespace,
    *,
    baked: bakereport.Baked,
    packed: stream.Packed,
    settled: dials.Dials,
    geometry: bake.Geometry,
) -> None:
    output.publish(
        assets=args.assets,
        generated=args.generated,
        blob=packed.blob,
        banks=packed.banks,
        frame_count=len(baked.fields),
        field_count=sum(len(frame) for frame in baked.fields),
        hold_fields=rate.fields_for(settled.fps),
        keys=seek_points(baked, packed),
        menu=args.menu,
    )
    if args.bundle is not None:
        _write_bundle(args, baked=baked, packed=packed, geometry=geometry)
    if args.preview is not None:
        _write_preview(args.preview, blob=packed.blob, sources=baked.sources, geometry=geometry)
        print(f"preview written to {args.preview}")


def _write_bundle(
    args: argparse.Namespace,
    *,
    baked: bakereport.Baked,
    packed: stream.Packed,
    geometry: bake.Geometry,
) -> None:
    fields = sum(len(frame) for frame in baked.fields)
    figures = bundle.Figures(
        seconds=fields / limits.NTSC_FIELD_HZ,
        frames=len(baked.fields),
        fields=fields,
        banks=packed.banks,
        columns=geometry.columns,
        rows=geometry.rows,
        keys=len(baked.keys),
        sound=baked.samples > 0,
    )
    guide = bundle.write(
        target=args.bundle,
        assets=args.assets,
        generated=args.generated,
        figures=figures,
        system=args.target,
    )
    print(f"bundle written to {args.bundle}; start with {guide}")


def key_fields(fields: list[list[bytes]], keys: Sequence[int]) -> list[int]:
    return [sum(len(frame) for frame in fields[:index]) for index in keys]


def seek_points(baked: bakereport.Baked, packed: stream.Packed) -> tuple[output.Key, ...]:
    fields_before = key_fields(baked.fields, baked.keys)
    return tuple(
        output.Key(
            bank=packed.starts[index][0],
            offset=packed.starts[index][1],
            frame=index,
            field=fields,
        )
        for index, fields in zip(baked.keys, fields_before, strict=True)
    )


def _write_preview(
    path: Path, *, blob: bytes, sources: list[np.ndarray], geometry: bake.Geometry
) -> None:
    if preview.wants_video(path):
        preview.write_video(path, blob=blob, geometry=geometry)
        return
    preview.write(path, blob=blob, sources=sources, geometry=geometry)


def _summarise(
    encoded: bake.Encoded, *, blob: bytes, banks: int, report: dict[str, float | list[int] | None]
) -> None:
    print(
        f"stream {len(blob)} bytes across {banks} banks, "
        f"{report['fields_per_frame']} fields per frame, "
        f"{report['effective_fps']} fps on NTSC, "
        f"lag median {report['lag_median_s']} s, worst {report['lag_max_s']} s"
    )
    print(
        f"uploaded {encoded.uploaded} patterns, "
        f"{encoded.unplaced} cells left stale, "
        f"{encoded.collisions} slot collisions, "
        f"error {encoded.error:.5f}"
    )


if __name__ == "__main__":
    raise SystemExit(main())
