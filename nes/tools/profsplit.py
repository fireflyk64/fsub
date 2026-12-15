#!/usr/bin/env python3
"""A split screen picture's work by routine: RAM (both work RAM banks) from a two-player race
in Mesen, then SplitSteps for each player, SplitSync and SplitDraw in tools/sim.py's 6502.
usage: profsplit.py [ROM] [TRACK] [FRAMES]"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sim as SIM  # noqa: E402
from check_split import steer  # noqa: E402
from nesrun import Nes  # noqa: E402
from py65.devices.mpu6502 import MPU  # noqa: E402


class Banked(SIM.Mem):
    def __init__(self, prg, w):
        super().__init__(prg)
        self.wbanks = {0: bytearray(w[:0x2000]), 4: bytearray(w[0x8000:0xA000])}
        self.rb = 0

    def __getitem__(self, a):
        if 0x6000 <= a < 0x8000:
            return self.wbanks[self.rb][a - 0x6000]
        return SIM.Mem.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a == 0x5113:
            self.rb = v & 7
        elif 0x6000 <= a < 0x8000:
            self.wbanks[self.rb][a - 0x6000] = v
        else:
            SIM.Mem.__setitem__(self, a, v)


def main():
    rom = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "build", "fsub.nes")
    t = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    frames = int(sys.argv[3]) if len(sys.argv) > 3 else 600
    nes = Nes(rom)
    sym = nes.labels(os.path.join(os.path.dirname(os.path.abspath(rom)), "fsub.lbl"))
    nes.start(wTrack=t, wLevel=2, wMode=2)
    data = open(rom, "rb").read()
    prg = data[16:16 + data[4] * 16384]
    s = SIM.Sim.__new__(SIM.Sim)
    s.sym = sym
    s.code = sorted((a, n) for n, a in sym.items() if a >= 0x8000 and not n.startswith(("@", "LOCAL")))
    s.game = json.load(open(os.path.join(HERE, "..", "build", "layout.json")))["DATA_BANKS"]
    totals, prof, phase, pmax = [], {}, {}, {}
    for f in range(frames):
        nes.pad, nes.pad2 = steer(nes, 0), steer(nes, 1)
        nes.run()
        if f % 40 != 39:
            continue
        while not nes.peek("ready"):
            nes.run()
        s.mem = Banked(prg, bytes(nes.wram[:0x10000]))
        s.mem.ram[:] = bytes(nes.ram)
        s.mem.rb = nes.peek("ramBank")
        s.mpu = MPU(memory=s.mem)
        s.poke("ready", 0)
        s.poke("splitKeep", 2, off=1)
        tot = 0
        for r in ("SplitTwoSteps", "SplitSync", "SplitDraw"):
            c, p = s.call(r)
            phase[r] = phase.get(r, 0) + c
            pmax[r] = max(pmax.get(r, 0), c)
            tot += c
            for k, v in p.items():
                prof[k] = prof.get(k, 0) + v
        totals.append(tot)
    n = len(totals)
    print(f"profsplit: track {t}: {n} pictures: {sum(totals) / n:.0f} cycles on average, {max(totals)} at most")
    print("  " + ", ".join(f"{k} {v / n:.0f} (at most {pmax[k]})" for k, v in phase.items()))
    for k, v in sorted(prof.items(), key=lambda kv: -kv[1])[:int(os.environ.get("TOP", "16"))]:
        a = s.sym.get(k)
        print(f"  {v / n:7.0f}  {k}" + (f"  ({s.counts.get(a, 0) / n:.1f} calls)" if a in getattr(s, "counts", {}) else ""))


if __name__ == "__main__":
    main()
