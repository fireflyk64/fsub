"""Road pictures, run-time side: the tables and the integer reference renderer.

A *picture* is, for one position along the lap (every S_STEP units) and one heading cell, the
road's left and right edge on every ground line, seen by a camera CAR_Z behind the centre-line
point and looking along (road tangent + cell heading).  It is stored as two chains of
(line, x) vertices (roadgen.py makes them).

Every frame the game turns one picture into spans in four exact or near-exact steps, all by
table lookup on the vertices:
  forward   the camera is moved ahead by the car's distance past the picture's position
            (lines spread apart and x scales about the centre: exact for a move along the view)
  turn      the view is turned by the heading left over inside the cell (sub-rotation)
  slide     x moves in proportion to the line (a shear: exact for any sideways move)
  walk      an integer line walk between vertices gives one x per line
frame_params() and render_spans() are that code, integer for integer; the assembly matches.
"""
import math

import numpy as np

from common import (A_SCALE, CELLS, CELL_STEPS, D_END, D_TOP, H, S_STEP, STEP_RAD, SUBS,
                    X9_OFF, XO_OFF)

END, GAP, HOLD, HOLDA = 0x7F, 0x7E, 0x7D, 0x7C
X9_MAX = 511
SHEAR_MAX = 560
SHEAR_LINES = 112
CELL_BIAS = CELLS                       # theta + CELL_BIAS steps: odd integer part = cell centre
MID_BIAS = 32                           # quarter-step tables: index (theta + 32) * 4


