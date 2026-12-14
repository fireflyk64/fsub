"""Road pictures for the NES: the numbers, the tables and the integer reference renderer.

The Game Boy's method (fsub2/tools/road.py) on a coarser grid, because the cartridge has 1 MB
where the Color's has 8: a picture every S_STEP = 64 units along the lap (16 there) and every
CELL_STEPS heading steps (2 there).  What stands between a stored picture and the frame's
view is larger, so the three moves are made exactly, in the picture's own frame:

  forward   the camera moves ahead along the picture's axis (lines spread, x scales about the
            centre): a table for the line, one multiply for x
  slide     the camera moves sideways along the picture's across-axis: x moves in proportion
            to the line (two multiplies)
  turn      the view turns about the camera by the heading left over inside the cell: a table
            by x for the move in x and the stretch in y
  walk      a fixed-point line walk between vertices gives one x for each line

All three are maps of the ground plane, so straight edges stay straight: what is lost is the
tables' rounding.  frame_params(), vertex(), walk() are the 6502's code, integer for integer.

The screen: 256 wide.  A ground line here is a PAIR of scanlines (the scroll is set every
second scanline; the second shows the next row of the ground's picture, as on the original
Game Boy).  Line d shows depth z = H / d;  a point u across, z ahead: x = 128 + 256 u / z
= 128 + u d / 52.  The Game Boy's line 1.25 d, its x times 1.6: the same view.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "fsub2", "tools"))
os.environ.pop("DMG", None)
import common as gb  # noqa: E402  (the course's geometry, the tracks)

H = 13312.0             # d = H / z, d in pairs of scanlines
PX = 52.0               # x = 128 + u * d / PX
CX = 128
D_TOP = 6               # first ground line on screen ...
D_END = 70              # ... and one past the last: 64 lines, 128 scanlines
CAR_D = 64              # the car's line
CAR_Z = H / CAR_D       # 208, as the Game Boy's
ROAD_HALF = gb.ROAD_HALF
LAP = gb.LAP
STEP_RAD = gb.STEP_RAD
A_SCALE = gb.A_SCALE    # the car's offset is kept as on the Game Boy: shift = a * d / 32 px here

S_STEP = int(os.environ.get("S_STEP", "64"))
N_S = LAP // S_STEP
CELL_STEPS = int(os.environ.get("CELL_STEPS", "6"))
SUBS = 8 * CELL_STEPS   # sub-rotations in a cell: an eighth of a step each
THETA_MAX = gb.THETA_MAX
# the car's heading against the road where the picture is: its cone, and the road's turn
# between the picture and the car (a 90 degree chunk turns 3/16 step a unit)
CONE = THETA_MAX + (3 * S_STEP + 15) // 16
CELLS = 2 * ((CONE + CELL_STEPS - 1) // CELL_STEPS) + (1 if CELL_STEPS % 2 == 0 else 0)
CELL_BIAS = CELLS * CELL_STEPS // 2     # theta + CELL_BIAS steps: cell = that / CELL_STEPS
FWD_BIAS = 8            # a picture's camera stands this far behind where the frame's can be
FWD_LEVELS = 2 * (S_STEP + 2 * FWD_BIAS)        # half units

D_STORE = 5             # the first line a picture has ...
D_LAST = 72             # ... and the last (the chains end at D_LAST + 1)
XS_OFF = 384            # stored x: xs = (x + XS_OFF) / 2, 0..511
XO_OFF = 768            # run-time x: xo = x + XO_OFF; on screen <=> high byte 3
END, GAP, HOLD, HOLDA = 0x7F, 0x7E, 0x7D, 0x7C
NONE_L, NONE_R = 0xFFFF, 0
YQ = 8                  # y is kept in eighths of a line
YSH = 3
Y_MAX = YQ * 140
FWD_N = D_LAST + 2 - D_STORE        # lines a picture has (the last is only a chain's end)


# ----------------------------------------------------------------------------------------
# Tables
# ----------------------------------------------------------------------------------------
def fwd_tables():
    """By ti (the camera moved ti / 2 units ahead) and the stored line d - D_STORE:
    FWDY the line * 8 after it;  FWDG g * 256, where x moves (x - 128) * g out from the centre."""
    fy, fg = [], []
    for ti in range(FWD_LEVELS):
        t = ti * 0.5
        ry, rg = [], []
        for dm in range(FWD_N):
            d = dm + D_STORE
            s = max(1 - t * d / H, 0.5)
            d1 = d / s
            ry.append(min(int(math.floor(YQ * d1 + 0.5)), Y_MAX))
            rg.append(min(int(math.floor((1 / s - 1) * 256 + 0.5)), 255))
        fy.append(ry)
        fg.append(rg)
    return fy, fg


FWDY, FWDG = fwd_tables()


def sub_delta(j):
    """Radians the view is turned right of the cell's centre in sub-step j."""
    return ((j + 0.5) / SUBS * 2 - 1) * (CELL_STEPS / 2) * STEP_RAD


