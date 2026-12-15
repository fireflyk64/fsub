#!/usr/bin/env python3
"""The vertical blank's room with the wind in the grass, measured in Mesen.

A build with NMITEST (make OUT=build/nmitest AFLAGS="-D NMITEST") waits 10 x tNmiPad more
cycles where the blank's writes to the screen end, then notes the MMC5's "in frame" flag
(tNmiLate bit 6: the PPU has begun the next picture).  In a race on GOLD WIND, for two loads
of the blank, the largest wait with the flag still clear:

    least   no grass cells, no new picture, no palette, nothing for the third nametable
    most    GRASS_NMI grass cells (rewriting cells of the first row as they are), a new
            picture going up (the buffers swapped), all 32 colours, XQ cells of the third
            nametable (a row of it that is not shown, rewritten with 0)

The difference between the two waits is what the most costs over the least, which the
cycles counted in src/grass.s and the report say; the least's own wait is the room left.

usage: check_grass_nmi.py [ROM]       (default build/nmitest/fsub.nes)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_grass as G  # noqa: E402
import nesfin as F  # noqa: E402
from check_grass import pilot  # noqa: E402
from nesrun import Nes  # noqa: E402

XQ = 4                              # the status bar writes four cells a picture at most
EXRAM = 0x5C00


def main():
    rom = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "build", "nmitest", "fsub.nes")
    nes = Nes(rom)
    sym = nes.labels(os.path.join(os.path.dirname(os.path.abspath(rom)), "fsub.lbl"))
    assert "tNmiPad" in sym, "not an NMITEST build"
    layout = __import__("json").load(open(os.path.join(HERE, "..", "build", "layout.json")))
    nmax = layout["GRASS_NMI"]
    calm = b"".join(F.ground("grass").nametables())
    nes.start(wTrack=G.grass_track(), wColour=0)
    for _ in range(300):
        nes.pad = pilot(nes)
        nes.run()

    def trial(pad, most):
        """One frame with the blank loaded so; -> the flag, or None if the load did not hold."""
        nes.pad = pilot(nes)
        back = nes.peek("back")
        if most:
            for i in range(nmax):                   # (row 0: the wind never writes it)
                a = 0x2000 + i
                nes.poke("gqHi", a >> 8, off=i)
                nes.poke("gqLo", a & 255, off=i)
                nes.poke("gqVal", calm[i], off=i)
            nes.poke("gqN", nmax)
            nes.poke("palDirty", 1)
            for i in range(XQ):
                a = EXRAM + 29 * 32 + i
                nes.poke("xqLo", a & 255, off=i)
                nes.poke("xqHi", a >> 8, off=i)
                nes.poke("xqVal", 0, off=i)
            nes.poke("xqN", XQ)
            nes.poke("xqBusy", 0)
            nes.poke("ready", 1)
            nes.poke("since", 1)
        else:
            if nes.peek("gqN") or nes.peek("palDirty") or nes.peek("xqN") or nes.peek("ready"):
                nes.run()
                return None
        nes.poke("tNmiPad", pad)
        nes.run()
        nes.poke("tNmiPad", 0)
        swapped = nes.peek("back") != back
        if swapped != most:
            return None
        return nes.peek("tNmiLate") & 0x40

    def room(most):
        lo, hi = 0, 255                             # the flag clear at lo, set at hi + 1
        while trial(255, most) is None:
            pass
        while lo < hi:
            mid = (lo + hi + 1) // 2
            r = None
            while r is None:
                r = trial(mid, most)
            if r:
                hi = mid - 1
            else:
                lo = mid
        return lo

    least = [room(False) for _ in range(3)]
    most = [room(True) for _ in range(3)]
    d = 10 * (min(least) - max(most))
    print(f"check_grass_nmi: the wait the flag allows: {least} x 10 cycles with the least, {most} x 10 "
          f"with the most ({nmax} grass cells, a new picture, 32 colours, {XQ} cells of the third "
          f"nametable): the most costs {d} cycles more; {10 * min(most)} cycles to spare after it "
          f"(to the PPU's first fetch of the picture: the flag rises at the end of the line before)")


if __name__ == "__main__":
    main()
