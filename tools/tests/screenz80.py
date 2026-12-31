from __future__ import annotations

import numpy as np
import numpy.typing as npt
from consolez80 import Console
from z80vdp import CONTROL_PORT, CRAM_WRITE, CYCLES_PER_LINE, DATA_PORT, Vdp

from smsggmedia import console, menu, region, replay

BASES = {value: base for base, value in console.TABLE_REGISTER.items()}
TABLE_SELECT = 2
UNKNOWN = "?"
MENU_ROWS = 5
GG_TOP, GG_LEFT, GG_ROWS, GG_COLUMNS = 3, 6, 18, 20
MARKS = {
    "colon": ":",
    "slash": "/",
    "panel": " ",
    "play": ">",
    "pause": "=",
    "panel_top": "_",
    "bar_cap_left": "(",
    "bar_cap_right": ")",
    "bar_filled": "#",
    "bar_empty": "-",
    "bar_knob": "O",
}
READS = {
    tile | console.PALETTE_BIT: MARKS.get(name, name)
    for tile, name in zip(menu.TILES, menu.GLYPHS, strict=True)
}


class Television(Console):
    def __init__(
        self, rom: bytes, *, gg: bool = False, timing: region.Timing = region.NTSC
    ) -> None:
        super().__init__(rom, timing=timing)
        self.vdp = Vdp(gg=gg)
        self.touched: list[int] = []
        self.painted: list[int] = []

    def read(self, address: int) -> int:
        if address & 0xFF != DATA_PORT:
            return super().read(address)
        self.touched.append(self.cpu.cycles)
        value = self.vdp.vram[self.vdp.address & 0x3FFF]
        self.vdp.address += 1
        return value

    def write(self, address: int, value: int) -> None:
        super().write(address, value)
        port = address & 0xFF
        if port in (CONTROL_PORT, DATA_PORT):
            self.touched.append(self.cpu.cycles)
            if port == DATA_PORT and self.vdp.code == CRAM_WRITE:
                self.painted.append(self.cpu.cycles // CYCLES_PER_LINE % self.timing.lines)
            self.vdp.write(port, value)

    def _status(self) -> int:
        self.vdp.latch = None
        return super()._status()

    def base(self) -> int:
        shown = [value for register, value in self.vdp.registers if register == TABLE_SELECT]
        return BASES[shown[-1]]

    def text(self) -> list[str]:
        base = self.base()
        raw = bytes(self.vdp.vram[base : base + console.VISIBLE_ROWS * console.ROW_BYTES])
        table = np.frombuffer(raw, dtype="<u2").reshape(console.VISIBLE_ROWS, -1)
        return ["".join(READS.get(int(cell), UNKNOWN) for cell in row) for row in table]

    def panel(self, *, top: int, rows: int) -> list[str]:
        if not self.vdp.gg:
            return self.text()[top : top + rows]
        lines = self.text()[GG_TOP + top : GG_TOP + top + rows]
        return [line[GG_LEFT : GG_LEFT + GG_COLUMNS] for line in lines]

    def menu(self) -> list[str]:
        rows = GG_ROWS if self.vdp.gg else console.VISIBLE_ROWS
        return self.panel(top=rows - MENU_ROWS, rows=MENU_ROWS)

    def picture(self) -> npt.NDArray[np.uint8]:
        machine = replay.Machine()
        machine.vram[:] = np.frombuffer(bytes(self.vdp.vram), dtype=np.uint8)
        machine.cram[: len(self.vdp.cram)] = np.frombuffer(bytes(self.vdp.cram), dtype=np.uint8)
        machine.table = self.base()
        machine.wide = self.vdp.gg
        return machine.display()