C_RANGE = 31            # (more only far off the screen: 32 rows of ADJM are half a bank)
# A vertex's x in half pixels, xh = 2 xo = 4 xs + XH_BASE.  Until the turn's move is added it
# is kept 128 less (the turn's table is stored + 128), and the tables go by
# idx = (xh - 128 - 512) >> 3, 0..255: x = -446 .. 574
XH_BASE = 2 * (XO_OFF - XS_OFF)
ROT_X0 = (512 + 128 - 2 * XO_OFF) / 2.0


def rot_tables():
    """ROTD[j][idx]: half pixels the turn moves x, + 128;  ROTC[j / 2][idx]: c, the stretch of
    y in 256ths, as sign (bit 7) and size;  ADJM[|c|][line]: eighths of a line that is."""
    rotd, rotc = [], []
    for j in range(SUBS):
        dl = sub_delta(j)
        row = []
        for i in range(256):
            x = ROT_X0 + 4 * i + 2
            b = math.atan((x - CX) / 256.0)
            x2 = CX + 256 * math.tan(min(max(b - dl, -1.5), 1.5))
            row.append(min(max(int(round(2 * (x2 - x))), -128), 127) + 128)
        rotd.append(row)
    for j in range(SUBS // 2):
        dl = 0.5 * (sub_delta(2 * j) + sub_delta(2 * j + 1))
        row = []
        for i in range(256):
            b = math.atan((ROT_X0 + 4 * i + 2 - CX) / 256.0)
            g = math.cos(b) / math.cos(b - dl) - 1
            c = min(max(int(round(g * 256)), -C_RANGE), C_RANGE)
            row.append(abs(c) | (0x80 if c < 0 else 0))
        rotc.append(row)
    adjm = [[int(math.floor(YQ * n * c / 256.0 + 0.5)) for n in range(128)] for c in range(C_RANGE + 1)]
    return rotd, rotc, adjm


ROTD, ROTC, ADJM = rot_tables()


def car_tables():
    """By angle in quarter steps (0..255: 0 to 64 steps): cos * 256 (255 at most),
    sin * A_SCALE * 256."""
    cos, sina = [], []
    for i in range(256):
        th = i / 4.0 * STEP_RAD
        cos.append(max(min(int(round(math.cos(th) * 256)), 255), 0))
        sina.append(min(int(round(math.sin(th) * A_SCALE * 256)), 255))
    return cos, sina


COS, SINA = car_tables()
RECIP = [0xFFFF] + [min(65535, int(round((1 << 18) / n))) for n in range(1, 256)]
T_MAX = CELLS * CELL_STEPS * 256 - 1


# ----------------------------------------------------------------------------------------
# The run-time renderer, integer for integer
# ----------------------------------------------------------------------------------------
def s16(v):
    v &= 0xFFFF
    return v - 65536 if v & 0x8000 else v


def frame_params(S, A, THETA, L3):
    """From the car's state (wS 16.8, wA 8.8 signed, wTheta 8.8 signed, 3 x the chunk's bend
    level): which picture, and the numbers for the moves.  (Signed numbers are worked on as
    a size and a sign, as the 6502 does.)"""
    eps = (S >> 4) & (16 * S_STEP - 1)          # past the picture's position, 1/16 units
    mag = (abs(L3) * eps) >> 4                  # the road's turn over that, steps 8.8
    bend = mag if L3 >= 0 else -mag
    half = (mag >> 1) if L3 >= 0 else -(mag >> 1)
    t = THETA + bend + CELL_BIAS * 256          # heading against the road at the picture
    t = min(max(t, 0), T_MAX)
    cell = (t >> 8) // CELL_STEPS
    rem = t - cell * CELL_STEPS * 256
    sub = rem >> 5
    delta = rem - CELL_STEPS * 128              # from the cell's centre, steps 8.8
    ang = (cell * CELL_STEPS + CELL_STEPS // 2 - CELL_BIAS) * 256 - half    # axis against the chord
    aa = min(abs(ang) + 32, 0x3FFF)
    i, r = aa >> 6, (aa & 63) - 32              # quarter steps, and what is left over (1/256 step)
    p = eps * COS[i] + eps                      # along the axis, 1/4096 units (COS is of 255)
    # the car's own offset turned by delta has a part along the axis
    q = ((abs(A) >> 7) * (abs(delta) >> 2)) >> 11
    if (A < 0) != (delta < 0):
        q = -q
    ti = min(max((p >> 11) - q + 2 * FWD_BIAS, 0), FWD_LEVELS - 1)
    lat = (eps * SINA[i]) >> 4
    c = (((p >> 8) * abs(r)) * 5) >> 12
    lat = lat + c if r >= 0 else lat - c
    if ang < 0:
        lat = -lat
    c = (67 * abs(delta)) >> 4
    a2 = A - lat - (c if delta >= 0 else -c)
    a2 = min(max(a2, -0x7FFF), 0x7FFF)
    # the turn is made to an eighth of a step (a pixel): what is left over, to half a pixel
    r5 = rem & 31
    return dict(si=(S >> 8) // S_STEP, cell=cell, sub=sub, ti=ti, ka=abs(a2) >> 4, neg=a2 < 0,
                xadj=1 if r5 < 8 else (-1 if r5 >= 24 else 0))


def chain_items(pic):
    """The picture's two chains as items: ('v', d - D_STORE, xs) or a marker code."""
    out = []
    pos = 0
    ends = 0
    while ends < 2:
        b = pic[pos]
        low = b & 0x7F
        if low >= HOLDA:
            ends += low == END
            out.append(low)
            pos += 2
            continue
        out.append(("v", low, ((b & 0x80) << 1) | pic[pos + 1]))
        pos += 2
    return out


def vertex(dm, xs, p):
    """One stored vertex -> (y in eighths of a line, x in half pixels + 2 * XO_OFF) as drawn
    this frame (p: frame_params)."""
    ti, j = p["ti"], p["sub"]
    y = FWDY[ti][dm]                                    # forward ...
    line = min(y >> 3, 127)
    m = xs - 256 if xs >= 256 else min(256 - xs, 255)
    e = (m * (256 + FWDG[ti][dm])) >> 6
    base = XH_BASE + 1024 - 128 + p["xadj"]
    xh = base + e if xs >= 256 else base - e
    sh = (p["ka"] * min(y >> 2, 255)) >> 9              # ... slid ...
    xh = xh + sh if p["neg"] else xh - sh
    idx = min(max((xh - 512) >> 3, 0), 255)             # ... and turned
    xh += ROTD[j][idx]
    c = ROTC[j >> 1][idx]
    y = y - ADJM[c & 0x7F][line] if c & 0x80 else y + ADJM[c][line]
    return y, xh & 0xFFFF


def walk(xa, ya, xb, yb, n0, n1):
    """The line walk.  An edge from (ya, xa) to (yb, xb), y in eighths of a line, x in half
    pixels: its x in pixels on lines n0 .. n1-1 (n0 >= ya / 8, yb > ya)."""
    dd = yb - ya
    dx = xb - xa
    k = 0
    while dd >= 256:
        dd >>= 1
        k += 1
    slope = min((abs(dx) * RECIP[dd]) >> (8 + k), 0xFFFF)   # 1/256 px a line (RECIP is 2^18 / dd)
    o = YQ * n0 - ya
    x = (xa << 7) + 128
    if dx < 0:
        slope = -slope
    while o >= 8:
        x += slope
        o -= 8
    acc = (abs(slope) * (o << 5)) >> 8
    x = x + acc if dx >= 0 else x - acc
    out = []
    for _ in range(n1 - n0):
        out.append((x >> 8) & 0xFFFF)
        x += slope
    return out


def seg_values(x0, x1, dd):
    """walk() between two vertices on whole lines dd apart, x in pixels + XO_OFF (what the
    encoder fits with)."""
    return walk(2 * x0, 0, 2 * x1, YQ * dd, 0, dd)


MAX_SEG = 50


def draw_chain(items, pos, p, none_val):
    """Run one chain from items[pos:].  Returns (16-bit x by line 0..127, next pos)."""
    out = [none_val] * 128
    ncur, ycur, xcur, mode = D_TOP, 0, 0, "none"

    def fill(to, v):
        for n in range(ncur, min(to, D_END)):
            out[n] = v

    while True:
        it = items[pos]
        pos += 1
        if it == END:
            fill(D_END, none_val if mode == "none" else (xcur + 1) >> 1)
            return out, pos
        if it == GAP:
            mode = "none"
            continue
        if it == HOLD:
            mode = "hold"
            continue
        if it == HOLDA:
            mode = "holda"
            continue
        y, xh = vertex(it[1], it[2], p)
        nb = (y + YQ - 1) >> YSH             # first line at or below the vertex
        if mode == "holda":
            xcur, mode = xh, "road"
            continue
        if mode == "hold":
            fill(nb, (xcur + 1) >> 1)
            ncur = max(nb, D_TOP)            # (may step back up: later lines are redrawn)
        elif nb > ncur:
            if mode == "none":
                fill(nb, none_val)
            elif ncur < D_END:
                if y > ycur:
                    vals = walk(xcur, ycur, xh, y, ncur, min(nb, D_END))
                    for i, v in enumerate(vals):
                        out[ncur + i] = v
                else:
                    fill(nb, (xcur + 1) >> 1)
            ncur = nb
        xcur, ycur, mode = xh, y, "road"


def render_spans(pic, p):
    """Left and right 16-bit x (xo = x + XO_OFF) by line 0..127 for a picture (p: frame_params)."""
    items = chain_items(pic)
    left, pos = draw_chain(items, 0, p, NONE_L)
    right, pos = draw_chain(items, pos, p, NONE_R)
    return left, right
