from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
from fmvcore import font, lettering, subtitles

from smsggmedia import bake, console, menu, target

MAX_LINES: Final = 2
BOTTOM_MARGIN: Final = 8
INK_LEVEL: Final = 255
EDGE_LEVEL: Final = 0

Frame = npt.NDArray[np.uint8]


@dataclass(frozen=True, slots=True)
class Captions:
    cues: tuple[subtitles.Cue, ...] = ()
    sidecar: Path | None = None
    split: int = 0
    margin: int = BOTTOM_MARGIN


NONE: Final = Captions()


def load(chosen: Path | None, source: Path, *, width: int, margin: int = BOTTOM_MARGIN) -> Captions:
    sidecar = None if chosen is not None else subtitles.sidecar_for(source)
    path = chosen if chosen is not None else sidecar
    if path is None:
        return NONE
    cues = subtitles.trimmed(subtitles.parse(path.read_text(encoding="utf-8-sig")))
    paged = subtitles.paged(cues, columns=width // font.SIZE, max_lines=MAX_LINES)
    return Captions(tuple(paged.cues), sidecar, paged.split, margin)


def margin_for(geometry: bake.Geometry, system: target.Target, *, has_menu: bool) -> int:
    if not has_menu:
        return BOTTOM_MARGIN
    panel = (console.VISIBLE_ROWS + system.rows) // 2 - menu.ROWS
    under = geometry.top_row + geometry.rows - panel
    return max(0, under) * font.SIZE + BOTTOM_MARGIN


def captioned(frame: Frame, captions: Captions, seconds: float) -> Frame:
    cue = subtitles.active(list(captions.cues), seconds)
    return frame if cue is None else burn(frame, cue.lines, margin=captions.margin)


def burn(frame: Frame, lines: tuple[str, ...], *, margin: int = BOTTOM_MARGIN) -> Frame:
    height, width = frame.shape[:2]
    ink = _canvas(lines, height=height, width=width, margin=margin)
    level = np.where(ink, INK_LEVEL, np.where(lettering.edge(ink), EDGE_LEVEL, -1))
    lettered = level[..., np.newaxis]
    return np.where(lettered >= 0, lettered, frame).astype(np.uint8)


def _canvas(lines: tuple[str, ...], *, height: int, width: int, margin: int) -> lettering.Mask:
    block = np.vstack([_centred(lettering.line(line), width) for line in lines])
    top = max(0, height - margin - block.shape[0])
    below = max(0, height - top - block.shape[0])
    return np.pad(block, ((top, below), (0, 0)))[:height]


def _centred(line: lettering.Mask, width: int) -> lettering.Mask:
    left = max(0, (width - line.shape[1]) // 2)
    right = max(0, width - left - line.shape[1])
    return np.pad(line, ((0, 0), (left, right)))[:, :width]
