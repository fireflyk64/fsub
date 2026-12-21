#!/usr/bin/env python3
"""The screen-space numbers of the things on the road, for the NES picture
(-> build/object_tabs.inc, included by src/objects.s).

The Game Boy's tables (fsub2/tools/gen_data.py rival_tables, the sizes in src/objects.asm's
PlaceObjects) made again for this screen: a ground line is a pair of scanlines, line d shows
depth H / d with H = 13312 (16640 there), so the Game Boy's line is 1.25 of ours and a
threshold "from line n down" there is "from line n / 1.25 down" here, to the nearest; x is 1.6 times
the Game Boy's about the middle of the screen.  What is not of the screen (the angle tables,
where across the road a lane is) is the Game Boy's own, number for number.

    python3 tools/gen_objects.py [OUT.inc]
The functions are also the model that tools/check_objdraw.py checks the ROM against.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nesroad as R  # noqa: E402

H = R.H                         # 13312
D_TOP, D_END, CAR_D = R.D_TOP, R.D_END, R.CAR_D
GROUND_Y = 88
GB_LINE = 1.25                  # the Game Boy's ground line / ours
GB_X = 1.6                      # our x / the Game Boy's, about the middle
STEP_RAD = R.STEP_RAD
A_SCALE = R.A_SCALE
RIV_HALF = 52                   # the road's half width in wA's units (84 * 64 / 104)
RIV_NEAR_Z = 180                # nearest depth anything on the road is drawn at
CAR_Z = 208
GAP_FROM, GAP_LEN = 96, 374     # (fsub2/tools/gen_data.py)


def gb_line(n):
    """The Game Boy's "from ground line n down", in our lines (the nearest)."""
    return int(math.floor(n / GB_LINE + 0.5))


# --- where a depth shows, where a lane is (rival_tables, H = 13312) ------------------------
DNEAR = [min(int(round(H / (RIV_NEAR_Z + i))), 255) for i in range(256)]
DFAR = [min(int(round(H / max(8 * i + 4, 1))), 255) for i in range(256)]
RFRAC = [min(max(int(round((i - 64 + RIV_HALF) * 256 / (2 * RIV_HALF))), 0), 255) for i in range(128)]
RSIN = [min(int(round(abs(math.sin((i / 4.0 - 32) * STEP_RAD)) * 128 / A_SCALE)), 255) for i in range(256)]
COS = [min(int(round(math.cos((i / 4.0 - 32) * STEP_RAD) * 256)), 255) for i in range(256)]

# --- sizes by ground line (PlaceObjects; the Game Boy's lines in brackets) -----------------
RIV_D_MIN = gb_line(10)         # 8: furthest line anything is drawn on
RIV_D16 = int(68 / GB_LINE)     # 54: from here down a thing is placed afresh every picture
                                # (rounded down: a thing this near moves lines a picture)
OBJ_D3 = gb_line(64)            # 51: the near patch (24 scanlines deep)
OBJ_D2 = gb_line(36)            # 29: the middle one (18)
OBJ_D1 = gb_line(16)            # 13: the far one (12); further off, nothing
BAR_D = [gb_line(n) for n in (62, 46, 31, 16)]      # 50, 37, 25, 13: 48, 36, 24, 12 wide; else 6

# A patch is a row of 8-pixel pieces.  The Game Boy tiles 2, 4 and 5 of them side by side
# (16, 32, 40 px wide: 25.6, 51.2 and 64 here).  The machine shows 8 sprites on a scanline
# and the car is 3, so a row here is 4 pieces at most, spread evenly over the same width:
#   far     3 pieces side by side: 24 px
#   middle  4 pieces 15, 14, 15 apart (gaps of 7, 6, 7): 52 px
#   near    4 pieces 19, 18, 19 apart (gaps of 11, 10, 11): 64 px, the two outer ones the
#           middle size (18 deep; the Game Boy's taper)
# Each entry: the piece's middle from the patch's middle, the size (0, 1, 2 = 12, 18, 24 deep).
PATCH_ROWS = [
    [(-8, 0), (0, 0), (8, 0)],
    [(-22, 1), (-7, 1), (7, 1), (22, 1)],
    [(-28, 1), (-9, 2), (9, 2), (28, 1)],
]
# The bottom row of pixels of a thing on ground line d (its first scanline y0 = GROUND_Y +
# 2 (d - D_TOP)).  The Game Boy's patch is centred on the top of its line (its 8 rows are
# d - 4 .. d + 3): ours, 12, 18 or 24 deep, ends 5, 8, 11 below y0.  Its barrier stands on
# its line: ours on the pair's second scanline.
PATCH_DY = [5, 8, 11]
STAND_DY = 1
X_MIN, X_END = -12, 268         # a thing's middle further off the screen than this: not drawn
                                # (the Game Boy's -7 .. 167)
