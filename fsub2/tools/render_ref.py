#!/usr/bin/env python3
"""fsub2's road renderer in Python, integer for integer what fzero.asm's Render does (see
gen_render.py for the idea and the units).  Used to check the asm (render-test) and to look
at the result off the Game Boy.

  frame(bends, s_car, x_car, facing) -> per screen line 40..135: (SCX, SCY), and the spans

  bends   the 64 chunks' bend levels (wTrackBend)
  s_car   the car's distance along the race, 1/256 units (hPos + PLAYER_Z, 24 bits)
  x_car   across the road, 8.8 signed (hX)
  facing  where the car points off the road, 1/192 turn in 8.8, signed (wFacing)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from gen_render import (AFTER, DT, EXP, LOD1, LOD2, LOG, MAXV, NRM, SIN64, SM, TAN, UMAX, ZFAR,  # noqa: E402
                        ZNEAR, FULL_LINE, project)

BORDER = int(os.environ.get("BORDER", "0"))    # (as the build: make BORDER=1, and VANISH in gen_render)
PLAYER_Z = 191 if BORDER else 175
SHIFT = 8 if BORDER == 2 else 0     # (the ground 8 lines down the screen: gen_gfx.py)
GENTLE = int(os.environ.get("GENTLE", "0"))   # (experiment: bends this gentle or gentler in steps of 128 wherever they are)
TOP, BOTTOM = 48 + SHIFT, (127 if BORDER else 135) + SHIFT   # ground lines on screen (above: the far city; below: the status bar)


def s16(v):
    v &= 0xFFFF
    return v - 65536 if v & 0x8000 else v


def level(bends, sub):
    """Bend of 64-unit sub-segment `sub` (its chunk's), -16..16: angle units / 256 a step."""
    return (bends[(sub >> 2) & 63] & 127) - 32


FAR_STEPS, FAR_TURN, FAR_LOOK = 3, 32, 3     # render.asm FarOn (R_FAR_STEPS, R_FAR_TURN; chunks looked at)
FAR_ON = int(os.environ.get("FARON", "1"))    # (as the build: make FARON=0 for the old way)


def vec(table, ang):
    """(sin, cos) entries for angle ang (16-bit): the table's x and z."""
    i = ((ang + 32) & 0xFFFF) >> 6
    return table[i], table[i + 256]


def mul_t(t4, v):
    """t4 (0..255: a quarter-unit distance) x a SIN64 entry -> 13.3 (the step over t4/4 units)."""
    return (t4 * v) >> 8


def walk(bends, s_car, x_car, facing, maxv=MAXV):
    """The course near and ahead of the car, in camera space: [(u, z, angle)], and whether the
    last heading runs on to the horizon.  maxv: vertices at most (render.asm stops sooner when
    a picture is running out of time: TimeForVertex)."""
    f = s16(facing)
    theta = f + ((f * 85) >> 8)                 # 1/192 turn 8.8 -> 1/65536 turn (x 4/3)
    phi_car = (-theta) & 0xFFFF
    s_int = s_car >> 8
    sub = s_int >> 6
    t4 = ((s_car >> 6) & 255)                   # quarter units into the sub-segment
    L = level(bends, sub)
    phi = (phi_car - L * t4) & 0xFFFF           # (L * 256 a step of 64: L a unit, 4 a t4... )
    # the centre line under the car, the camera PLAYER_Z behind the car along its view
    x = s16(x_car)
    sn, cs = vec(SIN64, phi_car)                # 512 sin, 512 cos
    xt = lambda t: (-1 if t < 0 else 1) * ((x * (abs(t) >> 2)) >> 12)    # x (8.8) t / 512, 13.3
    cu = -xt(cs)
    cz = PLAYER_Z * 8 + xt(sn)
    # back to the start of the sub-segment: the chord's middle heading
    mid = (phi + L * t4 // 2) & 0xFFFF
    sn, cs = vec(SIN64, mid)
    pu = cu - mul_t(t4, sn)
    pz = cz - mul_t(t4, cs)
    # and one more back
    Lp = level(bends, sub - 1)
    sn, cs = vec(SIN64, (phi - Lp * 128) & 0xFFFF)
    pu, pz = pu - sn, pz - cs
    phi = (phi - Lp * 256) & 0xFFFF
    k = (sub - 1) & 255
    verts = [(pu, pz, phi)]
    pre = 1
    while True:
        L = level(bends, k)
        step = 1                                # inside a corner, far off: 128 units or a chunk
        if not L:
            step = 1 if k & 3 else 4            # (a straight: a chunk at a time)
        elif 0 <= pz < 32768:
            if ((pz >> 8) >= (LOD1 * 8) >> 8 or abs(L) <= GENTLE) and not k & 1:
                step = 2
                if (pz >> 8) >= (LOD2 * 8) >> 8 and not k & 3:
                    step = 4
        sn, cs = vec(SIN64, (phi + L * 128 * step) & 0xFFFF)
        pu, pz = pu + sn * step, pz + cs * step
        phi = (phi + L * 256 * step) & 0xFFFF
        k = (k + step) & 255
        nxt = level(bends, k)
        far = pz > ZFAR * 8 or abs(pu) > UMAX * 8
        if L or nxt or len(verts) < 2 or far:
            verts.append((pu, pz, phi))
            if pre == len(verts) - 1 and runs_on(verts):
                pre += 1
        if far or len(verts) >= MAXV:
            break
        if len(verts) < 5 and min(e[1] for e in edges(verts[-1])) < ZNEAR * 8:      # (R_INFRONT)
            continue                            # (an edge point still behind the near plane: the
        if len(verts) >= maxv or len(verts) >= pre + AFTER:     # road cannot end there)
            break
    if not far and FAR_ON and (not can_vanish(verts[-1]) or any(level(bends, (k + 4 * i) & 255) for i in range(FAR_LOOK))):
        # (render.asm FarOn: a road that stops short of the distance goes on to one more vertex,
        # a point of the course further on, reached in the biggest steps there are (to an even
        # sub-segment, to a chunk, then chunks) and with no vertices on the way: at most
        # FAR_STEPS steps, turning no more than FAR_TURN in all.  So the far road is roughly
        # where the course goes, and not straight on from where the walk stopped; that used to
        # swing every time a vertex came into the walk's reach.  Not needed where the course is
        # straight for FAR_LOOK chunks and the road can run to its vanishing point.)
        turned = 0
        for _ in range(FAR_STEPS):
            L = level(bends, k)
            step = 1 if k & 1 else 2 if k & 2 else 4
            while abs(turned + L * step) > FAR_TURN:      # (no further round than FAR_TURN: a
                step >>= 1                                # smaller step, or none)
            if not step:
                break
            sn, cs = vec(SIN64, (phi + L * 128 * step) & 0xFFFF)
            pu, pz = pu + sn * step, pz + cs * step
            phi = (phi + L * 256 * step) & 0xFFFF
            k = (k + step) & 255
            turned += L * step
            if pz > ZFAR * 8 or abs(pu) > UMAX * 8:
                break
        verts.append((pu, pz, phi))         # (never part of the run-away prefix: drawn as a quad)
    elif not far and not FAR_ON and not can_vanish(verts[-1]):
        sn, cs = vec(SIN64, phi)
        pu, pz = pu + sn * 8, pz + cs * 8
        verts.append((pu, pz, phi))
    return verts, pre


def can_vanish(v):
    """The road can run on from vertex v to a vanishing point: v in front, its heading within
    the tangent table (70 or 87 degrees of the view)."""
    return v[1] >= ZNEAR * 8 and TAN[((v[2] + 32) & 0xFFFF) >> 6] != -32768


def runs_on(verts):
    """Does the last vertex carry on a road that only runs away?  Both its edge points in
    front, each higher up the screen than the last vertex's (or that one behind)."""
    zn = ZNEAR * 8
    if len(verts) == 1:
        return True
    for side in (0, 1):
        p, q = edges(verts[-1])[side], edges(verts[-2])[side]
        if p[1] < zn:                           # behind: still the road's start, if the last
            if q[1] >= zn:                      # was behind too
                return False
            continue
        if q[1] >= zn and not project(*p)[1] < project(*q)[1]:
            return False
    return True


def edges(v):
    """A vertex's left and right road edge points."""
    u, z, a = v
    sn, cs = vec(NRM, a)
    return (u - cs, z + sn), (u + cs, z - sn)


def clip(a, b):
    """The point where a (behind: z < ZNEAR) to b (in front) crosses z = ZNEAR."""
    zn = ZNEAR * 8
    t = exp2(log2v(zn - a[1]) - log2v(b[1] - a[1]) + 2048)
    t = min(t, 255)
    return (a[0] + (((b[0] - a[0]) * t) >> 8), zn)


class Spans:
    def __init__(self):
        self.L = [255] * 144                    # (no road on a line: left > right)
        self.R = [0] * 144
        self.T = [0] * 144
        self.q = 0
        self.mode = 0                           # 0 quads and tags; 1 left x, 2 right x

    def visit(self, y, c):
        if self.mode == 1:
            self.L[y] = min(self.L[y], c)
            return
        if self.mode == 2:
            self.R[y] = max(self.R[y], c)
            return
        t = self.T[y]
        if t == 0:
            self.L[y] = self.R[y] = c
            self.T[y] = self.q
        elif t == self.q or t == self.q - 1:
            if c < self.L[y]:
                self.L[y] = c
            if c > self.R[y]:
                self.R[y] = c
            self.T[y] = self.q
        # else: a stretch of road further on, beside a nearer one: not drawn

    def edge(self, p0, p1, chord=False):
        """Walk one screen edge (x 13.3, y 8.8), visiting each line it crosses."""
        (x0, y0), (x1, y1) = (p0, p1) if p0[1] <= p1[1] else (p1, p0)
        first = (y0 + 255) >> 8
        last = min(y1 >> 8, BOTTOM)
        if first > last:
            return
        dy = y1 - y0
        code = lambda c: 0 if c < 0 else 160 if c > 160 else c
        if dy < 512:                            # under two lines: they take both ends' x
            if chord:
                return                          # (a quad's end: the next quad's sides have it)
            for x in (x0, x1):
                for y in range(max(first, TOP), last + 1):
                    self.visit(y, code(x >> 3))
            return
        ly = log2v(dy)
        dx = x1 - x0
        neg = dx < 0
        ls = -32768 if dx == 0 else log2v(abs(dx)) - ly
        frac = (-y0) & 255
        near = lambda x: (((x + 704) & 0xFFFF) >> 8) < 15
        if near(x0) and near(x1):
            v = exp2(ls + 3072)
            slope = 32767 if v > 32767 else v
            off = exp2(log2v(frac) + ls + 1024) & 0xFFFF if frac else 0
            if neg:
                slope, off = -slope, -off
            X = ((x0 + 768) * 16 + off) & 0xFFFF
            y = first
            if y < TOP:
                X = (X + slope) & 0xFFFF
                y = TOP
            for y in range(y, last + 1):
                c = 160 if X >= 32768 else max(0, (X >> 7) - 96)
                if self.mode == 1:
                    self.L[y] = c                   # (RamWrite: just stored)
                elif self.mode == 2:
                    self.R[y] = c
                else:
                    self.visit(y, c)
                X = (X + slope) & 0xFFFF
            return
        slope = exp2(ls + 3328)
        off = exp2(log2v(frac) + ls + 1280) if frac else 0
        if neg:
            slope, off = -slope, -off
        X = x0 * 32 + off
        for y in range(first, last + 1):
            if y >= TOP:
                self.visit(y, code(X >> 8))
            X += slope


def log2v(v):
    e = 15
    while v < 32768:
        v <<= 1
        e -= 1
    return e * 256 + LOG[(v >> 8) - 128]


def exp2(L):
    e, f = L >> 8, L & 255
    if e < 0:
        return 0
    if e <= 15:
        return EXP[f] >> (15 - e)
    if e - 15 >= 9:
        return 0xFFFFFF
    return EXP[f] << (e - 15)


def spans(bends, s_car, x_car, facing, maxv=MAXV):
    verts, pre = walk(bends, s_car, x_car, facing, maxv)
    pts = [edges(v) for v in verts]
    zn = ZNEAR * 8
    sp = Spans()

    def scr(p):
        return project(p[0], p[1])

    def walk_cam(a, b, chord=False):
        if a[1] < zn and b[1] < zn:
            return
        if a[1] < zn:
            a = clip(a, b)
        elif b[1] < zn:
            b = clip(b, a)
        sp.edge(scr(a), scr(b), chord)

    vx = TAN[((verts[-1][2] + 32) & 0xFFFF) >> 6]
    vanish = vx != -32768 and verts[-1][1] >= zn
    vp = (vx, (39 + SHIFT) * 256)

    def to_vp(e):
        if vanish and e[1] >= zn:
            sp.edge(scr(e), vp)

    n = len(pts)
    sp.pre = pre
    if pre >= 2:                                # that part: each edge's x, line by line
        for side in (0, 1):
            sp.mode = 1 + side
            for i in range(pre - 1):
                walk_cam(pts[i][side], pts[i + 1][side])
            if pre == n:
                to_vp(pts[-1][side])
        if pre == n:
            return sp, verts
        last = pts[pre - 1]                     # its lines are quad 1's: from the higher of
        ys = [scr(p)[1] for p in last if p[1] >= zn]    # its last points down (one behind the
        top = (min(ys) + 255) >> 8 if ys else BOTTOM + 1  # camera is below the screen)
        for y in range(TOP, BOTTOM + 1):
            sp.T[y] = 1 if y >= top else 0
    sp.mode = 0
    start = max(pre - 1, 0)
    sp.q = 2
    for i in range(start, n - 1):
        (l0, r0), (l1, r1) = pts[i], pts[i + 1]
        walk_cam(l0, l1)
        walk_cam(r0, r1)
        walk_cam(l1, r1, chord=True)
        sp.q += 1
    for e in pts[-1]:
        to_vp(e)
    return sp, verts
    sp.q = 1
    for i in range(len(pts) - 1):
        sp.q = i + 2
        (l0, r0), (l1, r1) = pts[i], pts[i + 1]
        walk_cam(l0, l1)
        walk_cam(r0, r1)
        walk_cam(l1, r1, chord=True)
    sp.q = len(pts) + 1
    for e in pts[-1]:
        to_vp(e)
    return sp, verts


def finalize(sp, tables):
    """(SCX, SCY) for each ground line 40..135."""
    wline, wleft, wright, offline, offscx, ownw = tables
    out = {}
    for y in range(TOP, BOTTOM + 1):
        if sp.L[y] > sp.R[y]:
            d = y - 39 - SHIFT
            out[y] = (offscx[d - 1], (offline[d - 1] - y) & 255)
            continue
        L, R = sp.L[y], sp.R[y]
        if L == 0 and R == 160:
            out[y] = (0, (FULL_LINE - y) & 255)
        elif L > 0 and R < 160:
            w = R - L
            out[y] = ((wleft[w] - L) & 255, (wline[w] - y) & 255)
        elif L > 0:                             # only the left edge on screen: the line's own
            w = max(168 - L, ownw[y])           # depth's road if it is wide enough
            out[y] = ((wleft[w] - L) & 255, (wline[w] - y) & 255)
        else:                                   # only the right edge
            w = max(R + 8, ownw[y])
            out[y] = ((wright[w] - R) & 255, (wline[w] - y) & 255)
    return out


def load_tables(build):
    rd = lambda n: open(os.path.join(build, n), "rb").read()
    return (list(rd("r_wline.bin")), list(rd("r_wleft.bin")), list(rd("r_wright.bin")),
            list(rd("r_offline.bin")), list(rd("r_offscx.bin")), list(rd("r_ownw.bin")))
