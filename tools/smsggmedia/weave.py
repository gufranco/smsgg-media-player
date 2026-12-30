from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

from smsggmedia import console, limits, pacing, stream
from smsggmedia.pacing import Pace

HOLE: Final = 0x9F
FIRST_LINE: Final = 193
START_CYCLES: Final = 490
AFTER_CYCLES: Final = 850
REST_WRITE: Final = 190
FIELD_TAIL: Final = 330
SLACK: Final = 60
LATEST_GAP: Final = 1.15
LAST_SAMPLE_REACH: Final = 120
MAX_SEGMENTS: Final = 255
FIRST_REPEATED: Final = 0xD5
REPEATED_LINES: Final = 6
SECOND_PASS: Final = FIRST_REPEATED + REPEATED_LINES
UNREADABLE_LINES: Final = range(
    SECOND_PASS - 2 - FIRST_LINE, SECOND_PASS + REPEATED_LINES - FIRST_LINE
)


@dataclass(frozen=True, slots=True)
class Slot:
    offset: int
    at: int


@dataclass(frozen=True, slots=True)
class Woven:
    data: bytes
    slots: tuple[Slot, ...]
    end: int


@dataclass(frozen=True, slots=True)
class Parts:
    close: bytes
    runs: tuple[stream.Write, ...]
    end: int


def parts_of(chunk: bytes) -> Parts:
    close = b""
    runs: list[stream.Write] = []
    pos = 0
    while chunk[pos] not in stream.ENDS:
        kind = chunk[pos]
        if kind in stream.CLOSE_KINDS:
            size = stream.CLOSE_HEADER + stream.close_bytes(kind)
            close = chunk[pos : pos + size]
        else:
            size = stream.VRAM_HEADER + chunk[pos + 3]
            address = chunk[pos + 1] | chunk[pos + 2] << 8
            runs = _joined(runs, address, chunk[pos + stream.VRAM_HEADER : pos + size])
        pos += size
    return Parts(close=close, runs=tuple(runs), end=chunk[pos])


def _joined(runs: list[stream.Write], address: int, data: bytes) -> list[stream.Write]:
    last = runs[-1] if runs else None
    if last is not None and last.address + len(last.data) == address:
        return [*runs[:-1], stream.Write(stream.VRAM, last.address, last.data + data)]
    return [*runs, stream.Write(stream.VRAM, address, data)]


