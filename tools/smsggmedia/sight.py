from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt
from fmvcore import colour

from smsggmedia import lattice, pattern, smscolor

SIDE: Final = pattern.TILE_PX


@dataclass(frozen=True, slots=True)
class Sight:
    picture: npt.NDArray[np.float64]
    light: npt.NDArray[np.float64]
    seen: npt.NDArray[np.float64]

    def at(self, cells: npt.NDArray[np.intp]) -> Sight:
        return Sight(self.picture, self.light[cells], self.seen[cells])

    def near(self) -> npt.NDArray[np.float64]:
        flat = colour.linear_to_oklab(self.light).reshape(self.light.shape[0], -1)
        return flat.astype(np.float64)


def frame_light(frame: npt.NDArray[np.uint8]) -> npt.NDArray[np.float64]:
    return colour.srgb_to_linear(frame.astype(np.float64) / lattice.BYTE_MAX)


def of_frame(frame: npt.NDArray[np.uint8]) -> Sight:
    rows, columns = frame.shape[0] // SIDE, frame.shape[1] // SIDE
    picture = frame_light(frame)
    grid = picture.reshape(rows, SIDE, columns, SIDE, smscolor.RGB_CHANNELS)
    cells = grid.transpose(0, 2, 1, 3, 4).reshape(-1, SIDE, SIDE, smscolor.RGB_CHANNELS)
    return Sight(picture=picture, light=cells, seen=seen(cells))


def seen(light: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    return colour.blurred_oklab(light).reshape(light.shape[0], -1).astype(np.float64)


def seen_tiles(
    tiles: npt.NDArray[np.uint8], entries: npt.NDArray[np.uint16], space: lattice.Lattice
) -> npt.NDArray[np.float64]:
    return seen(space.light()[entries[tiles]])


def distance(a: npt.NDArray[np.float64], b: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    per_pixel = a.shape[1] // smscolor.RGB_CHANNELS
    gap: npt.NDArray[np.float64] = np.sqrt(((a - b) ** 2).sum(axis=1) / per_pixel)
    return gap
