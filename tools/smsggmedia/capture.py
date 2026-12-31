from __future__ import annotations

from collections.abc import Collection, Iterator

import numpy as np
import numpy.typing as npt
from fmvcore.capture import Frames, Played

from smsggmedia import bake, lattice, replay

Frame = npt.NDArray[np.uint8]


def replay_fields(blob: bytes) -> Played:
    machine = replay.Machine()
    shown: list[Frames] = []
    completes: list[int] = []
    picture = machine.display()
    flipped: list[int] = []
    for index, chunk in enumerate(replay.frames_of(blob)):
        flips = machine.flips
        done = machine.apply(chunk)
        if len(chunk) > 1:
            picture = machine.display()
        shown.append(picture)
        if done:
            completes.append(index)
        if machine.flips > flips:
            flipped.append(index)
    if flipped:
        completes = flipped
    if not completes:
        msg = "the stream completes no frame"
        raise ValueError(msg)
    return Played(fields=np.stack(shown[: completes[-1] + 1]), completes=completes)


def picture_frames(played: Played, *, top: int, height: int, width: int, left: int = 0) -> Frames:
    return played.fields[played.completes, top : top + height, left : left + width]


def frames_shown(
    blob: bytes, wanted: Collection[int], *, geometry: bake.Geometry
) -> Iterator[Frame]:
    machine = replay.Machine()
    for chunk in replay.frames_of(blob):
        flips = machine.flips
        machine.apply(chunk)
        if machine.flips > flips and flips in wanted:
            yield machine.render(
                columns=geometry.columns,
                rows=geometry.rows,
                top_row=geometry.top_row,
                left_column=geometry.left_column,
            )


def lattice_floor(wanted: Frames, space: lattice.Lattice = lattice.MASTER_SYSTEM) -> float:
    return space.floor(wanted)
