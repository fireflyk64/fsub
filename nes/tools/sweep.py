#!/usr/bin/env python3
"""Where may the kernel's writes fall?  Builds the ROM with the kernel started 0, 1, 2 ...
cycles later (K_DELAY, K_FINE) and checks each (tools/check.py): the run of delays whose
picture is right is the room the horizontal blank's writes have.
usage: sweep.py FIRST LAST [FRAMES]     (delays in cycles from K_DELAY = 0)"""
import os
import subprocess
import sys

import json

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
what = "K"
if sys.argv[1] in ("K", "S"):           # S: the cycle the kernel's start reads the MMC5's flag on
    what = sys.argv.pop(1)
first, last = int(sys.argv[1]), int(sys.argv[2])
frames = int(sys.argv[3]) if len(sys.argv) > 3 else 60
for n in range(first, last + 1):
    out = f"build/sweep/{n}"
    subprocess.run(["make", "-s", f"OUT={out}", f"AFLAGS=-D {what}_DELAY={n // 5} -D {what}_FINE={n % 5}"] + sys.argv[4:],
                   cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    # (a process each: the core can be loaded once)
    r = json.loads(subprocess.run([sys.executable, os.path.join(HERE, "check.py"), os.path.join(ROOT, out, "fsub.nes"),
                                   str(frames), "-q"], check=True, capture_output=True, text=True).stdout)
    ends = lambda d: f"{min(map(int, d))}..{max(map(int, d))}" if d else "-"
    print(f"{n:4d} cycles ({what}_DELAY {n // 5} {what}_FINE {n % 5}): {r['bad_scroll']:5d} lines wrong by scroll or tiles, {r['bad_lines']:5d} by the window too, in {r['checked']} frames;"
          f" background from column {ends(r['left'])} to {ends(r['right'])}", flush=True)