class Loom:
    def __init__(self, pace: Pace, start: int) -> None:
        self.pace = pace
        self.out = bytearray()
        self.slots: list[Slot] = []
        self.clock = start + pacing.ENTRY_CYCLES

    def _slot(self, at: int) -> None:
        self.slots.append(Slot(offset=len(self.out), at=at))
        self.out.append(HOLE)

    def sample(self) -> None:
        self.out.append(pacing.SAMPLE)
        self._slot(self.clock + pacing.SAMPLE_WRITE)
        self.clock += pacing.SAMPLE_CYCLES

    def since_last(self) -> int:
        return self.clock - self.slots[-1].at

    def _sample_before(self, cost: int) -> None:
        if self.since_last() + cost + SLACK > self.pace.period * LATEST_GAP:
            self.sample()

    def close(self, run: bytes) -> None:
        if run:
            self.out += run
            colours = len(run) - stream.CLOSE_HEADER
            self.clock += pacing.CLOSE_CYCLES + pacing.CLOSE_BYTE_CYCLES * colours

    def run(self, run: stream.Write) -> None:
        whole = len(run.data) // self.pace.segment * self.pace.segment
        step = self.pace.segment * MAX_SEGMENTS
        for at in range(0, whole, step):
            self._voiced(run.address + at, run.data[at : min(whole, at + step)])
        if whole < len(run.data):
            self._plain(run.address + whole, run.data[whole:])

    def _plain(self, address: int, data: bytes) -> None:
        self._sample_before(pacing.PLAIN_CYCLES + pacing.BYTE_CYCLES * len(data))
        self.out += bytes([stream.VRAM, address & 0xFF, address >> 8, len(data)]) + data
        self.clock += pacing.PLAIN_CYCLES + pacing.BYTE_CYCLES * len(data)

    def _voiced(self, address: int, data: bytes) -> None:
        self._sample_before(self.pace.header)
        count = len(data) // self.pace.segment
        self.out += bytes([self.pace.voiced, address & 0xFF, address >> 8, count])
        self.clock += self.pace.header
        for at in range(0, len(data), self.pace.segment):
            self._slot(self.clock + pacing.BLOCK_WRITE)
            self.out += data[at : at + self.pace.segment]
            self.clock += self.pace.block
        self.clock += pacing.LOOP_CYCLES

    def _line_after(self) -> int:
        return -(-(self.clock + AFTER_CYCLES) // console.CYCLES_PER_LINE)

    def past_repeats(self) -> None:
        if self._line_after() not in UNREADABLE_LINES:
            return
        last_unreadable = (UNREADABLE_LINES.stop - 1) * console.CYCLES_PER_LINE - AFTER_CYCLES
        for _ in range((last_unreadable - self.clock) // pacing.SAMPLE_CYCLES + 1):
            self.sample()

    def rest(self) -> None:
        line = self._line_after()
        first = line * console.CYCLES_PER_LINE + REST_WRITE
        count = (pacing.FIELD_CYCLES - FIELD_TAIL - first) // self.pace.period + 1
        if count > 0:
            self.out += bytes([self.pace.rest, count, counter(FIRST_LINE + line)])
            for index in range(count):
                self._slot(first + index * self.pace.period)


def counter(line: int) -> int:
    within = line % console.NTSC_LINES
    return within if within < SECOND_PASS else within - REPEATED_LINES


def weave(chunk: bytes, *, pace: Pace, start: int = START_CYCLES) -> Woven:
    parts = parts_of(chunk)
    loom = Loom(pace, start)
    loom.sample()
    loom.close(parts.close)
    for run in parts.runs:
        loom.run(run)
    if loom.since_last() > LAST_SAMPLE_REACH:
        loom.sample()
    loom.past_repeats()
    loom.out.append(parts.end)
    end = loom.clock
    loom.rest()
    return Woven(data=bytes(loom.out), slots=tuple(loom.slots), end=end)


def weave_film(frames: list[list[bytes]], *, pace: Pace) -> list[list[Woven]]:
    chunks = (chunk for frame in frames for chunk in frame)
    woven = iter(_across_banks(chunks, pace))
    return [[next(woven) for _ in frame] for frame in frames]


def _across_banks(chunks: Iterable[bytes], pace: Pace) -> list[Woven]:
    out: list[Woven] = []
    room = limits.BANK_BYTES
    for chunk in chunks:
        woven = weave(chunk, pace=pace)
        if len(woven.data) + stream.TERMINATOR > room:
            woven = weave(chunk, pace=pace, start=START_CYCLES + pacing.BANK_CYCLES)
        if len(woven.data) + stream.TERMINATOR > room:
            room = limits.BANK_BYTES
        room -= len(woven.data)
        out.append(woven)
    return out


def film_times(frames: list[list[Woven]]) -> list[int]:
    chunks = [woven for frame in frames for woven in frame]
    return [
        slot.at + field * pacing.FIELD_CYCLES
        for field, woven in enumerate(chunks)
        for slot in woven.slots
    ]


def filled(frames: list[list[Woven]], voices: bytes) -> list[list[bytes]]:
    wanted = sum(len(woven.slots) for frame in frames for woven in frame)
    if len(voices) != wanted:
        msg = f"{len(voices)} samples for a film with {wanted} places to play one"
        raise ValueError(msg)
    values = iter(voices)
    return [[_filled(woven, values) for woven in frame] for frame in frames]


def _filled(woven: Woven, values: Iterable[int]) -> bytes:
    data = bytearray(woven.data)
    source = iter(values)
    for slot in woven.slots:
        data[slot.offset] = next(source)
    return bytes(data)
