#!/usr/bin/env python3
"""Where a race's pictures spend their time: RAM snapshots taken in Mesen during a race (an
autopilot down the middle, rivals racing), each picture's work then replayed in tools/sim.py's
6502 (UpdateHud, UpdateMap, two steps of GameSteps, DrawPicture, the scenery) and counted,
by routine.

usage: profrace.py [ROM] [TRACK] [LEVEL] [FRAMES]      (prints the heaviest pictures too)
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from nesrun import Nes  # noqa: E402
import sim as SIM  # noqa: E402

ROUTINES = ("UpdateHud", "UpdateMap", "GameSteps", "DrawPicture", "SkyStep", "SceneStep", "IceStep")


def snapshots(rom, track, level, frames, every=6):
    nes = Nes(rom)
    nes.labels(os.path.join(os.path.dirname(os.path.abspath(rom)), "fsub.lbl"))
    nes.start(wTrack=track, wLevel=level)
    out = []
    was = 0
    for f in range(frames):
        a = int.from_bytes(nes.peek("wA", 2), "little", signed=True) / 256
        th = int.from_bytes(nes.peek("wTheta", 2, off=1), "little", signed=True) / 256
        want = max(-12, min(12, -a * 0.35))
        p = 1
        if th < want - 0.6:
            p |= 1 << 7
        if th > want + 0.6:
            p |= 1 << 6
        nes.pad = p
        nes.run()
        r = nes.peek("ready")
        if r and not was and f > 60 and f % every < 2:
            out.append((bytes(nes.ram), bytes(nes.wram[:0x2000]), p))
        was = r
    return out


def main():
    rom = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "build", "fsub.nes")
    track = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    level = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    frames = int(sys.argv[4]) if len(sys.argv) > 4 else 1200
    snaps = snapshots(rom, track, level, frames)
    sim = SIM.Sim(rom, wTrack=track)
    totals, per = [], {}
    for ram, wram, pad in snaps:
        sim.mem.ram[:] = ram
        sim.mem.wram[:] = wram
        sim.poke("hSteps", 2)
        sim.poke("hStepsN", 2)
        sim.poke("hKeys", 2)                            # (the gas: the Game Boy's B)
        sim.poke("hNewKeys", 0)
        sim.poke("ready", 0)
        tot, prof = 0, {}
        for r in ROUTINES:
            c, p = sim.call(r)
            tot += c
            for k, v in p.items():
                prof[k] = prof.get(k, 0) + v
        totals.append(tot)
        for k, v in prof.items():
            per.setdefault(k, []).append(v)
    t = np.array(totals)
    n = len(t)
    print(f"profrace: track {track}, level {level}: {n} pictures; a picture's work {t.mean():.0f} cycles "
          f"on average, {np.percentile(t, 95):.0f} at the 95th, {t.max()} at most")
    for k, v in sorted(per.items(), key=lambda kv: -sum(kv[1]))[:22]:
        v = v + [0] * (n - len(v))
        print(f"  {np.mean(v):7.0f} avg {max(v):7.0f} max  {k}")


if __name__ == "__main__":
    main()
