from __future__ import annotations

import copy
from dataclasses import dataclass

import pytest
from z80 import Cpu
from z80vdp import CONTROL_PORT, CYCLES_PER_LINE, REGISTER_WRITE, SOUND_PORT, V_COUNTER

from smsggmedia import limits, pacing, region, stream, weave

FIELD = region.NTSC.field_cycles
FIRST_BLANK_LINE = 193
BANK = limits.BANK_BYTES
FIRST_FILM_BYTE = 2 * BANK
FIXED_WINDOW = 0x400
RAM_WINDOW = 0xC000
RAM_MASK = 0x1FFF
MAPPER = 0xFFFD
IRQ_ENABLE = 0x20
BLANK_FLAG = 0x80
STATUS_REST = 0x1F
PADS = (0xDC, 0xC0)
START_PORT = 0x00
UP, DOWN, LEFT, RIGHT = 0x01, 0x02, 0x04, 0x08
BUTTON_1, BUTTON_2 = 0x10, 0x20
START = 0x80
RELEASED = 0xFF
SILENT = 0x0F
BOOT_FIELDS = 40
FILM_BANKS = 3


class CartridgeMemory:
    def __init__(self, rom: bytes) -> None:
        self.rom = rom
        self.ram = bytearray(RAM_MASK + 1)
        self.pages = [0, 1, 2]

    def read8(self, address: int) -> int:
        if address < FIXED_WINDOW:
            return self.rom[address]
        if address < RAM_WINDOW:
            return self.rom[(self.pages[address // BANK] * BANK + address % BANK) % len(self.rom)]
        return self.ram[address & RAM_MASK]

    def write8(self, address: int, value: int) -> None:
        if address >= RAM_WINDOW:
            self.ram[address & RAM_MASK] = value
        if address >= MAPPER:
            self.pages[address - MAPPER] = value


@dataclass(frozen=True, slots=True)
class Heard:
    at: int
    value: int

    @property
    def is_sample(self) -> bool:
        return self.value & 0x90 == 0x90 and self.value & SILENT != SILENT


class Console:
    def __init__(self, rom: bytes, *, timing: region.Timing = region.NTSC) -> None:
        self.timing = timing
        self.memory = CartridgeMemory(rom)
        self.cpu = Cpu("z80", self.memory, ports=self)
        self.cpu.reset()
        self.sounds: list[Heard] = []
        self.pad = RELEASED
        self.start = RELEASED
        self.status = 0
        self.irq_enabled = False
        self.latch: int | None = None
        self.next_blank = FIRST_BLANK_LINE * CYCLES_PER_LINE

    def read(self, address: int) -> int:
        port = address & 0xFF
        if port == V_COUNTER:
            return self.timing.counter(self.cpu.cycles // CYCLES_PER_LINE)
        if port == CONTROL_PORT:
            return self._status()
        if port in PADS:
            return self.pad
        return self.start if port == START_PORT else 0xFF

    def _status(self) -> int:
        seen, self.status, self.latch = self.status, 0, None
        self.cpu.irq_line = False
        return seen | STATUS_REST

    def write(self, address: int, value: int) -> None:
        port = address & 0xFF
        if port == SOUND_PORT:
            self.sounds.append(Heard(self.cpu.cycles, value))
        if port != CONTROL_PORT:
            return
        if self.latch is None:
            self.latch = value
            return
        if value == REGISTER_WRITE << 6 | 1:
            self.irq_enabled = self.latch & IRQ_ENABLE != 0
        self.latch = None

    def play(self, fields: int) -> list[Heard]:
        before = len(self.sounds)
        end = self.cpu.cycles + fields * self.timing.field_cycles
        while self.cpu.cycles < end:
            self.step()
        return self.sounds[before:]

    def step(self) -> None:
        if self.cpu.cycles >= self.next_blank:
            self._blank()
        self.cpu.step()

    def _blank(self) -> None:
        self.status |= BLANK_FLAG
        self.next_blank += self.timing.field_cycles
        self.cpu.irq_line = self.irq_enabled

    def tap(self, key: int) -> None:
        self.pad = RELEASED & ~key
        self.play(2)
        self.pad = RELEASED
        self.play(2)

    def tap_pause(self, *, gg: bool) -> None:
        self.start = RELEASED & ~START if gg else RELEASED
        self.cpu.nmi_line = not gg
        self.play(2)
        self.start = RELEASED
        self.cpu.nmi_line = False
        self.play(2)

    def levels(self) -> list[int]:
        held = {each.value >> 5 & 3: each.value & SILENT for each in self.sounds if _latches(each)}
        return [held[channel] for channel in range(4)]


def _latches(heard: Heard) -> bool:
    return heard.value & 0x90 == 0x90


def sounded_film(*, spoiled_at: int | None = None, menu: bool = False) -> bytes:
    pace = pacing.FULL.with_menu() if menu else pacing.FULL
    field = weave.weave(bytes([stream.END_CHUNK]), pace=pace)
    data = bytearray(field.data)
    for index, slot in enumerate(field.slots):
        data[slot.offset] = 0x90 | index % 3 << 5 | index % SILENT
    whole = (BANK - stream.TERMINATOR) // len(data)
    bank = bytes(data) * whole + bytes([stream.NEXT_BANK])
    film = bytearray(bank.ljust(BANK, bytes([stream.END_CHUNK])) * FILM_BANKS)
    if spoiled_at is not None:
        film[spoiled_at * len(data)] = 0x06
    return bytes(film)


def cartridge_with(rom: bytes, film: bytes) -> bytes:
    return rom[:FIRST_FILM_BYTE] + film + rom[FIRST_FILM_BYTE + len(film) :]


def playing(rom: bytes, film: bytes) -> Console:
    console = Console(cartridge_with(rom, film))
    for _ in range(BOOT_FIELDS):
        if any(heard.is_sample for heard in console.play(1)):
            return console
    pytest.fail(f"no sample played in {BOOT_FIELDS} fields")
    return console


def forked(console: Console) -> Console:
    return copy.deepcopy(console)
