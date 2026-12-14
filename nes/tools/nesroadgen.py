"""Road pictures for the NES, offline side: the exact spans of the road and their encoding as
chains (after fsub2/tools/roadgen.py; the run-time side is nesroad.py)."""
import math
import os

import numpy as np

from nesroad import (CAR_D, CAR_Z, CX, D_END, D_LAST, D_STORE, D_TOP, END, FWD_BIAS, GAP, H, HOLD,
                     HOLDA, MAX_SEG, PX, XO_OFF, XS_OFF, seg_values)

BACK = 768              # units of course behind the car that a picture looks at
FWD = 3072              # ... and ahead
TOL = float(os.environ.get("ROAD_TOL", "1.2"))      # px a chain's line may be off the true edge
SLACK = 0.5
M0, M1 = 24.0, 3.3      # px beyond the screen a picture must be right: M0 + M1 * line
PIC_MAX = int(os.environ.get("PIC_MAX", "40"))
HARD_OVER = 6
TOLS = tuple((TOL * f, far) for f, far in ((1, 0), (1.33, 0), (1.67, 0), (2, 0), (2.67, 0),
                                              (3.33, 0), (4, 0), (5.33, 0), (5.33, 1),
                                              (5.33, 2), (5.33, 4)))
FAR = 0
FAR_BELOW = 22


def _cross(zd, u0, z0, u1, z1):
    dz = z1 - z0
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (zd[:, None] - z0[None, :]) / dz[None, :]
        u = u0[None, :] + t * (u1 - u0)[None, :]
    ok = (t >= 0) & (t <= 1) & (dz != 0)[None, :]
    return np.where(ok, u, np.nan)


def exact_spans(course, s, theta, a_world=0.0, back=0.0, lines=None):
    """Left/right screen x of the road on the given lines (default D_TOP..D_END-1), nan where
    there is none.  The car is at the centre-line point s, moved a_world along its own
    across-axis; its heading is theta radians right of the road there; the camera stands
    CAR_Z + back behind it."""
    if lines is None:
        lines = np.arange(D_TOP, D_END)
    lines = np.asarray(lines, dtype=float)
    zd = H / lines
    i0 = course.index(s)
    lo, hi = i0 - BACK // course.FINE, i0 + FWD // course.FINE
    px0, py0, h0 = course.pose(s)
    h = h0 + theta
    fx, fy = math.sin(h), math.cos(h)
    rx, ry = fy, -fx
    cx = px0 + a_world * rx - (CAR_Z + back) * fx
    cy = py0 + a_world * ry - (CAR_Z + back) * fy

    def cam(px, py):
        px = px[lo:hi + 1] - cx
        py = py[lo:hi + 1] - cy
        return px * rx + py * ry, px * fx + py * fy

    lu, lz = cam(course.lx, course.ly)
    ru, rz = cam(course.rx, course.ry)
    n = hi - lo
    cl = _cross(zd, lu[:-1], lz[:-1], lu[1:], lz[1:])
    cr = _cross(zd, ru[:-1], rz[:-1], ru[1:], rz[1:])
    cc = _cross(zd, lu, lz, ru, rz)
    st = np.stack([cl, cr, cc[:, :-1], cc[:, 1:]])
    mask = ~np.isnan(st).all(axis=0)
    qlo = np.where(np.isnan(st), np.inf, st).min(axis=0)
    qhi = np.where(np.isnan(st), -np.inf, st).max(axis=0)
    q0 = i0 - lo
    car_d = H / (CAR_Z + back)
    nl = len(lines)
    left = np.full(nl, np.nan)
    right = np.full(nl, np.nan)
    for k in range(nl):
        m = mask[k]
        if m[q0]:
            a = q0
        elif m[q0 + 1]:
            a = q0 + 1
        elif m[q0 - 1]:
            a = q0 - 1
        elif lines[k] <= car_d:
            nz = np.flatnonzero(m[q0:])
            if len(nz) == 0:
                continue
            a = q0 + nz[0]
        else:
            nz = np.flatnonzero(m[:q0])
            if len(nz) == 0:
                continue
            a = nz[-1]
        b = a
        while a > 0 and m[a - 1]:
            a -= 1
        while b < n - 1 and m[b + 1]:
            b += 1
        d = lines[k]
        left[k] = CX + qlo[k, a:b + 1].min() * d / PX
        right[k] = CX + qhi[k, a:b + 1].max() * d / PX
    return left, right


def picture_spans(course, s, theta):
    """The spans a stored picture is fitted to: lines D_STORE..D_LAST+1, the camera FWD_BIAS
    further back."""
    return exact_spans(course, s, theta, 0.0, FWD_BIAS, np.arange(D_STORE, D_LAST + 2))


# ----------------------------------------------------------------------------------------
# Fitting chains (x in px here; a vertex is stored to 2 px)
# ----------------------------------------------------------------------------------------
def _bounds(t, d):
    mlo = -M0 - M1 * d
    mhi = 255 + M0 + M1 * d
    tol = TOL * (1 + FAR * np.maximum(FAR_BELOW - d, 0) / 6.0)
    lo = np.where(t < mlo, -1e9, np.where(t > mhi, mhi, t - tol))
    hi = np.where(t < mlo, mlo, np.where(t > mhi, 1e9, t + tol))
    return lo, hi


