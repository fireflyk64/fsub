#!/usr/bin/env python3
"""How much of a picture's two frames is left over: the ROM driven along a track (Up held),
the turns of its wait for the vertical blank read for each picture.
usage: prof.py [ROM] [FRAMES] [TRACK] [PAD]     (PAD: libretro bits, default 16 = Up)"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from nesrun import Nes

rom = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "build", "fsub.nes")
frames = int(sys.argv[2]) if len(sys.argv) > 2 else 1200
nes = Nes(rom)
nes.labels(os.path.join(os.path.dirname(os.path.abspath(rom)), "fsub.lbl"))
nes.run(10)
if len(sys.argv) > 3:
    nes.poke("wTrack", int(sys.argv[3]))
    nes.pad = 4
    nes.run(4)
nes.pad = int(sys.argv[4]) if len(sys.argv) > 4 else 16
idle, stood = [], []
last = nes.peek("tDone")
since = 0
for f in range(frames):
    nes.run()
    since += 1
    d = nes.peek("tDone")
    if d != last:
        last = d
        idle.append((nes.peek("tIdle") | nes.peek("tIdle", off=1) << 8) * 14)
        stood.append(nes.peek("steps"))
idle = np.array(idle[4:])
stood = np.array(stood[4:])
print(f"prof: {len(idle)} pictures in {frames} frames; frames a picture: "
      + ", ".join(f"{v}: {np.sum(stood == v)}" for v in sorted(set(stood.tolist())))
      + f"; cycles to spare: {idle.mean():.0f} on average, {idle.min()} at least")
