from __future__ import annotations

import argparse

import numpy as np
import numpy.typing as npt

from smsggmedia import bake, bakereport, captions, dials, frames, rate, schedule, stream, weave


def bake_film(
    args: argparse.Namespace, *, geometry: bake.Geometry, settled: dials.Dials
) -> bakereport.Baked:
    decoded = captions.caption(
        _decode(args, geometry=geometry, settled=settled),
        args.cues,
        start=args.start,
        fps=settled.fps,
    )
    encoder = _picture_encoder(args, geometry=geometry, settled=settled)
    timed = _scheduled(args, decoded, encoder=encoder, settled=settled)
    fields = stream.defer_closes(timed.frames)
    pace = dials.film_pace(args)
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
        dither=args.dither,
        pace=pace,
        bars=args.traits.bars,
        keys=tuple(timed.keys) or (0,),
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
        slot=rate.fields_for(settled.fps),
        encoder=encoder,
        pace=not args.no_pace,
        keyframe_every=args.seek_every,
    )


def _picture_encoder(
    args: argparse.Namespace, *, geometry: bake.Geometry, settled: dials.Dials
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
        pace=dials.film_pace(args),
    )


def _decode(
    args: argparse.Namespace, *, geometry: bake.Geometry, settled: dials.Dials
) -> list[npt.NDArray[np.uint8]]:
    return list(
        frames.decode(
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
    )
