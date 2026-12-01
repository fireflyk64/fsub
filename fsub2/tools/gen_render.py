#!/usr/bin/env python3
"""fsub2's road: the tables the renderer (fzero.asm Render) works from, and the extra lines of
the picture it needs.  tools/render_ref.py is the same renderer in Python, line for line.

The idea.  The picture in VRAM already holds a road of every width: narrow at the horizon,
wide at the bottom (gen_gfx.py).  Each screen line may show ANY line of it, by writing SCY as
well as SCX in HBlank.  So each frame the course's true 2D shape is projected from a camera
behind the car, the road's left and right edge are found on every screen line, and that line
shows the picture's line whose road is that wide (SCY), slid to where the road is (SCX).  A
corner shows at its true angle: a 90-degree bend runs off across the screen.

Units and fixed point (the asm's):
  angle    16 bits a turn (0..65535); tables are indexed by its top 10 bits
  position camera space, 13.3: u across (right +), z ahead; 1/8 unit
  screen   x 13.3 pixels, y 8.8 lines (line = 39 + d, d = 16640 / z: gen_gfx.py's ground)

The picture's lines (all drawn from the $8800 tile block, so LCDC no longer changes at line
64: it changes once, at the horizon):
  40..143   gen_gfx.py's ground, d = 1..104 (lines 64.. as drawn; 40..63 are the $8000 block's
            and are not used: they are copied below)
  144..167  ground d = 1..24 again, from the $8800 block with copies of the $8000 block's tiles
            in VRAM bank 1 (the map's attributes point at them)
  168..175  road from edge to edge (a road running across the whole screen)

usage: gen_render.py BUILDDIR   (after gen_gfx.py)
"""
import math
import os
import re
import sys

HORIZON = 40                    # the picture's (gen_gfx.py); on the screen it may be lower:
SHIFT = 8 if os.environ.get("BORDER", "0") == "2" else 0     # (make BORDER=2: gen_gfx.py SHIFT)
TOP_Y = HORIZON + SHIFT - 1     # the screen line above the ground's first (d = 0)
CX = 128                        # the picture's road centre (gen_gfx.py)
ROAD = 84                       # road half width (gen_gfx.py ROAD)
DEPTH = 16640                   # z(d) = DEPTH / d
ZNEAR = 164                     # nearer than this is not drawn (d 101.5: under the status bar)
ZFAR = 1700                     # the course is walked no further than this (then its last
                                # heading runs on to the horizon)
UMAX = 3500                     # ...nor further across
DUP_LINE = 144                  # where ground d = 1..24 is drawn again (8800 tiles)
DUP_D = 24
FULL_LINE = 168
CITY_LINE = 176                 # the ground with no road on it, d = 1..CITY_D (map rows 22..28)
CITY_D = 56
GROUND_TOP = HORIZON + DUP_D    # 64: the first original ground line still used


def sin_table(scale):
    """(1024 + 256) entries: scale * sin of i / 1024 of a turn (cos: 256 on), 16-bit."""
    return [int(round(scale * math.sin(2 * math.pi * i / 1024))) for i in range(1280)]


SIN64 = sin_table(512)          # a 64-unit step, 13.3
NRM = sin_table(ROAD * 8)       # the road's half width, 13.3


VANISH = int(os.environ.get("VANISH", "70"))      # make VANISH=87: see tan_table
TAN_N = 200 if VANISH <= 70 else 248              # entries of TAN each side of straight ahead


def tan_table():
    """Screen x (13.3) of the vanishing point of a road heading i / 1024 of a turn off the
    camera's, or None (-32768) past VANISH degrees either way (it then just ends: 70, or 87
    with make VANISH=87, where the road runs on across the screen instead)."""
    out = []
    for i in range(1024):
        a = 2 * math.pi * i / 1024
        if a > math.pi:
            a -= 2 * math.pi
        out.append(int(round(640 + 1280 * math.tan(a))) if abs(a) < math.radians(VANISH) and (i < TAN_N or i >= 1024 - TAN_N) else -32768)
    return out


TAN = tan_table()
DT = [int(round(8519680 / (j + 256))) for j in range(256)]      # d (8.8) for z = m * 4, m = j + 256
SM = [int(round(40960 / (j + 256))) for j in range(256)]        # 160 / z, scaled (see project)
LOG = [min(255, int(round(256 * math.log2((128 + i) / 128)))) for i in range(128)]
EXP = [int(math.floor(32768 * 2 ** (f / 256))) for f in range(256)]
LOD1, LOD2 = 500, 1000          # past LOD1 ahead, corners in steps of 128 units; past LOD2, a
                                # chunk at a time (render.asm)
MAXV = 9                        # vertices at most
AFTER = 1                       # ...and no more than this past where the road stops running away
RECIP = [0] * 1024              # 2^19 / n: 256 / dy for dy = n / 8 lines (n >= 16), as a signed word
for n in range(16, 1024):
    RECIP[n] = min(32767, int(round(524288 / n)))


