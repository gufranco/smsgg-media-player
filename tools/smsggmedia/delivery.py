from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Final

from fmvcore import video

from smsggmedia import (
    bake,
    bakereport,
    bundle,
    dials,
    fitting,
    flags,
    limits,
    menu,
    output,
    preview,
    psgplay,
    rate,
    samples,
    stream,
    target,
)

MILLI: Final = 1000
PERCENT: Final = 100
FILM_FOLDER: Final = "film"


def film_folder(build_dir: Path, system: target.Target) -> Path:
    return build_dir / FILM_FOLDER / system.name


def deliver(
    args: argparse.Namespace,
    attempt: fitting.Attempt,
    *,
    geometry: bake.Geometry,
    report: dict[str, bakereport.Figure],
) -> tuple[Path, ...]:
    settled, baked, packed = attempt
    folder = film_folder(args.build_dir, args.target)
    film = film_of(args, baked=baked, packed=packed, settled=settled, geometry=geometry)
    output.publish(folder=folder, blob=packed.blob, film=film, version=bundle.version())
    wrote = [_bundle(args, baked=baked, packed=packed, geometry=geometry)]
    wrote += [_preview(args, baked=baked, blob=packed.blob, geometry=geometry)]
    wrote += [_report(args.report, report)]
    return tuple(path for path in wrote if path is not None)


def film_of(
    args: argparse.Namespace,
    *,
    baked: bakereport.Baked,
    packed: stream.Packed,
    settled: dials.Dials,
    geometry: bake.Geometry,
) -> output.Film:
    fields = sum(len(frame) for frame in baked.fields)
    return output.Film(
        banks=packed.banks,
        frames=len(baked.fields),
        fields=fields,
        hold_fields=rate.fields_for(settled.fps, timing=baked.timing),
        seconds=round(fields / baked.timing.field_hz),
        field_milli=round(baked.timing.field_hz * MILLI),
        keys=seek_points(baked, packed),
        menu=args.menu,
        facts=facts_of(args, baked=baked, packed=packed, settled=settled, geometry=geometry),
    )


def facts_of(
    args: argparse.Namespace,
    *,
    baked: bakereport.Baked,
    packed: stream.Packed,
    settled: dials.Dials,
    geometry: bake.Geometry,
) -> output.Facts:
    return output.Facts(
        width=geometry.width,
        height=geometry.height,
        fps=round(settled.fps),
        slot=rate.fields_for(settled.fps, timing=baked.timing),
        reuse=round(settled.reuse * MILLI),
        noise=round(settled.denoise),
        rom=round(PERCENT * packed.banks / limits.DEFAULT_MAX_BANKS),
        audio_hz=round(bakereport.sample_rate(baked)),
        tiles=menu.FILM_SLOTS if args.menu else bake.PATTERN_SLOTS,
    )


def seek_points(baked: bakereport.Baked, packed: stream.Packed) -> tuple[output.Key, ...]:
    return tuple(
        output.Key(
            bank=packed.starts[index][0],
            offset=packed.starts[index][1],
            frame=index,
            field=field,
        )
        for index, field in zip(baked.keys, fitting.key_fields(baked), strict=True)
    )


def _bundle(
    args: argparse.Namespace,
    *,
    baked: bakereport.Baked,
    packed: stream.Packed,
    geometry: bake.Geometry,
) -> Path | None:
    if args.bundle is None:
        return None
    fields = sum(len(frame) for frame in baked.fields)
    figures = bundle.Figures(
        seconds=fields / baked.timing.field_hz,
        frames=len(baked.fields),
        fields=fields,
        banks=packed.banks,
        columns=geometry.columns,
        rows=geometry.rows,
        keys=len(baked.keys),
        sound=baked.samples > 0,
        menu=args.menu,
    )
    return bundle.write(
        target=args.bundle,
        film=film_folder(args.build_dir, args.target),
        figures=figures,
        system=args.target,
        base_bank=flags.first_bank(args),
    )


def _preview(
    args: argparse.Namespace, *, baked: bakereport.Baked, blob: bytes, geometry: bake.Geometry
) -> Path | None:
    path: Path | None = args.preview
    if path is None:
        return None
    if video.is_still(path):
        preview.write(path, blob=blob, sources=baked.sources, geometry=geometry)
        return path
    preview.write_video(path, blob=blob, geometry=geometry, rate=baked.timing.field_rate)
    if baked.samples:
        heard = psgplay.samples_of(blob, timing=baked.timing)
        sound = psgplay.pcm(psgplay.render(heard, timing=baked.timing))
        video.add_sound(path, sound, rate=samples.RATE_HZ)
    return path


def _report(path: Path | None, report: dict[str, bakereport.Figure]) -> Path | None:
    if path is None:
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n")
    return path
