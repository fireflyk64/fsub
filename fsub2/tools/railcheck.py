#!/usr/bin/env python3
"""How far from the centre line the car really got in a run (tools/run.cjs), by the course's
own geometry, not the game's arithmetic.  usage: railcheck.py OUTDIR [TRACK]
The rail is 72 units from the centre line and the road's edge 84."""
import json, math, sys
import numpy as np
from common import Course, load_tracks, STEP_RAD, LAP
out, t = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 0
c = Course(load_tracks()[t])
worst = (0, None); over = 0; n = 0
for st in json.load(open(out + "/states.json"))[20:]:
    s = (st["s"] / 256.0) % LAP
    a = st["a"] - 65536 if st["a"] & 0x8000 else st["a"]
    th = st["theta"] - (1 << 24) if st["theta"] & 0x800000 else st["theta"]
    x, y, h = c.pose(s)
    hd = h + th / 65536.0 * STEP_RAD
    aw = a / 256.0 * 104 / 64
    px, py = x + aw * math.cos(hd), y - aw * math.sin(hd)
    i = c.index(s)
    sl = slice(max(i - 80, 0), i + 80)
    d = float(np.min(np.hypot(c.x[sl] - px, c.y[sl] - py)))
    n += 1; over += d > 84
    if d > worst[0]: worst = (d, st["f"])
print(f"railcheck: furthest from the centre line {worst[0]:.1f} units (frame {worst[1]}); frames past the road's edge (84): {over} of {n}")