CAR_BOTTOM = GROUND_Y + 2 * (CAR_D - D_TOP) + 11    # 215: the car's (and its shadow's) last row


def line_y(d):
    return GROUND_Y + 2 * (d - D_TOP)


# --- the model: the ROM's sums, integer for integer -----------------------------------------
def trig_idx(phi):
    """An angle in steps, 8.8 signed -> its index in the quarter-step tables, or None if it
    is more than 32 steps off the view."""
    h = ((phi >> 8) + 32) & 255
    if h >= 64:
        return None
    return h * 4 + ((phi & 255) >> 6)


class Road:
    """The road ahead by chunk (PlaceRivals' start, MoreRoad), for one picture."""

    def __init__(self, s, theta, curve3):
        self.ro = (s >> 8) & 255
        self.chunk = (s >> 16) & 63
        self.curve3 = curve3
        self.phi = (-(theta >> 8)) & 0xFFFF
        self.z = CAR_Z
        self.seg_z = [CAR_Z]
        self.seg_phi = [self.phi]
        self.seg_c = [curve3[self.chunk]]
        self.seg_cos = []
        self.gone = False
        self.idx = self.sign = 0

    def more(self):
        k = len(self.seg_z) - 1
        c = self.seg_c[k]
        cs = c - 256 if c & 128 else c
        if k == 0 and self.ro:
            ln = 256 - self.ro
            turn = abs(cs) * ln
            if cs < 0:
                turn = -turn
        else:
            ln = 0
            turn = cs * 256
        turn &= 0xFFFF
        half = turn >> 1 | (turn & 0x8000)
        mid = (self.phi + half) & 0xFFFF
        i = trig_idx(mid)
        if i is None:
            self.gone = True
            return
        if k == 0:
            self.idx, self.sign = i, mid >> 8
        cos = COS[i]
        self.seg_cos.append(cos)
        e = (cos * ln) >> 8 if ln else cos
        self.z += e
        self.seg_z.append(self.z)
        self.phi = (self.phi + turn) & 0xFFFF
        self.seg_phi.append(self.phi)
        self.seg_c.append(self.curve3[(self.chunk + len(self.seg_c)) & 63])


def project(road, ahead, a):
    """Project: units ahead of the car along the lap (16 bits), a across (signed) -> its
    ground line, or None."""
    hi, lo = (ahead >> 8) & 255, ahead & 255
    if hi and hi >= 4:
        if hi != 255 or lo < 256 - (CAR_Z - RIV_NEAR_Z):
            return None
        d = DNEAR[(lo + CAR_Z - RIV_NEAR_Z) & 255]
    else:
        t = road.ro + lo
        k = hi + (t >> 8)
        t = lo if k == 0 else t & 255
        while k >= len(road.seg_z) - 1:
            if road.gone:
                return None
            road.more()
        z = road.seg_z[k] + ((road.seg_cos[k] * t) >> 8)
        if k == 0:
            e = ((RSIN[road.idx] * abs(a)) * 2 >> 8) & 255
            if ((road.sign ^ a) & 128) == 0:
                z -= e
            else:
                z += e
            z &= 0xFFFF
        if z >> 8 == 0:
            if z < RIV_NEAR_Z:
                return None
            d = DNEAR[z - RIV_NEAR_Z]
        elif z >> 8 >= 8:
            return None
        elif z - RIV_NEAR_Z < 256:
            d = DNEAR[z - RIV_NEAR_Z]
        else:
            d = DFAR[(z >> 3) & 255]
    if d < RIV_D_MIN or d >= D_END - 1:
        return None
    return d


def project_line(d, a, left, right):
    """ProjectLine: the x (+ 768) of a point a across the road on line d, from the road's two
    edges there (x + 768; none: $FFFF, 0), or None."""
    l, r = left[d], right[d]
    if l == 0xFFFF or r == 0 or r <= l:
        return None
    w = r - l
    if w >= 1024:
        return None
    x = l + ((RFRAC[(a + 64) & 127] * w) >> 8)
    if not 768 + X_MIN <= x < 768 + X_END:
        return None
    return x


GAP_WIDE, GAP_SIDE = 8, 26      # a gap's pad the road's whole width (OLD PORT's): three ramps,
SIDE_SIZE = (3, 3, 3, 4, 4)     # the side ones this far across, their size by the middle one's