def walk(xa, ya, xb, yb, n0, n1):
    """The integer line walk.  An edge from (ya, xa) to (yb, xb), y in quarter lines:
    its x on lines n0 .. n1-1 (n0 >= ya/4, yb > ya)."""
    dd = min(yb - ya, 255)
    adx = abs(xb - xa)
    q1, r1 = divmod(adx, dd)
    o = 4 * n0 - ya                             # quarter lines from the vertex to the first line
    first = o * r1 + dd // 2
    x = o * q1 + first // dd
    err = first % dd
    q = min(4 * q1 + (4 * r1) // dd, 255)
    r = (4 * r1) % dd
    out = []
    for _ in range(n1 - n0):
        out.append(xa + x if xb >= xa else xa - x)
        x += q
        err += r
        if err >= dd:
            err -= dd
            x += 1
    return out


def seg_values(x0, x1, dd):
    """walk() between two vertices on whole lines dd apart (what the encoder fits with)."""
    return walk(x0, 0, x1, 4 * dd, 0, dd)


MAX_SEG = 50                            # lines a stored segment may span (so dd fits a byte)


# ----------------------------------------------------------------------------------------
# Forward tables: the camera moved t = ti/2 units along its view
# ----------------------------------------------------------------------------------------
FWD_LEVELS = 32
G_LEVELS = 32
G_STEP = 0.003


def fwd_tables():
    """FWDY[ti][d - 8] -> new line * 4;  GIDX[ti][d - 8] -> g level;  CORR[g][x9 / 2] -> px."""
    fwdd = np.zeros((FWD_LEVELS, 128), dtype=np.int32)
    gidx = np.zeros((FWD_LEVELS, 128), dtype=np.int32)
    for ti in range(FWD_LEVELS):
        t = ti * 0.5
        for dm in range(128):
            d = dm + D_TOP
            d1 = d / max(1 - t * d / H, 0.5)
            fwdd[ti, dm] = min(int(math.floor(4 * d1 + 0.5)), 4 * 99)
            gidx[ti, dm] = min(int(math.floor(t * d1 / H / G_STEP + 0.5)), G_LEVELS - 1)
    corr = np.zeros((G_LEVELS, 256), dtype=np.int32)
    for g in range(G_LEVELS):
        for i in range(256):
            v = int(math.floor((2 * i - X9_OFF - 80) * g * G_STEP + 0.5))
            corr[g, i] = min(max(v, -32), 31) + 32          # stored + S_BIAS
    return fwdd, gidx, corr


FWDY, GIDX, CORR = fwd_tables()


def car_tables():
    """By heading in quarter steps, index (theta + MID_BIAS) * 4: cos * 256, |sin| * A_SCALE * 256."""
    cos, sina = [], []
    for i in range(256):
        th = (i / 4.0 - MID_BIAS) * STEP_RAD
        cos.append(min(int(round(math.cos(th) * 256)), 255))
        sina.append(min(int(round(abs(math.sin(th)) * A_SCALE * 256)), 255))
    return cos, sina


COS, SINA = car_tables()


# ----------------------------------------------------------------------------------------
# Sub-rotation tables
# ----------------------------------------------------------------------------------------
C_RANGE = 14            # y' = y * (1 + c/256), c in -14..14


def sub_delta(j):
    """Radians the view is turned right of the cell centre in sub-step j."""
    return ((j + 0.5) / SUBS * 2 - 1) * (CELL_STEPS / 2) * STEP_RAD


S_BIAS = 32             # the two x tables are stored + 32 so their sum is unsigned
XO_BASE = XO_OFF - X9_OFF - 2 * S_BIAS


def rot_tables():
    """ROTD[j][idx]: px the turn moves x (+ S_BIAS);  ROTC[j][idx]: c, how it stretches y;
    ADJM[|c|][d - 8]: quarter lines that is at line d."""
    rotd = np.zeros((SUBS, 256), dtype=np.int32)
    rotc = np.zeros((SUBS // 2, 256), dtype=np.int32)       # (half as fine: it changes slowly)
    for j in range(SUBS):
        dl = sub_delta(j)
        for i in range(256):
            x = 2 * i - X9_OFF
            b = math.atan((x - 80) / 160.0)
            x2 = 80 + 160 * math.tan(b - dl)
            rotd[j, i] = min(max(int(round(x2 - x)), -S_BIAS), S_BIAS - 1) + S_BIAS
    for j in range(SUBS // 2):
        dl = 0.5 * (sub_delta(2 * j) + sub_delta(2 * j + 1))
        for i in range(256):
            b = math.atan((2 * i - X9_OFF - 80) / 160.0)
            g = math.cos(b) / math.cos(b - dl) - 1
            rotc[j, i] = min(max(int(round(g * 256)), -C_RANGE), C_RANGE)
    adjm = np.zeros((C_RANGE + 1, 128), dtype=np.int32)
    for c in range(C_RANGE + 1):
        for dm in range(128):
            adjm[c, dm] = int(math.floor(4 * (dm + D_TOP) * c / 256.0 + 0.5))
    return rotd, rotc, adjm


ROTD, ROTC, ADJM = rot_tables()


# ----------------------------------------------------------------------------------------
# The run-time renderer, integer for integer
# ----------------------------------------------------------------------------------------
def s16(v):
    v &= 0xFFFF
    return v - 65536 if v & 0x8000 else v


def frame_params(S, A, THETA, L3):
    """From the car's state (wS 16.8, wA 8.8 signed, wTheta 8.8 signed, 3 x bend level of
    the chunk): which picture, and the numbers for the four steps."""
    eps = (S >> 4) & (16 * S_STEP - 1)          # past the picture's position, 1/16 units
    mag = (abs(L3) * eps) >> 4                  # the road's turn over that, steps 8.8
    bend = mag if L3 >= 0 else -mag
    half = (mag >> 1) if L3 >= 0 else -(mag >> 1)
    theta_k = THETA + bend                      # heading against the road at the picture
    mi = ((THETA + half + MID_BIAS * 256) >> 6) & 255
    t = theta_k + CELL_BIAS * 256
    hi, lo = t >> 8, t & 255
    cell = hi >> 1
    sub = ((hi & 1) << 3) | (lo >> 5)
    delta = lo - (0 if hi & 1 else 256)
    ti = min((((eps * COS[mi]) >> 8) + 4) >> 3, FWD_LEVELS - 1)
    lat = (eps * SINA[mi]) >> 4
    if THETA + half < 0:
        lat = -lat
    a2 = s16(A - lat - ((67 * delta) >> 4))
    return dict(si=(S >> 8) // S_STEP, cell=cell, sub=sub, k=a2 >> 6, ti=ti)


def chain_items(pic):
    """The picture's two chains as items: ('v', d - 8, x9) or a marker code."""
    out = []
    pos = 0
    ends = 0
    while ends < 2:
        b = pic[pos]
        low = b & 0x7F
        if low >= HOLDA:                     # a marker is stored twice: every item is two bytes
            ends += low == END
            out.append(low)
            pos += 2
            continue
        out.append(("v", low, ((b & 0x80) << 1) | pic[pos + 1]))
        pos += 2
    return out


def vertex(dm, x9, ti, j, shear, neg):
    """One stored vertex -> (y in quarter lines, 16-bit x) as drawn this frame."""
    idx = x9 >> 1
    y = int(FWDY[ti][dm])                           # the camera moved ahead ...
    c = int(ROTC[j >> 1][idx])                      # ... and turned
    y = y - int(ADJM[-c][dm]) if c < 0 else y + int(ADJM[c][dm])
    xo = x9 + int(CORR[GIDX[ti][dm]][idx]) + int(ROTD[j][idx]) + XO_BASE
    line = y >> 2
    return y, (xo + shear[line] if neg else xo - shear[line])   # ... and slid sideways


def shear_table(k):
    """Magnitudes of the per-line slide for K = a'/64 px a line (8.8, signed)."""
    m = min(abs(k), SHEAR_MAX)
    return [min((128 + m * d) >> 8, 255) for d in range(128)], (k < 0)


def _sat(xo):
    hi = xo >> 8
    return xo & 0xFF if hi == 2 else (0 if hi < 2 else 255)


def draw_chain(items, pos, ti, j, shear, neg, none_val):
    """Run one chain from items[pos:].  Returns (bytes indexed by line 0..127, next pos)."""
    out = [none_val] * 128
    ncur, ycur, xcur, mode = D_TOP, 0, 0, "none"

    def fill(to, v):
        for n in range(ncur, min(to, D_END)):
            out[n] = v

    while True:
        it = items[pos]
        pos += 1
        if it == END:
            fill(D_END, none_val if mode == "none" else _sat(xcur))
            return out, pos
        if it == GAP:
            mode = "none"
            continue
        if it == HOLD:                       # a jump on the line of the vertex that follows
            mode = "hold"
            continue
        if it == HOLDA:                      # a jump on the line of the vertex before
            mode = "holda"
            continue
        y, xo = vertex(it[1], it[2], ti, j, shear, neg)
        nb = (y + 3) >> 2                    # first line at or below the vertex
        if mode == "holda":
            xcur, mode = xo, "road"          # the vertex before keeps its place, takes this x
            continue
        if mode == "hold":
            fill(nb, _sat(xcur))
            ncur = nb                        # (may step back up: later lines are redrawn)
        elif nb > ncur:
            if mode == "none":
                fill(nb, none_val)
            elif ncur < D_END:
                vals = walk(xcur, ycur, xo, y, ncur, min(nb, D_END))
                for i, v in enumerate(vals):
                    out[ncur + i] = _sat(v)
            ncur = nb
        xcur, ycur, mode = xo, y, "road"


def render_spans(pic, sub, k, ti=0):
    """Left and right span bytes (xb = x + 48, saturated) per line 0..127 for a picture."""
    items = chain_items(pic)
    shear, neg = shear_table(k)
    left, pos = draw_chain(items, 0, ti, sub, shear, neg, 255)
    right, pos = draw_chain(items, pos, ti, sub, shear, neg, 0)
    return left, right
