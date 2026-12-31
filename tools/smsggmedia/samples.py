from __future__ import annotations

from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
from fmvcore import condition, sound

RATE_HZ: Final = 48_000
TAPS: Final = 255
KAISER_BETA: Final = 8.0
ROUNDS: Final = 6
CONDITIONED: Final = condition.Conditioning(
    remove_dc=True, compress=True, normalize=True, soft_clip=True
)
PLAIN: Final = condition.Conditioning(remove_dc=True)
ENVELOPE_BLOCK: Final = 48
ENVELOPE_REACH: Final = 60
CENTRE_FLOOR: Final = 0.01
CENTRE_CEILING: Final = 1.4
LAST_HOLD: Final = 7

Signal = npt.NDArray[np.float64]


def lowpass(signal: Signal, cutoff_hz: float, *, rate_hz: float = RATE_HZ) -> Signal:
    at = np.arange(TAPS) - (TAPS - 1) / 2
    kernel = np.sinc(2 * cutoff_hz / rate_hz * at) * np.kaiser(TAPS, KAISER_BETA)
    padded = np.pad(signal, TAPS // 2)
    return np.convolve(padded, kernel / kernel.sum(), "valid")


def prepared(
    path: Path,
    *,
    start: float,
    duration: float | None,
    cutoff_hz: float,
    length: int,
    settings: condition.Conditioning = CONDITIONED,
) -> Signal:
    heard = sound.decode(path, start=start, duration=duration, rate=RATE_HZ)[:length]
    whole = np.pad(heard.astype(np.float64), (0, length - len(heard)))
    limited = lowpass(whole, cutoff_hz)
    return condition.condition(limited, rate_hz=RATE_HZ, settings=settings)


def edges_of(times: list[int], *, cpu_hz: int) -> Signal:
    at = np.asarray(times, dtype=np.float64) / cpu_hz * RATE_HZ
    return np.append(at, at[-1] + LAST_HOLD)


def held_mean(signal: Signal, edges: Signal) -> Signal:
    total = np.concatenate([[0.0], np.cumsum(signal)])
    whole = np.diff(np.interp(edges, np.arange(len(total)), total))
    return np.asarray(whole / np.diff(edges))


def staircase(values: Signal, edges: Signal, length: int) -> Signal:
    total = np.concatenate([[0.0], np.cumsum(values * np.diff(edges))])
    whole = np.interp(np.arange(length + 1), edges, total, left=0.0, right=total[-1])
    return np.asarray(np.diff(whole))


def solved(signal: Signal, edges: Signal, cutoff_hz: float) -> Signal:
    values = held_mean(signal, edges)
    for _ in range(ROUNDS):
        heard = lowpass(staircase(values, edges, len(signal)), cutoff_hz)
        values = values + held_mean(signal - heard, edges)
    return values


def envelope(signal: Signal) -> Signal:
    whole = len(signal) // ENVELOPE_BLOCK * ENVELOPE_BLOCK
    peaks = np.abs(signal[:whole]).reshape(-1, ENVELOPE_BLOCK).max(axis=1)
    if len(peaks) == 0:
        return np.abs(signal)
    window = 2 * ENVELOPE_REACH + 1
    tops = np.lib.stride_tricks.sliding_window_view(_padded(peaks), window).max(axis=1)
    kernel = np.hanning(window)
    smooth = np.convolve(_padded(tops), kernel / kernel.sum(), "valid")
    at = np.arange(len(signal)) / ENVELOPE_BLOCK - 0.5
    return np.interp(at, np.arange(len(smooth)), smooth)


def _padded(values: Signal) -> Signal:
    return np.pad(values, ENVELOPE_REACH, mode="edge")


def wanted_levels(signal: Signal, edges: Signal, cutoff_hz: float) -> Signal:
    values = solved(signal, edges, cutoff_hz)
    reach = envelope(staircase(np.abs(values), edges, len(signal)))
    centre = np.clip(held_mean(reach, edges) + CENTRE_FLOOR, 0.0, CENTRE_CEILING)
    return np.maximum(0.0, values + centre)
