#!/usr/bin/env python3
"""Look for twitches in a run: road edges that jerk between consecutive frames.

usage: pops.py OUTDIR
For each visible edge on each line: its second difference in time (x[f+1] - 2x[f] + x[f-1]).
Smooth motion keeps that within a pixel or two whatever the speed; a pop shows as a spike.
"""
import json, os, sys
import numpy as np

st = json.load(open(os.path.join(sys.argv[1], "states.json")))
st = [s for s in st if s["f"] >= 4]
L = np.array([s["spanL"] for s in st], dtype=int)
R = np.array([s["spanR"] for s in st], dtype=int)
tot = 0
hist = np.zeros(64, dtype=int)
worst = []
for name, X in (("L", L), ("R", R)):
    vis = (X >= 50) & (X <= 205)
    ok = vis[2:] & vis[1:-1] & vis[:-2]
    j = np.abs(X[2:] - 2 * X[1:-1] + X[:-2])
    vals = j[ok]
    tot += len(vals)
    hist += np.bincount(np.minimum(vals, 63), minlength=64)
    fr, ln = np.nonzero(ok & (j >= 6))
    for f, l in zip(fr, ln):
        worst.append((int(j[f, l]), st[f + 1]["f"], name, int(l) + 8, X[f:f + 3, l].tolist()))
c = np.cumsum(hist) / max(tot, 1)
print("edge jerk px: " + "  ".join(f"<={k}: {100 * c[k]:.2f}%" for k in (0, 1, 2, 3, 5, 9)), f" (n={tot})")
worst.sort(reverse=True)
frames = {}
for w in worst:
    frames.setdefault(w[1], []).append(w)
print(f"frames with a jerk >= 6 px somewhere: {len(frames)} of {len(st)}")
for f in sorted(frames, key=lambda f: -len(frames[f]))[:10]:
    ws = frames[f]
    print(f"  frame {f}: {len(ws)} edge-lines, worst {ws[0][0]} px at line {ws[0][3]} {ws[0][2]} {ws[0][4]}")
