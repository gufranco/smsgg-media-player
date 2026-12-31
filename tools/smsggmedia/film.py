from __future__ import annotations

import argparse
from collections.abc import Iterator

import numpy as np
import numpy.typing as npt

from smsggmedia import (
    bake,
    bakereport,
    captions,
    dials,
    frames,
    pacing,
    rate,
    schedule,
    stream,
    weave,
)


def bake_film(
    args: argparse.Namespace, *, geometry: bake.Geometry, settled: dials.Dials
) -> bakereport.Baked:
    decoded = list(decode(args, geometry=geometry, settled=settled))
    pace = dials.film_pace(args)
    return bake_frames(args, decoded, geometry=geometry, settled=settled, pace=pace)


def bake_frames(
    args: argparse.Namespace,
    decoded: list[npt.NDArray[np.uint8]],
    *,
    geometry: bake.Geometry,
    settled: dials.Dials,
    pace: pacing.Pace | None,
) -> bakereport.Baked:
    encoder = _picture_encoder(args, geometry=geometry, settled=settled, pace=pace)
    timed = _scheduled(args, decoded, encoder=encoder, settled=settled)
    fields = stream.defer_closes(timed.frames)
    woven = [] if pace is None else weave.weave_film(fields, pace=pace)
    return bakereport.Baked(
        encoded=encoder.result(),
        fields=[[chunk.data for chunk in frame] for frame in woven] or fields,
        woven=woven,
        decoded=len(decoded),
        lags=timed.lags,
        lead=timed.lead,
        unshown_tail=timed.unshown_tail,
        sources=[decoded[pick] for pick in timed.picks],
        picks=tuple(timed.picks),
        dither=args.dither,
        pace=pace,
        bars=args.traits.bars,
        keys=tuple(timed.keys) or (0,),
        timing=args.target.timing,
    )


def _scheduled(
    args: argparse.Namespace,
    decoded: list[npt.NDArray[np.uint8]],
    *,
    encoder: bake.Encoder,
    settled: dials.Dials,
) -> schedule.Schedule:
    return schedule.by_clock(
        decoded,
        fps=settled.fps,
        slot=rate.fields_for(settled.fps, timing=args.target.timing),
        encoder=encoder,
        pace=not args.no_pace,
        keyframe_every=args.seek_every,
    )


def _picture_encoder(
    args: argparse.Namespace,
    *,
    geometry: bake.Geometry,
    settled: dials.Dials,
    pace: pacing.Pace | None,
) -> bake.Encoder:
    return bake.Encoder(
        geometry=geometry,
        budget=args.budget,
        cap=args.cap,
        reuse_threshold=settled.reuse,
        upload_ceiling=args.upload_ceiling,
        dither=args.dither,
        system=args.target,
        menu=args.menu,
        pace=pace,
    )


def decode(
    args: argparse.Namespace, *, geometry: bake.Geometry, settled: dials.Dials
) -> Iterator[npt.NDArray[np.uint8]]:
    decoded = frames.decode(
        args.source,
        width=geometry.width,
        height=geometry.height,
        fps=settled.fps,
        start=args.start,
        duration=args.duration,
        scaler=args.scaler,
        denoise=settled.denoise,
        traits=args.traits,
        pixel_aspect=geometry.pixel_aspect,
    )
    for index, frame in enumerate(decoded):
        yield captions.captioned(frame, args.captions, args.start + index / settled.fps)
