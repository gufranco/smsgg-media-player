from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from smsggmedia import psgplay


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Play a baked film's sound samples through a model of the PSG into a WAV."
    )
    parser.add_argument(
        "movie", type=Path, help="the baked stream, such as build/film/sms/assets/movie.bin"
    )
    parser.add_argument("--out", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not args.movie.is_file():
        msg = f"no baked film at {args.movie}"
        raise SystemExit(msg)
    heard = psgplay.samples_of(args.movie.read_bytes())
    psgplay.write_wav(args.out, psgplay.render(heard))
    print(f"{args.out}: {len(heard)} samples")
    return 0


if __name__ == "__main__":
    sys.exit(main())
