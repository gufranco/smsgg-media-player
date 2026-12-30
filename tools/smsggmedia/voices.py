from __future__ import annotations

from collections.abc import Sequence
from typing import Final

import numpy as np
import numpy.typing as npt

VOICES: Final = 3
LEVELS: Final = 16
SILENT: Final = 15
STEP_DB: Final = 2.0
ATTENUATE: Final = 0x90
VOICE_SHIFT: Final = 5
CHOICES: Final = VOICES * LEVELS
WIDTH: Final = 48
SWING: Final = 1.05
GAINS: Final = np.append(10 ** (-STEP_DB * np.arange(SILENT) / 20), 0.0)

Values = npt.NDArray[np.float64]
Picks = npt.NDArray[np.int64]


def encode(
    wanted: Values, holds: Values, *, forced: Sequence[int | None], width: int = WIDTH
) -> bytes:
    state, cost = np.zeros((1, VOICES)), np.zeros(1)
    parents: list[Picks] = []
    picks: list[Picks] = []
    weights = holds / holds.mean()
    for level, weight, voice in zip(wanted * SWING, weights, forced, strict=True):
        total = _costs(state, cost, float(level), float(weight), voice)
        best = _cheapest(total, width)
        parent, pick = best // CHOICES, best % CHOICES
        state = state[parent]
        state[np.arange(len(best)), pick // LEVELS] = GAINS[pick % LEVELS]
        cost = total[best] - total[best].min()
        parents.append(parent)
        picks.append(pick)
    return _traced(parents, picks, int(cost.argmin()))


def _costs(state: Values, cost: Values, level: float, weight: float, voice: int | None) -> Values:
    others = state.sum(axis=1)[:, None] - state
    heard = others[:, :, None] + GAINS[None, None, :]
    total = cost[:, None, None] + weight * (heard - level) ** 2
    if voice is not None:
        barred = np.arange(VOICES) != voice
        total[:, barred, :] = np.inf
    return np.asarray(total.ravel(), dtype=np.float64)


def _cheapest(total: Values, width: int) -> Picks:
    count = min(width, int(np.isfinite(total).sum()))
    edge = np.partition(total, count - 1)[count - 1]
    under = np.flatnonzero(total < edge)
    tied = np.flatnonzero(total == edge)[: count - len(under)]
    return np.concatenate([under, tied])


def _traced(parents: list[Picks], picks: list[Picks], last: int) -> bytes:
    out = bytearray(len(picks))
    at = last
    for index in range(len(picks) - 1, -1, -1):
        out[index] = _attenuation(int(picks[index][at]))
        at = int(parents[index][at])
    return bytes(out)


def _attenuation(pick: int) -> int:
    voice, level = divmod(pick, LEVELS)
    return ATTENUATE | voice << VOICE_SHIFT | level
