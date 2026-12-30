from __future__ import annotations

import re
from itertools import pairwise

import pytest
from replayz80 import (
    ASSERT_COLOUR,
    ASSERT_LINE,
    BACKDROP_ENTRY,
    BANK_END,
    FIRST_BANK,
    INSIDE,
    PALETTE,
    PAYLOAD,
    PSG_ATTENUATE_ALL,
    SOUND_FLOOR,
    SOUND_PORT,
    STEADY_TONES,
    palette_writes,
    replay,
    run_until_halted,
    silence,
)
from z80vdp import ROOT, call, load

from smsggmedia import stream


@pytest.fixture(scope="module")
def built():
    return load()


VERSION_HEADER = ROOT / "include" / "fmv" / "version.h"

SDSC_SIGNATURE = 0x7FE0


def bcd(value: int) -> int:
    return (value // 10) * 16 + value % 10


class TestTheClosingRun:
    def test_nothing_follows_the_palette(self, built):
        # Arrange
        lines = [INSIDE]

        # Act
        ports, _, _ = replay(built, lines)

        # Assert
        assert ports.data() == list(PAYLOAD) + list(PALETTE)

    def test_the_frame_completes_after_it(self, built):
        # Arrange
        lines = [INSIDE]

        # Act
        _, memory, names = replay(built, lines)

        # Assert
        assert memory.read8(names["_movie_kind"]) == stream.END_FRAME


class TestTheSoundChipIsSilenced:
    def test_every_channel_is_attenuated_fully_on_the_psg_port(self, built):
        # Arrange
        expected = [(SOUND_PORT, value) for value in PSG_ATTENUATE_ALL]

        # Act
        speaker = silence(built)

        # Assert
        assert speaker.writes[: len(expected)] == expected

    def test_the_three_tones_then_hold_a_steady_level(self, built):
        # Arrange
        expected = [(SOUND_PORT, value) for value in STEADY_TONES]

        # Act
        speaker = silence(built)

        # Assert
        assert speaker.writes[len(PSG_ATTENUATE_ALL) :] == expected

    def test_its_writes_keep_the_sound_floor(self, built):
        # Arrange
        floor = SOUND_FLOOR

        # Act
        speaker = silence(built)

        # Assert
        assert min(later - earlier for earlier, later in pairwise(speaker.stamps)) >= floor


class TestAnAssertionHalt:
    def test_the_halt_colour_lands_on_the_backdrop_entry(self, built):
        # Arrange
        expected = (BACKDROP_ENTRY, ASSERT_COLOUR)

        # Act
        speaker = run_until_halted(built, "_fmv_assert_fail", pokes={}, hl=ASSERT_LINE)

        # Assert
        assert palette_writes(speaker)[0] == expected

    def test_a_cursor_past_the_bank_window_halts_before_the_replay(self, built):
        # Arrange
        pokes = {"_movie_cursor": BANK_END, "_movie_bank": FIRST_BANK}

        # Act
        speaker = run_until_halted(built, "_fmv_movie_chunk", pokes=pokes)

        # Assert
        assert [entry for entry, _ in palette_writes(speaker)][:1] == [BACKDROP_ENTRY]


class TestTheRomHeader:
    def test_the_sdsc_version_is_the_one_the_release_stamps(self, built):
        # Arrange
        rom, _ = built
        declared = re.search(r'#define FMV_VERSION "(\d+)\.(\d+)\.\d+"', VERSION_HEADER.read_text())

        # Act
        stamped = rom[SDSC_SIGNATURE : SDSC_SIGNATURE + 6]

        # Assert
        assert declared is not None
        assert stamped == b"SDSC" + bytes([bcd(int(declared[1])), bcd(int(declared[2]))])


class TestTheMemoryControlMirror:
    def test_silencing_the_psg_never_writes_the_memory_control_mirror(self, built):
        # Arrange
        routine = "_fmv_psg_silence"

        # Act
        vdp, _, _ = call(built, routine)

        # Assert
        assert vdp.pans == []