def project(u, z):
    """Camera space (13.3) -> screen (x 13.3, y 8.8), as the asm does it.  z >= ZNEAR * 8."""
    k = 2
    while (z >> k) >= 512:
        k += 1
    m = z >> k
    assert 256 <= m < 512, (z, k)
    d256 = DT[m - 256] >> (k - 2)
    y = TOP_Y * 256 + d256
    p = (u * SM[m - 256]) >> 8   # 160 / z = SM / (32 * 2^k) in 13.3 x per 13.3 u
    x = 640 + ((p << 1) if k == 2 else (p >> (k - 3)))   # (as the asm: floor at each step)
    return x, y


# ---------------------------------------------------------------------------------------------
# The picture's lines: road extents, and the tables that pick one by width
# ---------------------------------------------------------------------------------------------
def road_extent(row):
    """The road (colours 1 and 2 around the middle: tarmac, kerbs, dashes) on one picture line:
    (left, right) BG x, right exclusive."""
    x = CX
    if row[x] == 0:
        return CX, CX
    lo = x
    while lo > 0 and row[lo - 1] in (1, 2):
        lo -= 1
    hi = x
    while hi < 256 and row[hi] in (1, 2):
        hi += 1
    return lo, hi


def source_lines(ground):
    """ground[d - 1] = the colour numbers of ground line d (gen_gfx.py ground_row).
    -> for each width 0..255: (picture line, left x, right x) of the line whose road is
    nearest that wide (the narrower when two are as near)."""
    lines = []
    for d in range(1, 105):
        line = DUP_LINE + d - 1 if d <= DUP_D else HORIZON + d - 1
        lo, hi = road_extent(ground[d - 1])
        lines.append((hi - lo, line, lo, hi, d))
    out = []
    for w in range(256):
        best = min(lines, key=lambda t: (abs(t[0] - w), t[0]))
        out.append(best[1:4])
    return out, lines


def off_lines():
    """For a line with no road on it: the ground with no road at its depth (CITY_LINE on), the
    middle of the picture in the middle of the screen, as the road's lines have it."""
    return [(CITY_LINE + min(d, CITY_D) - 1, CX - 80) for d in range(1, 97)]


def city_rows(gen_gfx):
    """The ground with no road on it: gen_gfx.py's ground lines, its city where the road was."""
    rows = []
    for d in range(1, CITY_D + 1):
        scale = gen_gfx.GROUND / d
        detail = 0 if scale < 2.2 else (1 if scale < 4.5 else (1.5 if scale < 9 else 2))
        row = []
        for x in range(256):
            votes = [0, 0, 0, 0]
            n = 7 if scale > 1.5 else 1
            for k in range(n):
                u = (x + (k + 0.5) / n - CX) * scale
                votes[gen_gfx.city(u + 4000, detail)] += 1
            row.append(max(range(4), key=lambda i: (votes[i], i)))
        rows.append(row)
    return rows


def tile_bytes(rows, top, col):
    out = bytearray()
    for y in range(8):
        r = rows[top + y] if top + y < len(rows) else rows[-1]
        lo = hi = 0
        for x in range(8):
            v = r[col * 8 + x]
            lo = (lo << 1) | (v & 1)
            hi = (hi << 1) | (v >> 1)
        out += bytes((lo, hi))
    return bytes(out)


