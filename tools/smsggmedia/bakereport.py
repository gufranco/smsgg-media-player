from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt
from fmvcore import source

from smsggmedia import bake, dials, limits, output

P90: Final = 0.9
MOST_MERGED_SHOWN: Final = 3


@dataclass(frozen=True, slots=True)
class Baked:
    encoded: bake.Encoded
    fields: list[list[bytes]]
    decoded: int
    lags: list[float]
    lead: int
    unshown_tail: int
    dither: float
    sources: list[npt.NDArray[np.uint8]]
    sound_writes: int = 0
    pan_writes: int = 0
    bars: source.Bars | None = None
    keys: tuple[int, ...] = (0,)


def most_merged(per_frame: list[int]) -> list[int]:
    ranked = sorted(range(len(per_frame)), key=lambda index: -per_frame[index])
    return [index for index in ranked[:MOST_MERGED_SHOWN] if per_frame[index] > 0]


def build_report(
    *, baked: Baked, blob: bytes, banks: int, settled: dials.Dials
) -> dict[str, float | list[int] | None]:
    return {
        **_timing_report(baked, blob=blob, banks=banks),
        **_picture_report(baked),
        "denoise": settled.denoise,
        "reuse": settled.reuse,
        "dither": baked.dither,
        "fps": settled.fps,
        "sound_writes": baked.sound_writes,
        "pan_writes": baked.pan_writes,
        "bars": list(baked.bars) if baked.bars is not None else None,
    }


def _timing_report(baked: Baked, *, blob: bytes, banks: int) -> dict[str, float | list[int] | None]:
    frames_shown = len(baked.encoded.frames)
    per_frame = [len(chunks) for chunks in baked.fields]
    chunks = sum(per_frame)
    played = chunks / limits.NTSC_FIELD_HZ
    return {
        "frames": frames_shown,
        "frames_decoded": baked.decoded,
        "chunks": chunks,
        "banks": banks,
        "bytes": len(blob),
        "fields_per_frame": round(chunks / frames_shown, 2),
        "effective_fps": round(frames_shown / played, 2) if played else 0.0,
        "lag_median_s": round(float(np.median(baked.lags)), 3),
        "lag_max_s": round(max(baked.lags), 3),
        "lead_fields": baked.lead,
        "frames_unshown_at_end": baked.unshown_tail,
        "worst_frame_fields": max(per_frame),
        "fields_p90": output.nearest_rank(per_frame, P90),
    }


def _picture_report(baked: Baked) -> dict[str, float | list[int] | None]:
    encoded = baked.encoded
    return {
        "patterns_uploaded": encoded.uploaded,
        "cells_left_stale": encoded.unplaced,
        "slot_collisions": encoded.collisions,
        "cells_merged": sum(encoded.per_frame_merged),
        "most_merged_frames": most_merged(encoded.per_frame_merged),
        "displayed_error": round(encoded.error, 5),
        "working_set_error": round(encoded.working_set, 5),
    }