def shapes(kind, d, x, left=None, right=None):
    """What PlaceObjects draws for a thing of this kind on line d at x (+ 768): a list of
    (shape's name, size, x of its middle on the screen, the scanline of its bottom row).
    left, right: the road's edges by line (project_line's), for a wide gap's side ramps."""
    x -= 768
    y0 = line_y(d)
    k = kind & 7
    if k in (3, 5, 6):
        size = next((i for i, n in enumerate(BAR_D) if d >= n), 4)
        if kind & 15 == 6 | GAP_WIDE:
            size = max(size, 1)             # (the middle one no wider than 32: eight sprites a line)
            out = [("RAMP", size, x, y0 + STAND_DY)]
            for a in (-GAP_SIDE, GAP_SIDE):
                xs = project_line(d, a, left, right)
                if xs is not None:
                    out.append(("RAMP", SIDE_SIZE[size], xs - 768, y0 + STAND_DY))
            return out
        return [("RAMP" if k != 5 else "BAR", size, x, y0 + STAND_DY)]
    if d >= OBJ_D3:
        row = 2
    elif d >= OBJ_D2:
        row = 1
    elif d >= OBJ_D1:
        row = 0
    else:
        return []
    name = {1: "DIRT", 2: "HEAL", 4: "PAD"}.get(k, "PAD")
    return [(name, size, x + dx, y0 + PATCH_DY[size]) for dx, size in PATCH_ROWS[row]]


def gap_lines(s, theta, chunk):
    """GapLines: the ground lines the gap is on (first, one past the last), or None.
    fsub2/tools/gen_data.py's gap_lines with this screen's lines."""
    if chunk is None or chunk == 255:
        return None
    if ((chunk - ((s >> 16) & 255) + 2) & 63) >= 8:
        return None
    t = (chunk * 256 + GAP_FROM - (s >> 8)) & 0x3FFF
    if t & 0x2000:
        t -= 0x4000
    if not -(GAP_LEN + CAR_Z - RIV_NEAR_Z) <= t < 896:
        return None
    i = trig_idx((theta >> 8) & 0xFFFF)
    if i is None:
        return None
    c = COS[i]
    zs = CAR_Z + ((t * c) >> 8)
    ze = zs + (((GAP_LEN // 2) * c) >> 7)

    def line(z):
        if z < RIV_NEAR_Z:
            return D_END
        if z - RIV_NEAR_Z < 256:
            return min(DNEAR[z - RIV_NEAR_Z], D_END)
        if z >= 2048:
            return D_TOP
        return max(DFAR[z >> 3], D_TOP)
    first, end = line(ze), line(zs)
    return (first, end) if end > first else None


def table(name, vals, per=16):
    out = [f"{name}:"]
    for i in range(0, len(vals), per):
        out.append("    .byte " + ", ".join(str(v & 255) for v in vals[i:i + per]))
    return out


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "build", "object_tabs.inc")
    lines = ["; made by tools/gen_objects.py: the things' screen-space numbers for the NES picture",
             f"RIV_D16 = {RIV_D16}",
             f"OBJ_D3 = {OBJ_D3}", f"OBJ_D2 = {OBJ_D2}", f"OBJ_D1 = {OBJ_D1}"]
    lines += [f"BAR_D{i} = {n}" for i, n in enumerate(BAR_D)]
    lines += [f"OBJ_STAND_DY = {STAND_DY}", f"OBJ_X_MIN = {768 + X_MIN}", f"OBJ_X_END = {768 + X_END}",
              f"CAR_BOTTOM = {CAR_BOTTOM}", f"OBJ_LINE_Y = {GROUND_Y - 2 * D_TOP}", ""]
    # Depth and sine tables are shared with the cars (rival_tabs.inc).
    lines += table("ObjRFrac", RFRAC) + table("ObjCos", COS)
    # a patch's rows: the first piece of each (far, middle, near), then per piece: x from the
    # middle (signed), the size (0..2), the rows its bottom is below the line's first scanline
    starts, n, rows = [], 0, []
    for row in PATCH_ROWS:
        starts.append(n)
        for dx, size in row:
            rows.append(f"    .byte {dx & 255}, {size}, {PATCH_DY[size]}")
            n += 3
    starts.append(n)
    lines += ["ObjRowAt:", "    .byte " + ", ".join(str(v) for v in starts), "ObjRows:"] + rows
    with open(out, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"gen_objects: {out}")


if __name__ == "__main__":
    main()
