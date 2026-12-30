from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

from smsggmedia import console, pattern

PATTERN_BYTES: Final = console.PATTERN_BYTES
OKLAB_AXES: Final = 3
UNPLACED: Final = -1


@dataclass(frozen=True, slots=True)
class Allocation:
    slots: npt.NDArray[np.int32]
    uploads: list[tuple[int, bytes]]


class WorkingSet:
    def __init__(self, *, capacity: int, reserved: int = 0) -> None:
        if capacity < 1:
            msg = "a working set needs a capacity of at least one slot"
            raise ValueError(msg)
        if reserved < 0:
            msg = "a reservation cannot be negative"
            raise ValueError(msg)
        if reserved >= capacity:
            msg = f"reserving {reserved} of {capacity} slots leaves nothing to allocate"
            raise ValueError(msg)
        self.capacity = capacity
        self.reserved = reserved
        self._occupant: list[bytes | None] = [None] * capacity
        self._where: dict[bytes, int] = {}
        self._drawn: list[bytes] = [bytes(PATTERN_BYTES)] * capacity

    def resident(self) -> int:
        return len(self._where)

    def allocate(
        self,
        patterns: npt.NDArray[np.uint8],
        *,
        referenced: set[int],
    ) -> Allocation:
        if patterns.ndim != pattern.BATCH_RANK or patterns.shape[1] != PATTERN_BYTES:
            msg = f"patterns must be rows of {PATTERN_BYTES} bytes, got {patterns.shape}"
            raise ValueError(msg)

        payloads = [patterns[row].tobytes() for row in range(patterns.shape[0])]
        kept = {self._where[payload] for payload in payloads if payload in self._where}
        free = [
            slot
            for slot in range(self.reserved, self.capacity)
            if slot not in referenced and slot not in kept
        ]
        slots = np.full(len(payloads), UNPLACED, dtype=np.int32)
        uploads: list[tuple[int, bytes]] = []
        for row, payload in enumerate(payloads):
            existing = self._where.get(payload)
            if existing is not None:
                slots[row] = existing
            elif len(uploads) < len(free):
                slots[row] = self._claim(free[len(uploads)], payload)
                uploads = [*uploads, (int(slots[row]), payload)]
        return Allocation(slots=slots, uploads=uploads)

    def _claim(self, slot: int, payload: bytes) -> int:
        self._forget(slot)
        self._occupant[slot] = payload
        self._where[payload] = slot
        self._drawn[slot] = payload
        return slot

    def _forget(self, slot: int) -> None:
        previous = self._occupant[slot]
        if previous is not None and self._where.get(previous) == slot:
            del self._where[previous]

    def relabel(self, slots: npt.NDArray[np.integer]) -> None:
        for slot in map(int, slots):
            self._forget(slot)
            self._occupant[slot] = self._drawn[slot]
            self._where.setdefault(self._drawn[slot], slot)

    def slots_of(self, patterns: npt.NDArray[np.uint8]) -> npt.NDArray[np.int32]:
        held = [self._where.get(row.tobytes(), UNPLACED) for row in patterns]
        return np.array(held, dtype=np.int32)

    def redraw(self, slot: int, payload: bytes) -> None:
        if self._occupant[slot] is None or len(payload) != PATTERN_BYTES:
            msg = f"slot {slot} cannot be redrawn with {len(payload)} bytes"
            raise ValueError(msg)
        self._drawn[slot] = payload

    def drawn(self, slots: npt.NDArray[np.integer]) -> npt.NDArray[np.uint8]:
        return _unpacked([self._drawn[int(slot)] for slot in slots])

    def plain(self, slots: npt.NDArray[np.integer]) -> npt.NDArray[np.uint8]:
        return _unpacked([self._occupant[int(slot)] or bytes(PATTERN_BYTES) for slot in slots])

    def holds(self, slot: int) -> bool:
        return slot < self.capacity and self._occupant[slot] is not None

    def payload_of(self, slot: int) -> bytes:
        return self._drawn[slot]

    def keep_only(self, slots: set[int]) -> None:
        self._occupant = [
            payload if slot in slots else None for slot, payload in enumerate(self._occupant)
        ]
        self._where = {
            payload: slot for slot, payload in enumerate(self._occupant) if payload is not None
        }

    def residents(self) -> tuple[npt.NDArray[np.int32], npt.NDArray[np.uint8]]:
        placed = sorted(self._where.items(), key=lambda item: item[1])
        data = np.zeros((len(placed), PATTERN_BYTES), dtype=np.uint8)
        for row, (payload, _) in enumerate(placed):
            data[row] = np.frombuffer(payload, dtype=np.uint8)
        return np.array([slot for _, slot in placed], dtype=np.int32), data


def _unpacked(payloads: list[bytes]) -> npt.NDArray[np.uint8]:
    rows = np.frombuffer(b"".join(payloads), dtype=np.uint8).reshape(-1, PATTERN_BYTES)
    return pattern.unpack_patterns(rows)


def match_residents(
    cells: npt.NDArray[np.floating],
    residents: npt.NDArray[np.floating],
    *,
    threshold: float,
    contrast: float = 0.0,
) -> npt.NDArray[np.intp]:
    if threshold < 0.0:
        msg = "a reuse threshold must not be negative"
        raise ValueError(msg)
    if residents.shape[0] == 0:
        return np.full(cells.shape[0], UNPLACED, dtype=np.intp)

    best = np.full(cells.shape[0], UNPLACED, dtype=np.intp)
    error = np.full(cells.shape[0], np.inf, dtype=np.float64)
    width = cells.shape[1]

    for row in range(residents.shape[0]):
        difference = cells - residents[row]
        cost = (difference * difference).sum(axis=1) / width
        closer = cost < error
        error[closer] = cost[closer]
        best[closer] = row

    best[error > threshold] = UNPLACED
    best[_flatter(cells, residents, best, contrast)] = UNPLACED
    return best


def _flatter(
    cells: npt.NDArray[np.floating],
    residents: npt.NDArray[np.floating],
    best: npt.NDArray[np.intp],
    contrast: float,
) -> npt.NDArray[np.bool_]:
    found = best != UNPLACED
    own = cells[:, ::OKLAB_AXES].std(axis=1)
    standing = residents[:, ::OKLAB_AXES].std(axis=1)[np.where(found, best, 0)]
    flatter: npt.NDArray[np.bool_] = found & (standing < contrast * own)
    return flatter
