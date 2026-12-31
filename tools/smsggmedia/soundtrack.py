from __future__ import annotations

from collections.abc import Collection
from pathlib import Path

import numpy as np

from smsggmedia import pacing, samples, voices, weave


def forced_voices(
    frames: list[list[weave.Woven]], *, restarts: Collection[int]
) -> list[int | None]:
    chunks = [woven for frame in frames for woven in frame]
    return [
        order if field in restarts and order < voices.VOICES else None
        for field, woven in enumerate(chunks)
        for order in range(len(woven.slots))
    ]


def play(
    source: Path,
    frames: list[list[weave.Woven]],
    *,
    pace: pacing.Pace,
    start: float,
    duration: float | None,
    lead: int,
    restarts: Collection[int],
    conditioned: bool = True,
) -> list[list[bytes]]:
    late = lead * pace.timing.field_cycles
    edges = samples.edges_of(
        [time - late for time in weave.film_times(frames, timing=pace.timing)],
        cpu_hz=pace.timing.cpu_hz,
    )
    heard = samples.prepared(
        source,
        start=start,
        duration=duration,
        cutoff_hz=pace.cutoff_hz,
        length=int(np.ceil(edges[-1])),
        settings=samples.CONDITIONED if conditioned else samples.PLAIN,
    )
    wanted = samples.wanted_levels(heard, edges, pace.cutoff_hz)
    forced = forced_voices(frames, restarts=restarts)
    return weave.filled(frames, voices.encode(wanted, np.diff(edges), forced=forced))
