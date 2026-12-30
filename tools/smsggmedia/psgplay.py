from __future__ import annotations

import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt

from smsggmedia import console, pacing, replay, samples, stream, voices, weave

COUPLING_REACH: Final = 1200
SAMPLE_BYTES: Final = 2
HEADROOM: Final = 0.8
FULL_SCALE: Final = 32767

Samples = npt.NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class Sample:
    at: int
    value: int


def samples_of(blob: bytes) -> list[Sample]:
    return [
        Sample(at=sample.at + field * pacing.FIELD_CYCLES, value=sample.value)
        for field, chunk in enumerate(replay.frames_of(blob))
        for sample in chunk_samples(chunk)
    ]


def chunk_samples(chunk: bytes, *, start: int = weave.START_CYCLES) -> list[Sample]:
    clock = start + pacing.ENTRY_CYCLES
    heard: list[Sample] = []
    pos = 0
    while chunk[pos] not in stream.ENDS:
        size = replay.run_bytes(chunk, pos)
        run = chunk[pos : pos + size]
        heard += _spoken(run, clock)
        clock += _spent(run)
        pos += size
    rest = chunk[pos + stream.TERMINATOR :]
    return [*heard, *_rested(rest)] if rest else heard


def _spoken(run: bytes, clock: int) -> list[Sample]:
    if run[0] == pacing.SAMPLE:
        return [Sample(at=clock + pacing.SAMPLE_WRITE, value=run[1])]
    pace = pacing.voiced(run[0])
    if pace is None:
        return []
    first = clock + pace.header + pacing.BLOCK_WRITE
    values = run[stream.VRAM_HEADER :: pace.segment + 1]
    return [Sample(at=first + i * pace.block, value=value) for i, value in enumerate(values)]


def _spent(run: bytes) -> int:
    kind = run[0]
    if kind == pacing.SAMPLE:
        return pacing.SAMPLE_CYCLES
    if kind == stream.VRAM:
        return pacing.PLAIN_CYCLES + pacing.BYTE_CYCLES * run[3]
    pace = pacing.voiced(kind)
    if pace is not None:
        return pace.header + pace.block * run[3] + pacing.LOOP_CYCLES
    return pacing.CLOSE_CYCLES + pacing.CLOSE_BYTE_CYCLES * stream.close_bytes(kind)


def _rested(rest: bytes) -> list[Sample]:
    pace = pacing.resting(rest[0])
    if pace is None:
        raise ValueError(replay.unknown_kind(rest[0], 0))
    first = _line_of(rest[2]) * console.CYCLES_PER_LINE + weave.REST_WRITE
    values = rest[pacing.REST_HEADER :]
    return [Sample(at=first + i * pace.period, value=value) for i, value in enumerate(values)]


def _line_of(counted: int) -> int:
    if counted < weave.FIRST_LINE:
        return console.NTSC_LINES - weave.FIRST_LINE + counted
    skipped = weave.REPEATED_LINES if counted >= weave.SECOND_PASS else 0
    return counted + skipped - weave.FIRST_LINE


def render(heard: list[Sample]) -> Samples:
    if not heard:
        return np.zeros(0)
    levels = [voices.SILENT] * voices.VOICES
    outputs = np.zeros(len(heard))
    for index, sample in enumerate(heard):
        levels[(sample.value >> voices.VOICE_SHIFT) & 3] = sample.value & voices.SILENT
        outputs[index] = voices.GAINS[levels].sum() / voices.VOICES
    edges = samples.edges_of([sample.at for sample in heard])
    return _coupled(samples.staircase(outputs, edges, int(np.ceil(edges[-1]))))


def _coupled(sound: Samples) -> Samples:
    width = 2 * COUPLING_REACH + 1
    total = np.cumsum(np.pad(sound, (COUPLING_REACH + 1, COUPLING_REACH), mode="edge"))
    return np.asarray(sound - (total[width:] - total[:-width]) / width)


def write_wav(path: Path, sound: Samples) -> None:
    scaled = np.clip(sound * HEADROOM * FULL_SCALE, -FULL_SCALE, FULL_SCALE).astype("<i2")
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(SAMPLE_BYTES)
        out.setframerate(samples.RATE_HZ)
        out.writeframes(scaled.tobytes())
