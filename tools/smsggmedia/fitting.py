from __future__ import annotations

import argparse
import logging
from dataclasses import asdict, replace
from typing import Final

from fmvcore.arguments import AUTO

from smsggmedia import (
    bake,
    bakereport,
    dials,
    film,
    flags,
    limits,
    pacing,
    soundtrack,
    stepdown,
    stream,
    tune,
)

LOG: Final = logging.getLogger(__name__)

Attempt = tuple[dials.Dials, bakereport.Baked, stream.Packed]


def fits(attempt: Attempt, *, max_banks: int) -> bool:
    return attempt[2].banks <= max_banks


def bake_to_fit(args: argparse.Namespace, *, geometry: bake.Geometry, wanted: float) -> Attempt:
    first = _coarsened(args, geometry=geometry, wanted=wanted)
    if fits(first, max_banks=args.max_banks):
        return first
    steps = stepdown.rungs(first[0].fps, sound=dials.has_sound(args))
    found = stepdown.search(
        steps if args.fps == AUTO else steps[:1],
        lambda rung: _coarsened(_on_rung(args, rung), geometry=geometry, wanted=wanted),
        lambda attempt: fits(attempt, max_banks=args.max_banks),
    )
    if found is None:
        return first
    attempt = with_full_sound(args, found[1], geometry=geometry, wanted=wanted)
    LOG.info(stepdown.describe(found[0], pace=attempt[1].pace, banks=args.max_banks))
    return attempt


def with_full_sound(
    args: argparse.Namespace, attempt: Attempt, *, geometry: bake.Geometry, wanted: float
) -> Attempt:
    settled, baked, _ = attempt
    if baked.pace is None or not baked.pace.slow:
        return attempt
    held = {key: str(value) for key, value in asdict(settled).items()}
    louder = _changed(args, **held, pace=pacing.FULL)
    tried = bake_attempt(louder, geometry=geometry, wanted=wanted)
    return tried if fits(tried, max_banks=args.max_banks) else attempt


def _coarsened(args: argparse.Namespace, *, geometry: bake.Geometry, wanted: float) -> Attempt:
    first = bake_attempt(args, geometry=geometry, wanted=wanted)
    if args.reuse != AUTO:
        return first
    return stepdown.coarsened(
        first,
        tried=first[0].reuse,
        candidates=tune.DEFAULT_REUSE_CANDIDATES,
        attempt=lambda reuse: bake_attempt(
            _changed(args, reuse=str(reuse)), geometry=geometry, wanted=wanted
        ),
        fits=lambda attempt: fits(attempt, max_banks=args.max_banks),
    )


def bake_attempt(args: argparse.Namespace, *, geometry: bake.Geometry, wanted: float) -> Attempt:
    settled = dials.settle_dials(args, geometry=geometry, wanted=wanted)
    baked = film.bake_film(args, geometry=geometry, settled=settled)
    LOG.info(f"decoded {baked.decoded} frames at {settled.fps:g} fps")
    if baked.unshown_tail:
        LOG.info(f"the clock passed the last {baked.unshown_tail} decoded frames before they fit")
    return settled, baked, stream.pack_frames(baked.fields, bank_size=limits.BANK_BYTES)


def voiced(args: argparse.Namespace, attempt: Attempt) -> Attempt:
    settled, baked, _ = attempt
    if baked.pace is None:
        return attempt
    LOG.info(f"encoding {baked.samples} samples of sound")
    fields = soundtrack.play(
        args.source,
        baked.woven,
        pace=baked.pace,
        start=args.start,
        duration=args.duration,
        lead=baked.lead,
        restarts=frozenset(key_fields(baked)),
        conditioned=args.condition == flags.ON,
    )
    filled = replace(baked, fields=fields)
    return settled, filled, stream.pack_frames(fields, bank_size=limits.BANK_BYTES)


def key_fields(baked: bakereport.Baked) -> list[int]:
    return [sum(len(frame) for frame in baked.fields[:index]) for index in baked.keys]


def _on_rung(args: argparse.Namespace, rung: stepdown.Rung) -> argparse.Namespace:
    return _changed(args, fps=str(rung.fps), silent=rung.silent, pace=rung.pace)


def _changed(args: argparse.Namespace, **changes: object) -> argparse.Namespace:
    return argparse.Namespace(**{**vars(args), **changes})
