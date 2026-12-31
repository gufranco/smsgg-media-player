from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from smsggmedia import console, pattern, stream

NAME_GAP_FILL: Final = 1
MENU_GAP_FILL: Final = 3
ENTRY_BYTES: Final = 2
TABLE_ROWS: Final = (console.NAME_TABLE_BASE - console.BACK_TABLE_BASE) // console.ROW_BYTES


def merge_uploads(uploads: list[tuple[int, bytes]]) -> list[stream.Write]:
    if not uploads:
        return []
    slots = [slot for slot, _ in uploads]
    if len(set(slots)) != len(slots):
        msg = f"two uploads target the same slot among {sorted(slots)}"
        raise ValueError(msg)
    ordered = sorted(uploads)
    runs: list[stream.Write] = []
    start = ordered[0][0]
    payload = bytearray(ordered[0][1])
    previous = start
    for slot, data in ordered[1:]:
        if slot == previous + 1:
            payload += data
            previous = slot
            continue
        runs.append(_pattern_run(start, payload))
        start = slot
        previous = slot
        payload = bytearray(data)
    runs.append(_pattern_run(start, payload))
    return runs


def _pattern_run(slot: int, payload: bytearray) -> stream.Write:
    return stream.Write(
        target=stream.VRAM, address=slot * pattern.PATTERN_BYTES, data=bytes(payload)
    )


@dataclass(frozen=True, slots=True)
class Covered:
    rows: frozenset[int]
    longest: int

    def split(self, runs: list[stream.Write]) -> list[stream.Write]:
        return [piece for run in runs for piece in self._pieces(run)]

    def _pieces(self, run: stream.Write) -> list[stream.Write]:
        pieces: list[stream.Write] = []
        at = 0
        while at < len(run.data):
            address = run.address + at
            hidden = stream.table_row(address) % TABLE_ROWS in self.rows
            left = console.ROW_BYTES - address % console.ROW_BYTES
            size = min(left, self.longest) if hidden else left
            kind = stream.NAMES if hidden else stream.VRAM
            pieces.append(stream.Write(kind, address, run.data[at : at + size]))
            at += len(pieces[-1].data)
        return pieces


def merge_entries(entries: list[tuple[int, int]]) -> list[stream.Write]:
    if not entries:
        return []
    ordered = sorted(entries)
    runs: list[stream.Write] = []
    start = ordered[0][0]
    payload = bytearray(ordered[0][1].to_bytes(ENTRY_BYTES, "little"))
    previous = start
    for address, entry in ordered[1:]:
        if address == previous + ENTRY_BYTES:
            payload += entry.to_bytes(ENTRY_BYTES, "little")
            previous = address
            continue
        runs.append(stream.Write(target=stream.VRAM, address=start, data=bytes(payload)))
        start = address
        previous = address
        payload = bytearray(entry.to_bytes(ENTRY_BYTES, "little"))
    runs.append(stream.Write(target=stream.VRAM, address=start, data=bytes(payload)))
    return runs


def fill_gaps(
    changed: list[int], address_of: Callable[[int], int], *, widest: int = NAME_GAP_FILL
) -> list[int]:
    filled: list[int] = []
    for cell in changed:
        if filled:
            previous = filled[-1]
            gap = cell - previous - 1
            span = address_of(cell) - address_of(previous)
            if 0 < gap <= widest and span == ENTRY_BYTES * (cell - previous):
                filled += list(range(previous + 1, cell))
        filled.append(cell)
    return filled