def main():
    out = sys.argv[1]
    sys.path.insert(0, os.path.dirname(__file__))
    import gen_gfx
    ground = [gen_gfx.ground_row(d) for d in range(1, gen_gfx.GROUND + 1)]
    src, lines = source_lines(ground)
    off = off_lines()
    widest = max(t[0] for t in lines)

    def words(name, vals, signed=True):
        b = bytearray()
        for v in vals:
            v &= 0xFFFF
            b += bytes((v & 255, v >> 8))
        with open(os.path.join(out, name), "wb") as f:
            f.write(b)

    def bytes_(name, vals):
        with open(os.path.join(out, name), "wb") as f:
            f.write(bytes(v & 255 for v in vals))

    words("r_sin64.bin", SIN64)
    words("r_nrm.bin", NRM)
    words("r_tan.bin", TAN[:TAN_N] + TAN[1024 - TAN_N:])
    bytes_("r_dtl.bin", [v & 255 for v in DT])
    bytes_("r_dth.bin", [v >> 8 for v in DT])
    bytes_("r_sm.bin", SM)
    words("r_recip.bin", RECIP)
    bytes_("r_sin8.bin", [int(round(64 * math.sin(2 * math.pi * i / 256))) for i in range(256)])  # ProjectOnRoad: a 256th of a turn
    bytes_("r_log.bin", LOG)
    def log2v(v):
        e = 15
        while v < 32768:
            v <<= 1
            e -= 1
        return e * 256 + LOG[(v >> 8) - 128]
    l8 = [0] + [log2v(v) for v in range(1, 256)]
    bytes_("r_log8l.bin", [v & 255 for v in l8])
    bytes_("r_log8h.bin", [v >> 8 for v in l8])
    words("r_exp.bin", EXP)
    bytes_("r_wline.bin", [s[0] for s in src])
    bytes_("r_wleft.bin", [s[1] for s in src])
    bytes_("r_wright.bin", [s[2] for s in src])
    own = {d: t[0] for t in lines for d in [t[4]]}
    bytes_("r_ownw.bin", [own.get(y - TOP_Y, 0) if 1 <= y - TOP_Y <= 96 else 0 for y in range(256)])
    bytes_("r_offline.bin", [o[0] for o in off] + [0] * 160)
    bytes_("r_offscx.bin", [o[1] for o in off] + [0] * 160)
    # The extra picture lines: ground d = 1..24 again (map rows 18..20) and the full road (21).
    # Their tile numbers are those of map rows 5..7; the ones under 128 meant the $8000 block,
    # so those tiles are copied into VRAM bank 1's $9000 block (same numbers) and the
    # attributes send the map there.  The full road is bank 1's tile 127, all colour 1.
    gmap = open(os.path.join(out, "map.bin"), "rb").read()
    t8000 = open(os.path.join(out, "tiles8000.bin"), "rb").read()
    t9000 = open(os.path.join(out, "tiles9000.bin"), "rb").read()
    t8800 = open(os.path.join(out, "tiles8800.bin"), "rb").read()
    dmap, dattr = bytearray(), bytearray()
    for r in range(3):
        for t in gmap[r * 32:r * 32 + 32]:
            dmap.append(t)
            dattr.append(0x08 if t < 128 else 0)
    dmap += bytes([127] * 32)
    dattr += bytes([0x08] * 32)
    assert len(t8000) <= 127 * 16
    # The ground with no road (map rows 22..28): its tiles the ground's own where they are the
    # same, the rest new ones in VRAM bank 1 ($8800 numbering: 0..127 at $9000 after the
    # copies above, 128..255 at $8800; 127 is the full road's).
    known = {}
    for i in range(len(t9000) // 16):
        known.setdefault(t9000[i * 16:i * 16 + 16], (i, 0))
    for i in range(len(t8800) // 16):
        known.setdefault(t8800[i * 16:i * 16 + 16], (128 + i, 0))
    for i in range(len(t8000) // 16):
        known.setdefault(t8000[i * 16:i * 16 + 16], (i, 0x08))
    free = list(range(len(t8000) // 16, 127)) + list(range(128, gen_gfx.MAP_TILE if gen_gfx.MAP_TILE >= 128 else 256))
    bank1 = bytearray(4096)     # $8800-$97FF of bank 1, by $8800 number: 128.. then 0..
    def put(tid, data):
        off = (tid - 128) * 16 if tid >= 128 else 2048 + tid * 16
        bank1[off:off + 16] = data
    for i in range(len(t8000) // 16):
        put(i, t8000[i * 16:i * 16 + 16])
    put(127, bytes([0xFF, 0x00] * 8))
    city = city_rows(gen_gfx)
    cmap, cattr = bytearray(), bytearray()
    for tr in range(CITY_D // 8):
        for col in range(32):
            t = tile_bytes(city, tr * 8, col)
            if t not in known:
                tid = free.pop(0)
                known[t] = (tid, 0x08)
                put(tid, t)
            tid, attr = known[t]
            cmap.append(tid)
            cattr.append(attr)
    print(f"gen_render: the ground with no road: {len(known) - len(t9000) // 16 - len(t8800) // 16 - len(t8000) // 16} new tiles, {len(free)} left")
    dmap += cmap
    dattr += cattr
    with open(os.path.join(out, "r_bank1.bin"), "wb") as f:
        f.write(bank1)
    with open(os.path.join(out, "r_dupmap.bin"), "wb") as f:
        f.write(dmap)
    with open(os.path.join(out, "r_dupattr.bin"), "wb") as f:
        f.write(dattr)
    with open(os.path.join(out, "r_duptiles.bin"), "wb") as f:
        f.write(t8000)
    with open(os.path.join(out, "r_fulltile.bin"), "wb") as f:
        f.write(bytes([0xFF, 0x00] * 8))
    with open(os.path.join(out, "render.inc"), "w") as f:
        for name in ("ZNEAR", "ZFAR", "UMAX", "DUP_LINE", "DUP_D", "FULL_LINE", "CITY_LINE", "CITY_D", "GROUND_TOP", "LOD1",
                     "LOD2", "MAXV", "AFTER", "TAN_N"):
            f.write(f"DEF R_{name} EQU {globals()[name]}\n")
        f.write(f"DEF R_WIDEST EQU {widest}\n")
    print(f"gen_render: picture roads 0..{widest} wide")


if __name__ == "__main__":
    main()
