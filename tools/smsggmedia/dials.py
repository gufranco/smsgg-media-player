from __future__ import annotations

import argparse
import logging
from dataclasses import asdict, dataclass, replace
from typing import Final

from fmvcore import ffmpeg, memory
from fmvcore.arguments import AUTO

from smsggmedia import bake, limits, pacing, rate, stream, tune

LOG: Final = logging.getLogger(__name__)

RATE_SEARCH_DENOISE: Final = 2.0
SEARCH_VERSION: Final = 1
SETTINGS: Final = "settings"
REMEMBERED: Final = (
    "start",
    "fps",
    "denoise",
    "reuse",
    "dither",
    "scaler",
    "budget",
    "cap",
    "upload_ceiling",
    "max_banks",
    "menu",
)


@dataclass(frozen=True, slots=True)
class Dials:
    fps: float
    denoise: float
    reuse: float


def resolve_denoise(
    requested: str,
    footage: tune.Footage,
    settings: tune.EncodeSettings,
    *,
    fps: float,
    max_per_frame: float,
) -> float:
    if requested != AUTO:
        return float(requested)

    choice = tune.pick_denoise(footage, settings, fps=fps, max_per_frame=max_per_frame)
    LOG.info(f"denoise auto: chose {choice.value:.1f} of {len(choice.scores)} candidates")
    LOG.info(choice.table())
    if not choice.fits:
        LOG.info(f"    none fit {max_per_frame:.0f} B/frame; took the cheapest")
    return choice.value


def resolve_rate(
    requested: str,
    footage: tune.Footage,
    settings: tune.EncodeSettings,
    *,
    denoise: float,
) -> float:
    if requested != AUTO:
        return float(requested)

    choice = rate.pick_rate(footage, settings, denoise=denoise)
    LOG.info(f"fps auto: chose {choice.value:.0f} of {len(choice.scores)} candidates")
    LOG.info(choice.table())
    if not choice.fits:
        LOG.info(
            f"    none held {rate.ON_TIME_TARGET * 100:.0f}% of frames on time; took the slowest"
        )
    return choice.value


def resolve_reuse(
    requested: str,
    footage: tune.Footage,
    settings: tune.EncodeSettings,
    *,
    fps: float,
    denoise: float,
    max_per_frame: float,
) -> float:
    if requested != AUTO:
        return float(requested)

    bar = replace(tune.REUSE_BAR, max_per_frame=max_per_frame)
    choice = tune.pick_reuse(footage, settings, fps=fps, denoise=denoise, bar=bar)
    LOG.info(f"reuse auto: chose {choice.value:.4f} of {len(choice.scores)} candidates")
    LOG.info(choice.table())
    if not choice.fits:
        LOG.info(f"    none fit {max_per_frame:.0f} B/frame; took the cheapest")
    if choice.stale_waived:
        LOG.info("    every candidate left too many cells stale; chose among them anyway")
    return choice.value


def room_per_frame(
    *, max_banks: int, frame_count: float, fields: int, pace: pacing.Pace | None = None
) -> float:
    if frame_count <= 0.0:
        msg = "a film needs at least one frame"
        raise ValueError(msg)

    total = max_banks * limits.BANK_BYTES / frame_count
    sound = 0 if pace is None else fields * pace.field_bytes
    return max(total - (fields - 1) * stream.TERMINATOR - sound, 1.0)


def has_sound(args: argparse.Namespace) -> bool:
    return not args.silent and ffmpeg.has_audio(args.source)


def film_pace(args: argparse.Namespace) -> pacing.Pace | None:
    if not has_sound(args):
        return None
    pace: pacing.Pace = args.pace.on(args.target.timing)
    return pace.with_menu() if args.menu else pace


def footage_of(args: argparse.Namespace, *, wanted: float) -> tune.Footage:
    return tune.Footage(
        args.source, start=args.start, duration=wanted, scaler=args.scaler, traits=args.traits
    )


def settings_of(args: argparse.Namespace, *, geometry: bake.Geometry) -> tune.EncodeSettings:
    return tune.EncodeSettings(
        geometry,
        budget=args.budget,
        cap=args.cap,
        reuse=bake.DEFAULT_REUSE if args.reuse == AUTO else float(args.reuse),
        upload_ceiling=args.upload_ceiling,
        dither=args.dither,
        system=args.target,
        menu=args.menu,
        pace=film_pace(args),
    )


def sound_bytes(settings: tune.EncodeSettings) -> float:
    if settings.pace is None:
        return 0.0
    return settings.pace.field_bytes * settings.system.timing.field_hz


def settle_dials(args: argparse.Namespace, *, geometry: bake.Geometry, wanted: float) -> Dials:
    if args.cache is None:
        return measure_dials(args, geometry=geometry, wanted=wanted)
    store = memory.Memory(args.cache, SEARCH_VERSION)
    params = _asked(args, geometry=geometry, wanted=wanted)
    key = store.key_for(args.source, params)
    known = store.recall(key).get(SETTINGS)
    if isinstance(known, dict):
        LOG.info(f"settings remembered in {args.cache}")
        return Dials(**known)
    settled = measure_dials(args, geometry=geometry, wanted=wanted)
    store.describe(key, source=args.source, params=params)
    store.remember(key, {SETTINGS: asdict(settled)})
    return settled


def _asked(
    args: argparse.Namespace, *, geometry: bake.Geometry, wanted: float
) -> dict[str, object]:
    chosen = {name: getattr(args, name) for name in REMEMBERED}
    pace = film_pace(args)
    return {
        **chosen,
        "seconds": wanted,
        "geometry": asdict(geometry),
        "target": args.target.name,
        "region": args.target.timing.name,
        "sample_lines": None if pace is None else pace.lines,
    }


def measure_dials(args: argparse.Namespace, *, geometry: bake.Geometry, wanted: float) -> Dials:
    footage = footage_of(args, wanted=wanted)
    settings = settings_of(args, geometry=geometry)
    rate_denoise = RATE_SEARCH_DENOISE if args.denoise == AUTO else float(args.denoise)
    fps = resolve_rate(args.fps, footage, settings, denoise=rate_denoise)
    room = room_per_frame(
        max_banks=args.max_banks,
        frame_count=wanted * fps,
        fields=rate.fields_for(fps, timing=args.target.timing),
        pace=settings.pace,
    )
    denoise = resolve_denoise(args.denoise, footage, settings, fps=fps, max_per_frame=room)
    reuse = resolve_reuse(
        args.reuse, footage, settings, fps=fps, denoise=denoise, max_per_frame=room
    )
    return Dials(fps=fps, denoise=denoise, reuse=reuse)
