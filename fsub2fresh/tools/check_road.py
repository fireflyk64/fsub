"""Accuracy and size of the road pictures against the exact spans, on random car states.

usage: check_road.py [TRACK] [N]
Each sample: a random state (position, offset, heading) inside the road and the cone; the
picture it uses is made on the spot; the reference renderer's spans are compared with the
true spans of that exact pose.
"""
import math, random, sys, time, warnings
import numpy as np
from common import *
import road, roadgen

warnings.filterwarnings("ignore")
tracks = load_tracks()
T = int(sys.argv[1]) if len(sys.argv) > 1 else 0
course = Course(tracks[T])
levels = chunk_levels(tracks[T])
random.seed(1)
N = int(sys.argv[2]) if len(sys.argv) > 2 else 300
t0 = time.time()
sizes = []; errs = []; worst = []; tops = []
for n in range(N):
    S = random.randrange(LAP * 256)
    th = random.uniform(-THETA_MAX, THETA_MAX)
    THETA = int(th * 256)
    a = random.uniform(-70, 70) / math.cos(th * STEP_RAD)     # world units along the car's axis
    A = int(a * A_SCALE * 256)
    L3 = 3 * levels[(S >> 16) & 63]
    p = road.frame_params(S, A, THETA, L3)
    thc = (p["cell"] - CELLS // 2) * CELL_STEPS * STEP_RAD
    l, r = roadgen.exact_spans(course, p["si"] * S_STEP, thc)
    pic = roadgen.encode_picture(l, r)
    sizes.append(len(pic))
    L, R = road.render_spans(pic, p["sub"], p["k"], p["ti"])
    eL, eR = roadgen.exact_bytes(course, S / 256.0, THETA / 256.0 * STEP_RAD, A / 256.0 / A_SCALE)
    for name, got, want in (("L", L, eL), ("R", R, eR)):
        g = np.array(got[D_TOP:D_END]); w = np.array(want)
        for i in range(len(w)):
            if not (49 <= w[i] <= 206 or 49 <= g[i] <= 206):
                continue
            # an edge on screen: allow it to be right one line up or down (the road's far tip)
            e = min(abs(int(g[i]) - int(w[k])) for k in (i - 1, i, i + 1) if 0 <= k < len(w))
            errs.append(e)
            if e > 3:
                worst.append((e, S, A, THETA, i + D_TOP, name, int(g[i]), int(w[i])))
errs = np.array(errs)
print("samples", N, "avg bytes %.1f max %d" % (np.mean(sizes), max(sizes)), "time %.1f ms" % ((time.time() - t0) / N * 1000))
print("edge error px: mean %.2f" % errs.mean(), " ".join("<=%d: %.2f%%" % (k, 100 * np.mean(errs <= k)) for k in (0, 1, 2, 3, 5)), "max %d" % errs.max())
worst.sort(reverse=True)
for w in worst[:10]: print(w)
