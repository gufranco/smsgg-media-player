from __future__ import annotations

import functools
from collections.abc import Callable
from dataclasses import dataclass

from fmvcore import ladder

from smsggmedia import pacing, rate


@dataclass(frozen=True, slots=True)
class Rung:
    fps: float
    silent: bool
    pace: pacing.Pace = pacing.FULL


def rungs(settled_fps: float, *, sound: bool) -> list[Rung]:
    slower = [fps for fps in rate.DEFAULT_RATE_CANDIDATES if fps < settled_fps]
    if not sound:
        return [Rung(fps=fps, silent=True) for fps in slower]
    voiced = [Rung(fps=fps, silent=False, pace=pacing.HALF) for fps in (settled_fps, *slower)]
    return [*voiced, Rung(fps=voiced[-1].fps, silent=True)]


def describe(rung: Rung, *, pace: pacing.Pace | None, banks: int) -> str:
    sound = "" if pace is None or not pace.slow else f" with {pace.nominal_hz:.0f} Hz sound"
    said = " without sound" if pace is None else sound
    room = f"{banks} bank" if banks == 1 else f"{banks} banks"
    return f"stepped down to {rung.fps:g} fps{said} to fit {room}"


def search[Result](
    steps: list[Rung],
    attempt: Callable[[Rung], Result],
    fits: Callable[[Result], bool],
) -> tuple[Rung, Result] | None:
    @functools.cache
    def tried(index: int) -> Result:
        return attempt(steps[index])

    found = ladder.first_fit(len(steps), lambda index: fits(tried(index)))
    return None if found is None else (steps[found], tried(found))


def coarsened[Result](
    first: Result,
    *,
    tried: float,
    candidates: tuple[float, ...],
    attempt: Callable[[float], Result],
    fits: Callable[[Result], bool],
) -> Result:
    result = first
    for reuse in sorted(value for value in candidates if value > tried):
        if fits(result):
            return result
        result = attempt(reuse)
    return result
