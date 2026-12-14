#!/usr/bin/env python3
"""Check the ROM's ground against what the Game Boy Color shows, pixel for pixel.

usage: check.py [ROM [FRAMES]]      (default build/fsub.nes, 300 frames)
Runs the ROM in Mesen and, every frame, draws the picture the ROM says is up (its `shown`)
from the Game Boy's line buffer (build/expect.json: row, SCX and stripe shades of each line)
and compares the 80 ground lines.  Reports the lines that differ inside the Game Boy's 160
columns, and where the background's edges fell (the $2001 writes).
"""
import json
import os
import sys

import numpy as np

from nesrun import Nes

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(os.path.dirname(HERE), "build")
GROUND_Y, LINES, EDGE = 104, 80, 8          # EDGE: columns either side of each end of the window, where
#                                             the background's switching on and off may fall


def labels(path):
    out = {}
    for line in open(path):
        _, addr, name = line.split()
        out[name.lstrip(".")] = int(addr, 16)
    return out


def expected(ex, lines):
    """-> the 80 lines as the window should show them (black outside it), and the same rows
    all the way across (what is there to see if the background is on too early or too late)."""
    px = np.array(ex["px"])
    out = np.zeros((LINES, 256), dtype=int)
    wide = np.zeros((LINES, 256), dtype=int)
    x0 = ex["view_x"]
    cols = np.arange(256)
    for i, (m, scx, combo) in enumerate(lines):
        lut = np.array((0, 2, 3 - (combo >> 2), 3 - (combo & 3)))
        wide[i] = lut[px[m][(cols - x0 + scx) & 255]]
        out[i, x0:x0 + 160] = wide[i, x0:x0 + 160]
    return out, wide


def check(rom, frames, quiet=False):
    ex = json.load(open(os.path.join(BUILD, "expect.json")))
    lab = labels(os.path.splitext(rom)[0] + ".lbl")
    nes = Nes(rom)
    x0 = ex["view_x"]
    bad_frames = bad_lines = bad_scroll = checked = 0
    lefts, rights = {}, {}
    seen = set()
    nes.run(10)
    for f in range(frames):
        shown = nes.ram[lab["shown"]] | nes.ram[lab["shown"] + 1] << 8
        nes.run()
        after = nes.ram[lab["shown"]] | nes.ram[lab["shown"] + 1] << 8
        if after != shown:
            continue                                # (the frame the picture changed in: either)
        grey = nes.frame[GROUND_Y:GROUND_Y + LINES].astype(int).sum(axis=2)
        levels = np.searchsorted(np.array([100, 350, 650]), grey)       # black, dark, light, white
        want, wide = expected(ex, ex["pictures"][shown])
        # inside the window: the Game Boy's picture; outside: black; in between: either
        diff = (levels[:, x0:x0 + 160] != want[:, x0:x0 + 160]).any(axis=1)
        outside = levels.copy()
        outside[:, x0 - EDGE:x0 + 160 + EDGE] = 0
        diff |= outside.any(axis=1)
        wrong = ((levels != 0) & (levels != wide)).any(axis=1)        # lit, and not this row there
        wrong |= (levels[:, x0 + 24:x0 + 136] != want[:, x0 + 24:x0 + 136]).any(axis=1)
        bad_scroll += int(wrong.sum())              # (the scroll or the tiles, wherever the window is)
        diff |= wrong
        # where the window's ends are, on lines that are lit all round them
        for i in range(LINES):
            lit = np.nonzero(levels[i])[0]
            if len(lit) and wide[i, x0 - 12:x0 + 12].all():
                lefts[int(lit[0])] = lefts.get(int(lit[0]), 0) + 1
            if len(lit) and wide[i, x0 + 148:x0 + 172].all():
                rights[int(lit[-1])] = rights.get(int(lit[-1]), 0) + 1
        checked += 1
        seen.add(shown)
        if diff.any():
            bad_frames += 1
            bad_lines += int(diff.sum())
            if bad_frames <= 3 and not quiet:
                rows = np.nonzero(diff)[0]
                print(f"frame {f} picture {shown}: {len(rows)} lines differ, first {rows[:6]}")
    return dict(checked=checked, pictures=len(seen), bad_frames=bad_frames, bad_lines=bad_lines, bad_scroll=bad_scroll,
                left=dict(sorted(lefts.items())), right=dict(sorted(rights.items())))


if __name__ == "__main__":
    rom = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BUILD, "fsub.nes")
    r = check(rom, int(sys.argv[2]) if len(sys.argv) > 2 else 300, quiet="-q" in sys.argv)
    if "-q" in sys.argv:
        print(json.dumps(r))
        sys.exit(0)
    print(f"check: {r['checked']} frames of {r['pictures']} pictures, {r['bad_frames']} differ ({r['bad_lines']} lines; {r['bad_scroll']} by their scroll or tiles)")
    print(f"  first lit column: {r['left']}\n  last lit column:  {r['right']}")
    sys.exit(1 if r["bad_frames"] else 0)
