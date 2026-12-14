"""Accuracy and size of the NES road pictures against the exact spans, on random car states
(after fsub2/tools/check_road.py).

usage: check_road.py [TRACK] [N]      (S_STEP=, CELL_STEPS=, ROAD_TOL=, PIC_MAX= to try others)
"""
import math
import random
import sys
import time
import warnings

import numpy as np

import nesroad as R
import nesroadgen as G

warnings.filterwarnings("ignore")
tracks = R.gb.load_tracks()
T = int(sys.argv[1]) if len(sys.argv) > 1 else 0
course = R.gb.Course(tracks[T])
levels = R.gb.chunk_levels(tracks[T])
random.seed(1)
N = int(sys.argv[2]) if len(sys.argv) > 2 else 300
t0 = time.time()
sizes, errs, worst = [], [], []
for n in range(N):
    S = random.randrange(R.LAP * 256)
    th = random.uniform(-R.THETA_MAX, R.THETA_MAX)
    THETA = int(th * 256)
    a = random.uniform(-70, 70) / math.cos(th * R.STEP_RAD)
    A = int(a * R.A_SCALE * 256)
    L3 = 3 * levels[(S >> 16) & 63]
    p = R.frame_params(S, A, THETA, L3)
    thc = (p["cell"] * R.CELL_STEPS + R.CELL_STEPS / 2 - R.CELL_BIAS) * R.STEP_RAD
    l, r = G.picture_spans(course, p["si"] * R.S_STEP, thc)
    pic = G.encode_picture(l, r)
    sizes.append(len(pic))
    L, Rt = R.render_spans(pic, p)
    eL, eR = G.exact_x(course, S / 256.0, THETA / 256.0 * R.STEP_RAD, A / 256.0 / R.A_SCALE)
    for name, got, want in (("L", L, eL), ("R", Rt, eR)):
        g = np.array(got[R.D_TOP:R.D_END])
        w = np.array(want)
        for i in range(len(w)):
            vis = lambda v: R.XO_OFF < v < R.XO_OFF + 255
            if not (vis(w[i]) or vis(g[i])):
                continue
            e = min(abs(int(g[i]) - int(w[k])) for k in (i - 1, i, i + 1) if 0 <= k < len(w))
            e = min(e, 99)
            errs.append(e)
            if e > 4:
                worst.append((e, S, A, THETA, i + R.D_TOP, name, int(g[i]) - R.XO_OFF, int(w[i]) - R.XO_OFF))
errs = np.array(errs)
print(f"S_STEP {R.S_STEP} cells {R.CELLS} x {R.CELL_STEPS} steps; samples {N}; "
      f"avg bytes {np.mean(sizes):.1f} max {max(sizes)}; {(time.time() - t0) / N * 1000:.0f} ms each")
print("edge error px: mean %.2f " % errs.mean()
      + " ".join("<=%d: %.2f%%" % (k, 100 * np.mean(errs <= k)) for k in (0, 1, 2, 3, 5, 8)), "max %d" % errs.max())
worst.sort(reverse=True)
for w in worst[:8]:
    print(w)
