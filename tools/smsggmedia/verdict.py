from __future__ import annotations

import argparse
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Final

import numpy as np
from fmvcore import colour, request

from smsggmedia import bake, bakereport, capture, dials, film, fitting, limits

MOST_SCORED: Final = 60


def blurred_error(
    args: argparse.Namespace,
    baked: bakereport.Baked,
    blob: bytes,
    *,
    geometry: bake.Geometry,
    settled: dials.Dials,
) -> float:
    scored = scored_frames(len(baked.picks))
    shown = capture.frames_shown(blob, scored, geometry=geometry)
    picks = [baked.picks[index] for index in scored]
    clean = replace(settled, denoise=0.0)
    wanted = _picked(film.decode(args, geometry=geometry, settled=clean), picks)
    return float(
        np.mean(
            [
                colour.blurred_error(seen[np.newaxis], source[np.newaxis])
                for seen, source in zip(shown, wanted, strict=True)
            ]
        )
    )


def scored_frames(count: int) -> list[int]:
    return sorted({int(at) for at in np.linspace(0, count - 1, min(MOST_SCORED, count))})


def _picked(frames: Iterator[capture.Frame], picks: list[int]) -> Iterator[capture.Frame]:
    wanted = frozenset(picks)
    return (frame for index, frame in enumerate(frames) if index in wanted)


def facts_of(
    args: argparse.Namespace,
    attempt: fitting.Attempt,
    *,
    span: request.Span,
    geometry: bake.Geometry,
    blurred: float,
) -> request.Facts:
    settled, baked, packed = attempt
    fields = sum(len(frame) for frame in baked.fields)
    kilobytes = packed.banks * limits.BANK_BYTES // 1024
    return request.Facts(
        film=args.source.name,
        span=span,
        size=(geometry.width, geometry.height),
        fps=len(baked.fields) * baked.timing.field_hz / fields,
        settings=f"denoise {settled.denoise:g}, reuse {settled.reuse:g}, dither {args.dither:g}",
        sound_hz=bakereport.sample_rate(baked) if baked.samples else None,
        blurred_error=blurred,
        room=f"{packed.banks} of {args.max_banks} banks, {kilobytes} KB",
    )


def with_files(facts: request.Facts, wrote: tuple[Path, ...]) -> request.Facts:
    return replace(facts, wrote=wrote)
