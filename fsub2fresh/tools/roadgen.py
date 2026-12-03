"""Road pictures, offline side: the exact spans of the road and their encoding as chains.

Changing this file regenerates the road data (minutes).  The run-time side is road.py.
"""
import math

import os

import numpy as np

from common import CAR_D, CAR_Z, D_END, D_TOP, H, XB_OFF, X9_OFF
from road import END, GAP, HOLD, HOLDA, MAX_SEG, X9_MAX, seg_values

BACK = 768              # units of course behind the car that a picture looks at
FWD = 3072              # ... and ahead
LINES = np.arange(D_TOP, D_END + 1)          # 8..88 (88 is only the chains' end vertex)
ZD = H / LINES
TOL = 0.75              # px the ideal line of a chain may be off the true edge where it shows
SLACK = 0.5             # more for the integer walk's rounding


# ----------------------------------------------------------------------------------------
# Exact spans
# ----------------------------------------------------------------------------------------
def _cross(u0, z0, u1, z1):
    """Where edges (u0,z0)-(u1,z1) cross each scan depth: (lines x edges), nan if not."""
    dz = z1 - z0
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (ZD[:, None] - z0[None, :]) / dz[None, :]
        u = u0[None, :] + t * (u1 - u0)[None, :]
    ok = (t >= 0) & (t <= 1) & (dz != 0)[None, :]
    return np.where(ok, u, np.nan)


def exact_spans(course, s, theta, a_world=0.0):
    """Left/right screen x of the road on lines 8..88 (nan where there is none).

    The car is at the centre-line point s, moved a_world along its own across-axis; its
    heading is theta radians right of the road there.  Per line the span is the first
    stretch of road (in course order from the car) that reaches that depth.
    """
    i0 = course.index(s)
    lo, hi = i0 - BACK // course.FINE, i0 + FWD // course.FINE
    px0, py0, h0 = course.pose(s)
    h = h0 + theta
    fx, fy = math.sin(h), math.cos(h)
    rx, ry = fy, -fx
    cx = px0 + a_world * rx - CAR_Z * fx
    cy = py0 + a_world * ry - CAR_Z * fy

    def cam(px, py):
        px = px[lo:hi + 1] - cx
        py = py[lo:hi + 1] - cy
        return px * rx + py * ry, px * fx + py * fy

    lu, lz = cam(course.lx, course.ly)
    ru, rz = cam(course.rx, course.ry)
    n = hi - lo                                     # quads
    cl = _cross(lu[:-1], lz[:-1], lu[1:], lz[1:])   # left side of quad i
    cr = _cross(ru[:-1], rz[:-1], ru[1:], rz[1:])
    cc = _cross(lu, lz, ru, rz)                     # cap i (n + 1 of them)
    st = np.stack([cl, cr, cc[:, :-1], cc[:, 1:]])
    mask = ~np.isnan(st).all(axis=0)
    qlo = np.where(np.isnan(st), np.inf, st).min(axis=0)
    qhi = np.where(np.isnan(st), -np.inf, st).max(axis=0)
    q0 = i0 - lo
    nl = len(LINES)
    left = np.full(nl, np.nan)
    right = np.full(nl, np.nan)
    for k in range(nl):
        m = mask[k]
        if m[q0]:
            a = q0
        elif m[q0 + 1]:                             # the car sits on the seam of two quads
            a = q0 + 1
        elif m[q0 - 1]:
            a = q0 - 1
        elif LINES[k] <= CAR_D:                     # further than the car: look ahead
            nz = np.flatnonzero(m[q0:])
            if len(nz) == 0:
                continue
            a = q0 + nz[0]
        else:                                       # nearer than the car: look behind
            nz = np.flatnonzero(m[:q0])
            if len(nz) == 0:
                continue
            a = nz[-1]
        b = a
        while a > 0 and m[a - 1]:
            a -= 1
        while b < n - 1 and m[b + 1]:
            b += 1
        d = LINES[k]
        left[k] = 80 + qlo[k, a:b + 1].min() * d / 104.0
        right[k] = 80 + qhi[k, a:b + 1].max() * d / 104.0
    return left, right


# ----------------------------------------------------------------------------------------
# Fitting chains
# ----------------------------------------------------------------------------------------
def _bounds(t, d):
    """Allowed [lo, hi] in x9 for target t (screen x, may be far off) on line d."""
    mlo = -10 - 1.4 * d
    mhi = 169 + 1.4 * d
    tol = TOL * (1 + FAR * np.maximum(FAR_BELOW - d, 0) / 8.0)    # (looser toward the horizon,
    lo = np.where(t < mlo, -1e9, np.where(t > mhi, mhi, t - tol)) + X9_OFF   # for the few
    hi = np.where(t < mlo, mlo, np.where(t > mhi, 1e9, t + tol)) + X9_OFF    # pictures over the cap)
    return lo, hi