def _cl(v):
    """A target x -> the stored xs (2 px units)."""
    return int(min(max(round((v + XS_OFF) / 2.0), 1), 510))


def _px(xs):
    return 2 * xs - XS_OFF


def _fit_run(t, a, b):
    """Vertices (line, xs) for lines a..b-1 of target t (indexed by line - D_STORE); ends with
    one at b."""
    idx = lambda d: d - D_STORE
    if b - a >= 2:
        ext = t[idx(b - 1)] + (t[idx(b - 1)] - t[idx(b - 2)])
    else:
        ext = t[idx(b - 1)]
    tt = np.append(t[idx(a):idx(b)], ext)
    dl = np.arange(a, b + 1)
    lo, hi = _bounds(tt, dl)
    lo = lo.tolist()
    hi = hi.tolist()
    verts = [(a, _cl(tt[0]))]
    d0 = a
    while d0 < b:
        x0 = _px(verts[-1][1])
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
            base = _cl(x0 + mid * dd)
            for xs1 in (base, base - 1, base + 1):
                if not 1 <= xs1 <= 510:
                    continue
                x1 = _px(xs1)
                v = seg_values(x0 + XO_OFF, x1 + XO_OFF, dd)
                ok = True
                for i in range(dd):
                    if not lo[d0 - a + i] - SLACK <= v[i] - XO_OFF <= hi[d0 - a + i] + SLACK:
                        ok = False
                        break
                if ok and (d1 == b or lo[d1 - a] - SLACK <= x1 <= hi[d1 - a] + SLACK):
                    best = (d1, xs1)
                    break
            if best:
                break
        if best is None:
            best = (d0 + 1, _cl(tt[d0 + 1 - a]))
        verts.append(best)
        d0 = best[0]
    return verts


def _jumps(t, a, b):
    out = []
    dl = np.arange(a, b)
    v = np.clip(t[a - D_STORE:b - D_STORE], -M0 - M1 * dl, 255 + M0 + M1 * dl)
    for i in range(1, len(v)):
        step = abs(v[i] - v[i - 1])
        if step < 28:
            continue
        before = abs(v[i - 1] - v[i - 2]) if i >= 2 else 0
        after = abs(v[i + 1] - v[i]) if i + 1 < len(v) else 0
        if step > 3 * before + 16 and step > 3 * after + 16:
            out.append(a + i)
    return out


def fit_chain(t):
    """Encode one edge (targets for lines D_STORE..D_LAST, nan = no road) as chain items."""
    items = []
    last = D_LAST + 1
    d = D_STORE
    have = ~np.isnan(t[:last - D_STORE])
    while d < last:
        if not have[d - D_STORE]:
            d += 1
            continue
        b = d
        while b < last and have[b - D_STORE]:
            b += 1
        cuts = [d] + _jumps(t, d, b) + [b]
        for k in range(len(cuts) - 1):
            if k:
                c = cuts[k]
                before, after = t[c - 1 - D_STORE], t[c - D_STORE]
                off = lambda v: max(0 - v, v - 255, 0)
                items.append(("holda",) if off(before) < off(after) else ("hold",))
            for (vd, vx) in _fit_run(t, cuts[k], cuts[k + 1]):
                items.append(("v", vd, vx))
        if b < last:
            items.append(("gap",))
        d = b
    return items


def encode_chain(items):
    out = bytearray()
    for it in items:
        if it[0] == "v":
            _, d, xs = it
            out += bytes((((d - D_STORE) & 0x7F) | ((xs >> 8) << 7), xs & 0xFF))
        else:
            out += bytes([{"gap": GAP, "hold": HOLD, "holda": HOLDA}[it[0]]] * 2)
    out += bytes([END, END])
    return bytes(out)


def encode_picture(left, right):
    """Chains for both edges (spans half-open: left = first pixel, right = one past)."""
    global TOL, FAR
    keep = TOL
    try:
        for TOL, FAR in TOLS:
            out = encode_chain(fit_chain(left)) + encode_chain(fit_chain(right))
            if len(out) <= PIC_MAX:
                break
        cut = D_STORE + 2
        while len(out) > PIC_MAX + HARD_OVER and cut < 40:
            l2, r2 = left.copy(), right.copy()
            l2[:cut - D_STORE] = np.nan
            r2[:cut - D_STORE] = np.nan
            out = encode_chain(fit_chain(l2)) + encode_chain(fit_chain(r2))
            cut += 2
    finally:
        TOL, FAR = keep, 0
    return out


def exact_x(course, s, theta, a_world):
    """What render_spans would ideally give: the true spans as 16-bit xo (none: NONE_L, NONE_R)."""
    l, r = exact_spans(course, s, theta, a_world)
    out = []
    for arr, none in ((l, 0xFFFF), (r, 0)):
        v = np.where(np.isnan(arr), none, np.clip(np.round(np.nan_to_num(arr)) + XO_OFF, 1, 0xFFFE))
        out.append(v.astype(int))
    return out
