from __future__ import annotations

import math
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
from fmvcore import ffmpeg, stages
from fmvcore.traits import PLAIN, Traits

from smsggmedia import limits, pattern, smscolor

CHANNELS: Final = smscolor.RGB_CHANNELS
MAX_FRAMES: Final = math.ceil(limits.MAX_SOURCE_SECONDS * limits.NTSC_FIELD_HZ)


def decode(
    source: Path,
    *,
    width: int,
    height: int,
    fps: float,
    start: float = 0.0,
    duration: float | None = None,
    scaler: str = limits.DEFAULT_SCALER,
    denoise: float = 0.0,
    traits: Traits = PLAIN,
    pixel_aspect: float = ffmpeg.SQUARE,
) -> Iterator[npt.NDArray[np.uint8]]:
    _check_request(width=width, height=height, fps=fps, scaler=scaler)
    path = Path(source)
    if not path.is_file():
        msg = f"no such source file: {path}"
        raise FileNotFoundError(msg)

    chain = _stages(
        width=width,
        height=height,
        fps=fps,
        scaler=scaler,
        denoise=denoise,
        traits=traits,
        pixel_aspect=pixel_aspect,
    )
    command = ffmpeg.frame_command(path, start=start, duration=duration, stages=chain)
    yield from ffmpeg.stream_frames(
        command, path=path, shape=(height, width, CHANNELS), max_frames=MAX_FRAMES
    )


def _stages(
    *,
    width: int,
    height: int,
    fps: float,
    scaler: str,
    denoise: float,
    traits: Traits,
    pixel_aspect: float,
) -> list[str]:
    denoising = [f"hqdn3d={denoise}:{denoise}:{denoise * 2}:{denoise * 2}"] if denoise > 0.0 else []
    return [
        *traits.opening(),
        f"fps={fps}",
        *denoising,
        *stages.filled(width, height, scaler=scaler, shape=pixel_aspect / traits.pixel_aspect),
        "format=gbrp",
        *([stages.settled_black()] if denoise > 0.0 else []),
    ]


def _check_request(*, width: int, height: int, fps: float, scaler: str) -> None:
    if width % pattern.TILE_PX or height % pattern.TILE_PX:
        msg = f"the raster must be a multiple of {pattern.TILE_PX} pixels"
        raise ValueError(msg)
    if fps <= 0.0:
        msg = "a frame rate must be positive"
        raise ValueError(msg)
    ffmpeg.check_scaler(scaler)
