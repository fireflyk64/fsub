#!/usr/bin/env python3
"""Count the cycles of the main program's routines: the ROM's code run in a plain 6502
simulator (py65) with the MMC5's banks and multiplier, from the RAM of a race Mesen has
started.  No interrupts, no screen: what a routine costs by itself, and where in it.

    from sim import Sim
    sim = Sim("build/fsub.nes"); sim.poke("wS", ...); cycles, prof = sim.call("DrawPicture")
usage: sim.py [ROM] [ROUTINE] [N]     N random car states on the first track; prints the
                                      average and the heaviest call, and the labels the time went to
"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from py65.devices.mpu6502 import MPU  # noqa: E402


class Mem:
    def __init__(self, prg):
        self.prg = prg
        self.banks = [0, 0, 0, len(prg) // 8192 - 1]
        self.ram = bytearray(0x800)
        self.wram = bytearray(0x2000)
        self.exram = bytearray(0x400)
        self.mul = [0, 0]
        self.io = {}

    def __getitem__(self, a):
        if a < 0x2000:
            return self.ram[a & 0x7FF]
        if a >= 0x8000:
            return self.prg[self.banks[(a - 0x8000) >> 13] * 8192 + (a & 0x1FFF)]
        if a >= 0x6000:
            return self.wram[a - 0x6000]
        if a == 0x5205:
            return (self.mul[0] * self.mul[1]) & 255
        if a == 0x5206:
            return (self.mul[0] * self.mul[1]) >> 8
        if 0x5C00 <= a < 0x6000:
            return self.exram[a - 0x5C00]
        if a == 0x2002:
            return 0x80
        return 0

    def __setitem__(self, a, v):
        if a < 0x2000:
            self.ram[a & 0x7FF] = v
        elif 0x6000 <= a < 0x8000:
            self.wram[a - 0x6000] = v
        elif 0x5114 <= a <= 0x5117:
            self.banks[a - 0x5114] = v & 0x7F
        elif a in (0x5205, 0x5206):
            self.mul[a - 0x5205] = v
        elif 0x5C00 <= a < 0x6000:
            self.exram[a - 0x5C00] = v
        else:
            self.io[a] = v


class Sim:
    def __init__(self, rom, **menu):
        from nesrun import Nes
        data = open(rom, "rb").read()
        prg = data[16:16 + data[4] * 16384]
        self.mem = Mem(prg)
        nes = Nes(rom)
        self.sym = nes.labels(os.path.join(os.path.dirname(os.path.abspath(rom)), "fsub.lbl"))
        nes.start(**menu)
        nes.poke("tMode", 1)                            # (it stands still, between pictures)
        nes.run(6)
        self.mem.ram[:] = bytes(nes.ram)
        self.mem.wram[:] = bytes(nes.wram[:0x2000])
        self.mem.ram[self.sym["tMode"]] = 0
        self.code = sorted((a, n) for n, a in self.sym.items() if a >= 0x8000 and not n.startswith("@") and not n.startswith("LOCAL_MACRO_SYMBOL"))
        self.game = self.sym_const("BANK_GAME", rom)
        self.mpu = MPU(memory=self.mem)

    def sym_const(self, name, rom):
        import json
        return json.load(open(os.path.join(os.path.dirname(os.path.abspath(rom)), "..", "build", "layout.json"))).get(name) \
            if False else json.load(open(os.path.join(HERE, "..", "build", "layout.json")))["DATA_BANKS"]

    def poke(self, name, *values, off=0):
        a = self.sym[name] + off
        for i, v in enumerate(values):
            self.mem[a + i] = v & 255

    def peek(self, name, n=1, off=0):
        a = self.sym[name] + off
        return self.mem[a] if n == 1 else bytes(self.mem[a + i] for i in range(n))

    def label(self, pc):
        import bisect
        i = bisect.bisect_right(self.code, (pc, "~")) - 1
        return self.code[i][1] if i >= 0 else "?"

    def call(self, name, profile=True, limit=2_000_000):
        """Run the routine to its rts.  -> (cycles, {label: cycles spent under it})."""
        m = self.mpu
        self.mem.banks[0:3] = [self.game, self.game + 1, self.game + 2]
        m.sp = 0xFD
        self.mem.ram[0x1FE], self.mem.ram[0x1FF] = 0xFE, 0xFF        # returns to $FFFF
        m.pc = self.sym[name]
        m.processorCycles = 0
        prof = {}
        if not hasattr(self, "entries"):
            self.entries = {a: n for n, a in self.sym.items() if a >= 0x8000}
            self.counts = {}
        while m.pc != 0xFFFF and m.processorCycles < limit:
            pc, before = m.pc, m.processorCycles
            if pc in self.entries:
                self.counts[pc] = self.counts.get(pc, 0) + 1
            m.step()
            if profile:
                k = self.label(pc)
                prof[k] = prof.get(k, 0) + m.processorCycles - before
        assert m.pc == 0xFFFF, f"{name} did not return (at ${m.pc:04X} {self.label(m.pc)})"
        return m.processorCycles, prof


if __name__ == "__main__":
    rom = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "build", "fsub.nes")
    name = sys.argv[2] if len(sys.argv) > 2 else "DrawPicture"
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 100
    t = int(os.environ.get("TRACK", "0"))
    sim = Sim(rom, wTrack=t)
    rnd = random.Random(1)
    total, worst, prof = 0, 0, {}
    for _ in range(n):
        S, A, T = rnd.randrange(16384 * 256), rnd.randrange(-9000, 9000), rnd.randrange(-12 * 256, 12 * 256)
        sim.poke("wS", S, S >> 8, S >> 16)
        sim.poke("wA", A, A >> 8)
        sim.poke("wTheta", 0, T, T >> 8)
        c, p = sim.call(name)
        total += c
        worst = max(worst, c)
        for k, v in p.items():
            prof[k] = prof.get(k, 0) + v
    print(f"sim: {name}: {total / n:.0f} cycles on average, {worst} at most ({n} car states, track {t})")
    for k, v in sorted(prof.items(), key=lambda kv: -kv[1])[:14]:
        print(f"  {v / n:8.0f}  {k}")