def _fit_run(t, a, b):
    """Vertices for lines a..b-1 of target t (indexed by line - D_TOP); ends with one at b.

    Each segment runs as far as one straight line can stay inside every line's bounds
    (a shrinking cone of slopes from the segment's start), then is checked with the real
    integer walk and shortened if rounding broke it.
    """
    idx = lambda d: d - D_TOP
    if b - a >= 2:
        ext = t[idx(b - 1)] + (t[idx(b - 1)] - t[idx(b - 2)])
    else:
        ext = t[idx(b - 1)]
    tt = np.append(t[idx(a):idx(b)], ext)            # targets for lines a..b
    dl = np.arange(a, b + 1)
    lo, hi = _bounds(tt, dl)
    lo = lo.tolist()
    hi = hi.tolist()
    cl = lambda v: int(min(max(round(v), 1), X9_MAX - 1))
    verts = [(a, cl(tt[0] + X9_OFF))]
    d0 = a
    while d0 < b:
        x0 = verts[-1][1]
        smin, smax = -1e18, 1e18
        cones = []
        for d1 in range(d0 + 1, min(b, d0 + MAX_SEG) + 1):
            dd = d1 - d0
            smin = max(smin, (lo[d1 - a] - x0) / dd)
            smax = min(smax, (hi[d1 - a] - x0) / dd)
            if smin > smax:
                break
            cones.append((d1, smin, smax))
        best = None
        for d1, s0, s1 in reversed(cones):
            dd = d1 - d0
            mid = 0.5 * (max(s0, -1e6) + min(s1, 1e6))
            base = cl(x0 + mid * dd)
            for x1 in (base, base - 1, base + 1):
                if not 1 <= x1 <= X9_MAX - 1:
                    continue
                v = seg_values(x0, x1, dd)
                ok = True
                for i in range(dd):
                    if not lo[d0 - a + i] - SLACK <= v[i] <= hi[d0 - a + i] + SLACK:
                        ok = False
                        break
                if ok and (d1 == b or lo[d1 - a] - SLACK <= x1 <= hi[d1 - a] + SLACK):
                    best = (d1, x1)
                    break
            if best:
                break
        if best is None:                             # cannot even hold one line: force it
            best = (d0 + 1, cl(tt[d0 + 1 - a] + X9_OFF))
        verts.append(best)
        d0 = best[0]
    return verts


def _jumps(t, a, b):
    """Lines in a+1..b-1 where the target jumps (rather than slopes) from the line above."""
    out = []
    dl = np.arange(a, b)
    # (a jump from one place off the screen to another is not seen: no vertices spent on it)
    v = np.clip(t[a - D_TOP:b - D_TOP], -10 - 1.4 * dl, 169 + 1.4 * dl)
    for i in range(1, len(v)):
        step = abs(v[i] - v[i - 1])
        if step < 14:
            continue
        before = abs(v[i - 1] - v[i - 2]) if i >= 2 else 0
        after = abs(v[i + 1] - v[i]) if i + 1 < len(v) else 0
        if step > 3 * before + 8 and step > 3 * after + 8:
            out.append(a + i)
    return out


def fit_chain(t):
    """Encode one edge (targets for lines 8..87, nan = no road) as chain items."""
    items = []                                       # ('v', d, x9) | ('gap',) | ('hold',)
    d = D_TOP
    have = ~np.isnan(t[:D_END - D_TOP])
    while d < D_END:
        if not have[d - D_TOP]:
            d += 1
            continue
        b = d
        while b < D_END and have[b - D_TOP]:
            b += 1
        cuts = [d] + _jumps(t, d, b) + [b]
        for k in range(len(cuts) - 1):
            if k:
                # the jump happens on the line of whichever side of it is nearer the screen
                c = cuts[k]
                before, after = t[c - 1 - D_TOP], t[c - D_TOP]
                off = lambda v: max(0 - v, v - 159, 0)       # px outside the screen
                items.append(("holda",) if off(before) < off(after) else ("hold",))
            for (vd, vx) in _fit_run(t, cuts[k], cuts[k + 1]):
                items.append(("v", vd, vx))
        if b < D_END:
            items.append(("gap",))
        d = b
    return items


def encode_chain(items):
    out = bytearray()
    for it in items:
        if it[0] == "v":
            _, d, x9 = it
            out += bytes((((d - D_TOP) & 0x7F) | ((x9 >> 8) << 7), x9 & 0xFF))
        else:
            out += bytes([{"gap": GAP, "hold": HOLD, "holda": HOLDA}[it[0]]] * 2)
    out += bytes([END, END])
    return bytes(out)


PIC_MAX = int(os.environ.get("PIC_MAX", "36"))      # bytes a picture may take: what the game
                                                    # pays per frame grows with every vertex
TOLS = ((0.75, 0), (1.0, 0), (1.25, 0), (1.5, 0), (2.0, 0), (2.5, 0), (3.0, 0), (4.0, 0),
        (4.0, 1), (4.0, 2), (4.0, 4))        # (tolerance in px, how much looser far off)
FAR = 0
HARD_OVER = 6           # bytes over PIC_MAX a picture may be at the very most
FAR_BELOW = 28          # lines above this one (d smaller) are "far off"


def encode_picture(left, right):
    """Chains for both edges.  Spans are stored half-open: left = first pixel, right = one past.
    The few pictures that would need more than PIC_MAX bytes are fitted more loosely."""
    global TOL, FAR
    try:
        for TOL, FAR in TOLS:
            out = encode_chain(fit_chain(left)) + encode_chain(fit_chain(right))
            if len(out) <= PIC_MAX:
                break
        # the very few still well over (a hairpin's tangle at a wide angle): without the far
        # lines of the road, from the horizon down, until it fits
        cut = D_TOP + 2
        while len(out) > PIC_MAX + HARD_OVER and cut < 48:
            l2, r2 = left.copy(), right.copy()
            l2[:cut - D_TOP] = np.nan
            r2[:cut - D_TOP] = np.nan
            out = encode_chain(fit_chain(l2)) + encode_chain(fit_chain(r2))
            cut += 2
    finally:
        TOL, FAR = TOLS[0]
    return out


def exact_bytes(course, s, theta, a_world):
    """What render_spans would ideally give: the true spans as saturated bytes."""
    l, r = exact_spans(course, s, theta, a_world)
    out = []
    for arr, none in ((l, 255), (r, 0)):
        v = np.where(np.isnan(arr), none - XB_OFF, np.round(arr))
        out.append(np.clip(v + XB_OFF, 0, 255).astype(int)[:D_END - D_TOP])
    return out
