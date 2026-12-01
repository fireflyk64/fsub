#!/usr/bin/env python3
"""Generate the graphics and lookup tables for fzero.asm (the F-Zero style city POC).

The whole ground is ONE static tilemap drawn in perspective.  It never changes.  All the
motion comes from two registers rewritten every scanline during HBlank:

  BGP  what the 4 colour numbers look like on that line.  A line's depth decides which part
       of a building (wall / roof / street) is passing under it, so buildings slide toward
       the viewer although no tile is ever redrawn.
  SCX  slides that line sideways, which bends the road.

Colour numbers on the ground:  0 street/void (dark)   1 road surface (never animates)
                               2 building set A + road bumpers + centre dashes
                               3 building set B (staggered against A)

usage: gen_gfx.py OUTDIR
"""
import os
import sys

W = 256                 # tilemap width in pixels
HORIZON = 40            # the ground's horizon: ground d = 1 is this line
GROUND = 104            # ground lines the perspective is built for, d = 1 (horizon) .. 104
BORDER = int(os.environ.get("BORDER", "0"))   # make BORDER=1: the status bar two rows tall;
                        # BORDER=2: the course map a tile row taller instead (the sky and the
                        # ground 8 lines further down the screen, the status bar one row)
SHIFT = 8 if BORDER == 2 else 0     # how far down the screen the pictures are shown.  Everything
                        # in this file is in the pictures' own lines (the horizon at 40) but for
                        # MAP_LINES; consts.inc gives fzero.asm the screen's (HORIZON + SHIFT...)
VISIBLE = 88 if BORDER else 96      # ...of which the last 8 (or 16) are behind the status bar
HUD_LINE = HORIZON + VISIBLE    # first line of the status bar (a window over the picture)
SKY_TOP = 16            # the sky picture's first line (above it on the screen: the course map)
MAP_LINES = SKY_TOP + SHIFT     # the screen's lines 0..15 (or 23): the course map (its last line
                        # blank: see fzero.asm StatISR)
SKY_END = 48            # first ground line on screen.  Lines 40..47 are the far city, standing
                        # on the ground's furthest lines (d 1..8: further than the road is walked)
SKY_STATIC = SKY_END    # no line work above the ground: each sky tile row has its own palette
MAP_TILE = 52           # the course map's 40 tiles, VRAM bank 1 (after the recoloured objects)
BAND_TILE = MAP_TILE + 40   # the far city's row, up to 32 tiles, VRAM bank 1
if BORDER == 2:         # (three rows of 20: in bank 1's shared block, after gen_render.py's
    MAP_TILE = 196      # ground with no road, which checks that it ends before them)
MAP_TILES = 20 * (MAP_LINES // 8)
CX = 128                # vanishing point, map pixel
DEPTH = 16640.0         # z(d) = DEPTH / d, in world units (1 unit = 1 pixel on the bottom line)
VIEW_X = 48             # SCX when the road is straight: shows map x 48..207
STAR_ROWS = 16          # the skyline's buildings stand no taller than up to here
MAX_BEND = 80           # pixels the horizon end of the road can slide either way; past 48
                        # the far rows wrap round the 256-pixel map, which only shows as
                        # one more street in the distant city
LEVELS = 32             # bend steps each side (65 tables)
SHEAR_MAX = 20          # pixels the bottom line can slide either way when the camera moves
SHEAR_SPAN = 36         # ...and how far the shear tables go.  Further than the camera does:
                        # fzero.asm also places the other player's car with them, from half
                        # its x across the road, and that reaches half the road's X_LIMIT

ROAD = 84               # road half width in world units (F-Zero's proportions: 2.8 road
                        # widths a second at top speed; see tools/FZERO_DYNAMICS.md)
BUMPER = 9              # bumper strip just inside the road edge
GAP = 10                # dark void between road and city


def z_of(d):
    return DEPTH / d


# ----------------------------------------------------------------------------------------
# Lateral layout: which colour number is at world x = u.  Baked into the tilemap.
# ----------------------------------------------------------------------------------------
def hash8(n):
    n = (n * 2654435761) & 0xFFFFFFFF
    return (n >> 13) & 0xFF


def city(u, detail):
    """detail: 0 near (streets + split lots), 1 mid (blocks), 2 far (districts)."""
    if detail == 1.5:                             # streets too thin to draw: merged blocks
        if u % 256 < 30:
            return 0
        return 2 if int(u // 64) & 1 else 3
    av = u % 256
    if av < 30:                                   # avenue running to the horizon
        return 1 if 12 <= av < 18 and detail < 2 else 0   # with a static pipeline down it
    if detail == 2:
        return 2 if hash8(int(u // 128) + 77) & 1 else 3
    col = int(u // 32)
    w = u % 32
    h = hash8(col)
    if w < 8:
        return 0                                  # street between blocks
    if detail == 0 and h % 5 == 0 and 18 <= w < 21:
        return 0                                  # alley splitting a block into two lots
    if detail == 0 and h % 5 == 0 and w >= 21:
        return 3 if h & 1 else 2
    return 2 if h & 1 else 3


def lateral(u, detail):
    au = abs(u)
    if au < ROAD:
        if au < 2 and detail == 0:
            return 2                              # centre dashes
        if au >= ROAD - BUMPER and detail < 2:
            return 2                              # bumpers
        return 1
    if au < ROAD + GAP:
        return 0
    return city(u + 4000, detail)


def ground_row(d):
    """Colour numbers for the 256 map pixels of ground line d, majority-filtered."""
    scale = GROUND / d                            # world units per pixel
    detail = 0 if scale < 2.2 else (1 if scale < 4.5 else (1.5 if scale < 9 else 2))
    row = []
    for x in range(W):
        votes = [0, 0, 0, 0]
        n = 7 if scale > 1.5 else 1
        for s in range(n):
            u = (x + (s + 0.5) / n - CX) * scale
            votes[lateral(u, detail)] += 1
        # ties go to the more interesting colour so thin features survive a little longer
        best = max(range(4), key=lambda i: (votes[i], i))
        row.append(best)
    return row


# ----------------------------------------------------------------------------------------
# Depth layout: what each colour number looks like at world depth v.  Becomes BGP tables.
# Shades: 0 white, 1 light grey, 2 dark grey, 3 black.
# ----------------------------------------------------------------------------------------
def depth_strip():
    """256 world units of city along the direction of travel -> (shadeA, shadeB) per unit."""
    a, b = [], []

    def block(dst, wall, roof, street, roof_shade, seam_shade, wall_shade=2):
        dst += [wall_shade] * wall
        for i in range(roof):
            dst.append(seam_shade if roof > 20 and roof // 2 <= i < roof // 2 + 2 else roof_shade)
        dst += [3] * street

    a += [3] * 24                                 # cross avenue (both sets dark)
    for roof in (19, 27, 27, 19, 35, 27):
        block(a, 5, roof, 8, 0, 1)
    b += [3] * 24
    b += [3] * 8
    for i, roof in enumerate((27, 19, 35, 19, 27, 27)):
        block(b, 5, roof, 8 if i < 5 else 0, 2, 1, 1)   # dim roofs, lit near wall
    assert len(a) == 256 and len(b) == 256, (len(a), len(b))
    return a, b


def smooth(strip, window):
    """Box-filter a cyclic strip of shades: the distant version of the same city."""
    n = len(strip)
    out = []
    for i in range(n):
        tot = sum(strip[(i + k - window // 2) % n] for k in range(window))
        out.append(int(tot / window + 0.5))
    return out


def bgp(s0, s1, s2, s3):
    return s0 | (s1 << 2) | (s2 << 4) | (s3 << 6)


def pal_tables():
    """List of (name, 256 BGP bytes).  Near tables step 1 world unit per entry, far ones 16."""
    a, b = depth_strip()
    tabs = []
    for name, win in (("Near0", 1), ("Near1", 5), ("Near2", 11), ("Near3", 21)):
        sa, sb = smooth(a, win), smooth(b, win)
        tabs.append((name, [bgp(3, 1, sa[i], sb[i]) for i in range(256)]))
    # Far tables: one entry = 16 units, so the 256-unit strip above repeats every 16 entries.
    far0, far1 = [], []
    for i in range(256):
        avenue = i % 16 == 0
        far0.append(bgp(3, 1, 3, 3) if avenue else bgp(3, 1, 1, 2))
        bright = (i // 48) % 2 == 0               # districts ~768 units long
        far1.append(bgp(3, 1, 1, 2) if bright else bgp(3, 1, 2, 3))
    tabs.append(("Far0", far0))
    tabs.append(("Far1", far1))
    tabs.append(("Far2", [bgp(2, 1, 1, 1)] * 256))     # horizon haze, static
    return tabs


# (first d, last d, table, uses coarse phase)
BANDS = [(1, 3, "Far2", True), (4, 11, "Far1", True), (12, 25, "Far0", True),
         (26, 35, "Near3", False), (36, 49, "Near2", False), (50, 69, "Near1", False),
         (70, 104, "Near0", False)]


def row_phase():
    """Per screen line: its depth, in the units of the table its band uses."""
    out = [0] * 256
    for lo, hi, _name, coarse in BANDS:
        for d in range(lo, hi + 1):
            z = int(z_of(d) + 0.5)
            out[HORIZON + d - 1] = ((z >> 4) if coarse else z) & 255
    return out


# ----------------------------------------------------------------------------------------
# Sky
# ----------------------------------------------------------------------------------------
# Sky colour numbers: 0 sky (shade set per line), 1 building, 2 lights, 3 stars / rim light
# A skyline is a row of building stamps whose widths are whole tiles, so repeats cost nothing.
# Each shape answers "is (x, height above the ground) inside me, and is it a light?".


def old_building(style, w, h):
    """Twentieth-century blocks with rows of lit windows (the "oldtown" set)."""
    def shape(lx, hb):
        ly = h - 1 - hb
        if ly < 0 or lx >= w - 1:
            return None
        inside = True
        if style == "spire":
            inside = ly >= 8 or lx == 3 or (ly >= 4 and 2 <= lx <= 4)
        elif style == "dome":
            inside = ly >= 4 or abs(lx - (w - 1) / 2 + 0.5) < 3 + ly * 2.5
        elif style == "twin":
            inside = ly >= 6 or lx < 5 or lx > w - 7
        elif style == "tower":
            inside = ly >= 10 or 4 <= lx <= w - 6
            if ly < 3:
                inside = lx == w // 2 - 1
        if not inside:
            return None
        return 2 if ly > 2 and hb % 3 == 0 and lx % 2 == 0 and (lx + hb // 3) % 6 else 1
    return shape


def future_building(style, w):
    """Needles, saucers, domes and arches with strips of light (the "future" set)."""
    c = (w - 1) / 2.0

    def shape(lx, hb):
        dx = abs(lx - c)
        if style == "needle":
            if hb < 4:
                return 1 if dx <= 2.5 else None
            if hb in (11, 12):
                return (2 if hb == 12 else 1) if dx <= 3.5 else None
            if hb < 17:
                return 1 if dx <= 1 else None
            return 1 if hb < 24 and lx == 3 else None
        if style == "taper":
            if hb >= 20:
                return 1 if hb < 23 and lx == int(c) else None
            if dx > 2.5 + (1 - hb / 20.0) * (w / 2.0 - 3.5):
                return None
            return 2 if dx < 1 and hb % 4 and 2 < hb < 17 else 1
        if style == "saucer":
            if hb >= 18:
                return 1 if hb < 21 and lx == int(c) else None
            if (dx / 7.5) ** 2 + ((hb - 14) / 3.6) ** 2 <= 1:
                return 2 if hb == 14 and lx % 2 == 0 else 1
            return 1 if hb < 12 and dx <= 1 else None
        if style == "dome":
            if hb >= 11:
                return 1 if hb < 15 and lx == int(c) else None
            if (dx / 11.5) ** 2 + (hb / 11.0) ** 2 > 1:
                return None
            return 2 if hb == 3 and lx % 2 else 1
        if style == "arch":
            if (dx / 11.5) ** 2 + (hb / 14.0) ** 2 > 1 or (dx / 7.5) ** 2 + (hb / 9.0) ** 2 <= 1:
                return None
            return 2 if hb == 12 and lx % 2 else 1
        if style == "low":
            if 6 <= lx <= 9 and hb < 13:
                return 2 if lx == 8 and hb in (8, 10) else 1
            if hb >= 7 or dx > 15.5 - max(0, hb - 3) * 1.5:
                return None
            return 2 if hb == 4 and lx % 3 else 1
        return None
    return shape


def nature(style, w):
    """Horizons without a city: islands and sea stacks, or hills, windmills, silos and barns."""
    c = (w - 1) / 2.0

    def shape(lx, hb):
        dx = abs(lx - c)
        if style == "isle":
            return 1 if (dx / (w / 2.0 - 0.5)) ** 2 + (hb / 5.0) ** 2 <= 1 else None
        if style == "rock":
            return 1 if hb < 14 and dx <= 0.6 + (14 - hb) * 0.22 else None
        if style == "hill":
            return 1 if (dx / (w / 2.0 - 0.5)) ** 2 + (hb / 7.0) ** 2 <= 1 else None
        if style == "mill":
            if hb < 12:
                return 1 if dx <= 1 + (12 - hb) * 0.12 else None
            by = abs(hb - 13)                     # the sails: an X
            if by <= 6 and abs(dx - by) < 0.8:
                return 2 if by % 2 else 1
            return None
        if style == "silo":
            if hb < 12:
                return (2 if lx == int(c) and hb % 3 == 1 else 1) if dx <= 3 else None
            return 1 if hb < 15 and dx <= 3 - (hb - 12) else None
        if style == "barn":
            if hb < 7:
                return (2 if 2 <= hb <= 4 and dx < 1.5 else 1) if dx <= w / 2.0 - 2 else None
            return 1 if hb < 12 and dx <= (w / 2.0 - 2) - (hb - 7) * 1.4 else None
        return None                               # "sea": open horizon
    return shape


SKYLINE_NAMES = ["future", "oldtown", "ocean", "plains"]   # the order fzero.asm knows them in
SKYLINES = {
    "ocean": [(w, nature(st, w)) for st, w in (
        ("isle", 32), ("sea", 24), ("rock", 8), ("sea", 16), ("isle", 24), ("sea", 24),
        ("rock", 8), ("isle", 32), ("sea", 24), ("rock", 8), ("sea", 16), ("isle", 24),
        ("sea", 16))],
    "plains": [(w, nature(st, w)) for st, w in (
        ("hill", 32), ("mill", 16), ("barn", 24), ("silo", 8), ("hill", 24), ("mill", 16),
        ("hill", 32), ("silo", 8), ("barn", 24), ("mill", 16), ("hill", 24), ("silo", 8),
        ("hill", 24))],
    "oldtown": [(w, old_building(st, w, h)) for w, h, st in (
        (16, 14, "slab"), (8, 16, "spire"), (16, 18, "twin"), (24, 10, "dome"),
        (16, 24, "tower"), (8, 12, "slab"), (24, 12, "slab"), (8, 22, "spire"),
        (24, 10, "dome"), (16, 24, "tower"), (8, 12, "slab"), (16, 18, "twin"),
        (24, 12, "slab"), (8, 22, "spire"), (16, 14, "slab"), (8, 16, "spire"),
        (8, 12, "slab"), (8, 22, "spire"))],
    "future": [(w, future_building(st, w)) for st, w in (
        ("taper", 16), ("needle", 8), ("dome", 24), ("saucer", 16), ("low", 32),
        ("needle", 8), ("arch", 24),
        ("saucer", 16), ("low", 32), ("needle", 8), ("taper", 16), ("arch", 24),
        ("needle", 8), ("dome", 24))],
}


def band_future():
    """The far city of the future: blocks standing shoulder to shoulder, strips of light."""
    rows = [[0] * W for _ in range(8)]
    x = i = 0
    while x < W:
        w = min((6, 8, 10, 12, 16, 9, 7, 14)[hash8(i * 7 + 3) % 8], W - x)
        h = 3 + hash8(i * 11 + 1) % 6               # 3..8 tall
        style = hash8(i * 5 + 9) % 3
        top = 8 - h
        for r in range(top, 8):
            for lx in range(w):
                c = 1
                if style == 0 and (r - top) % 2 == 1 and lx % 2 == 1 and 0 < lx < w - 1:
                    c = 2 if hash8(x + lx + r * 41 + i) % 4 else 1          # lit windows
                elif style == 1 and r - top in (1, 4) and 0 < lx < w - 1:
                    c = 2                                                   # strips of light
                elif style == 2 and r > top and lx % 3 != 1:
                    c = 3                                                   # glass
                rows[r][x + lx] = c
        if h < 7 and w > 5 and hash8(i * 3 + 1) % 2:  # a mast with a light on it
            mx = x + w // 2
            rows[top - 1][mx] = 1
            if top >= 2:
                rows[top - 2][mx] = 2
        x += w
        i += 1
    for x in range(W):                              # street lights along the bottom
        rows[7][x] = 2 if x % 6 == 2 else (3 if rows[7][x] == 0 else rows[7][x])
    return rows


def band_oldtown():
    """The old port: houses with pitched roofs and a few lit windows, church towers, cranes."""
    rows = [[0] * W for _ in range(8)]
    x = i = 0
    while x < W:
        kind = hash8(i * 13 + 7) % 10
        if kind == 0 and x + 5 <= W:                # a church tower
            for r in range(0, 8):
                for lx in range(4):
                    rows[r][x + lx] = 1
            rows[0][x] = rows[0][x + 3] = 0
            rows[2][x + 1] = 2
            x += 5
        elif kind == 1 and x + 9 <= W:              # a harbour crane
            for r in range(1, 8):
                rows[r][x + 2] = 1
            for lx in range(9):
                rows[1][x + lx] = 1
            rows[2][x + 8] = 1
            rows[7][x + 1] = rows[7][x + 3] = 1
            x += 9
        else:                                       # a house
            w = min((5, 7, 9, 7)[hash8(i * 17 + 5) % 4], W - x)
            body = 3 + hash8(i * 19 + 2) % 2
            c = (w - 1) / 2.0
            for r in range(8):
                hb = 7 - r
                for lx in range(w):
                    if hb < body:
                        v = 1
                        if hb in (1, 2) and lx in (1, w - 2) and hash8(x + lx * 3 + hb + i) % 3:
                            v = 2
                        rows[r][x + lx] = v
                    elif abs(lx - c) <= (w / 2.0) - (hb - body + 1):
                        rows[r][x + lx] = 1
            x += w
        i += 1
    for x in range(W):                              # the quay
        rows[7][x] = 3 if rows[7][x] == 0 or x % 4 == 0 else rows[7][x]
    return rows


def band_ocean():
    """Open sea to the horizon: ripples longer and closer together nearer, glints, two ships."""
    rows = [[3] * W for _ in range(8)]
    for r in range(8):
        dash = 1 + r // 2
        for x in range(W):
            h = hash8(x * 7 + r * 131)
            if r == 0:
                rows[r][x] = 0 if h % 3 else 3                  # haze along the horizon
            elif h % (9 - r) == 0:
                for k in range(dash):
                    rows[r][(x + k) % W] = 0
            elif h % 97 == 1:
                rows[r][x] = 2                                  # glints
    for sx in (40, 170):                                        # ships
        for lx in range(7):
            rows[1][sx + lx] = 1
        rows[0][sx + 2] = rows[0][sx + 3] = 1
        rows[0][sx + 5] = 2
    return rows


def band_plains():
    """Far fields: a line of trees, then strips of field divided by hedges, a farm or two."""
    rows = [[0] * W for _ in range(8)]
    x = i = 0
    while x < W:                                    # the tree line: clumps and gaps
        w = 3 + hash8(i * 5 + 1) % 7
        h = 1 + hash8(i * 7 + 2) % 3
        gap = hash8(i * 3 + 4) % 3 == 0
        for lx in range(min(w, W - x)):
            for r in range(3 - (0 if gap else h), 3):
                edge = lx in (0, w - 1) and r == 3 - h
                rows[r][x + lx] = 0 if gap or edge else 3
        x += w
        i += 1
    bounds = sorted({hash8(k * 23 + 9) for k in range(10)})
    for r in range(3, 8):
        for x in range(W):
            plot = sum(1 for b in bounds if b <= x)
            if x in bounds and r > 3:
                rows[r][x] = 1                                  # hedges between plots
            elif r == 3:
                rows[r][x] = 3
            else:
                rows[r][x] = 2 if (plot + r // 3) % 2 else (3 if (x + r) % 2 else 2)
    for fx in (60, 196):                                        # farms
        for r in range(1, 4):
            for lx in range(5):
                rows[r][fx + lx] = 1
        rows[0][fx + 1] = rows[0][fx + 2] = rows[0][fx + 3] = 1
        rows[2][fx + 2] = 2
    return rows


BAND_ART = {"future": band_future, "oldtown": band_oldtown, "ocean": band_ocean,
            "plains": band_plains}

# The sky's tile rows and the palette each has (fzero.asm VBlankISR sets them, from the line
# buffer's lines 0..3): the course map (palette 1), rows 2-3 (0), row 4 with the glow low down
# (2), and the far city's row (3).  Sky colour numbers: 0 sky, 1 building, 2 lights, 3 stars
# and rim light.  In row 4 the sky's pixels are drawn in whichever colour has the shade the
# glow has on that line; the far city's row is its own art, coloured by ROW_PALS.
GLOW = {"night": {32: 3, 33: 3, 34: 0, 35: 0, 36: 0, 37: 0, 38: 2, 39: 2},
        "day": {32: 0, 33: 0, 34: 2, 35: 0, 36: 2, 37: 2, 38: 2, 39: 2}}


def sky_pixels(skyline):
    """Lines 0..SKY_END-1 of a skyline's picture (lines 0..15, the course map's, are blank)."""
    px = [[0] * W for _ in range(SKY_END)]
    x = 0
    stamps = SKYLINES[skyline]
    assert sum(w for w, _ in stamps) == W
    for w, shape in stamps:
        for hb in range(HORIZON - STAR_ROWS):
            for lx in range(w):
                c = shape(lx, hb)
                if c is None:
                    continue
                if c == 1 and (lx == 0 or shape(lx - 1, hb) is None):
                    c = 3                         # lit left edge
                px[HORIZON - 1 - hb][x + lx] = c
        x += w
    # Stars: three one-pixel patterns reused all over the sky the buildings leave (cheap in tiles).
    spots = ((2, 1), (6, 3), (3, 4))
    for i in range(40):
        tx, ty, kind = hash8(i * 13 + 5) % 32, SKY_TOP // 8 + hash8(i * 29 + 1) % 2, i % 3
        ox, oy = spots[kind]
        if not any(px[ty * 8 + r][tx * 8 + c] for r in range(8) for c in range(8)):
            px[ty * 8 + oy][tx * 8 + ox] = 3
    glow = GLOW.get(SKY_MOOD[skyline])
    if glow:
        for y, c in glow.items():
            px[y] = [c if v == 0 else v for v in px[y]]
    px[HORIZON:SKY_END] = BAND_ART[skyline]()
    return px


SKY_MOOD = {"future": "night", "oldtown": "night", "ocean": "day", "plains": "bright"}
ROW_PALS = {"night": (bgp(2, 3, 0, 0), bgp(1, 3, 0, 2), bgp(0, 3, 1, 2)),
            "day": (bgp(1, 3, 0, 2),) * 3,
            "bright": (bgp(0, 3, 1, 2),) * 3}
MAP_BGP = bgp(3, 2, 1, 0)       # the course map: black, the course dark grey, rivals light grey,
                                # you white


def sky_bgp(mood="night"):
    """BGP for the sky rows: rows 2-3, row 4 (the glow) and row 5 (the far city).  night: dark
    sky, black shapes, white lights and stars, a glow low down.  day: light grey sky going
    white.  bright: white sky."""
    return list(ROW_PALS[mood])


# ----------------------------------------------------------------------------------------
# Bend tables and car sprite
# ----------------------------------------------------------------------------------------
def bend_tables():
    tabs = []
    for lv in range(-LEVELS, LEVELS + 1):
        row = []
        for d in range(1, GROUND + 1):
            g = ((GROUND - d) / (GROUND - 1.0)) ** 2
            off = int(round(MAX_BEND * g * lv / LEVELS))
            row.append((VIEW_X - off) & 255)
        tabs.append(row)
    return tabs


CAR = """
.......33.......
......3113......
......3113......
.....311113.....
.....312213.....
....31222213....
....31222213....
...3113223113...
..311113311113..
.31111133111113.
3111111331111113
3122211111122213
3122231111322213
.33331333313333.
....313..313....
................
"""

SHADOW = """
..222222
.2222222
.2222222
..222222
"""

SHADOW_SMALL = """
........
....2222
....2222
........
"""


def pack_object(rows):
    """16 rows x 8 columns of colour numbers -> the two tiles of an 8x16 object."""
    out = bytearray()
    for row in rows:
        lo = hi = 0
        for v in row:
            lo = (lo << 1) | (v & 1)
            hi = (hi << 1) | (v >> 1)
        out += bytes((lo, hi))
    return bytes(out)


def car_image(art=None):
    """The 16x16 car.  It is symmetrical, so only the left half is stored; the right half is
    the same object mirrored.  The rivals all use these tiles (liveries are palettes); the
    player's car is the one picked in the menu (CARS), in tiles of its own."""
    rows = (art or CAR).strip().split("\n")
    if all(len(r) == 8 for r in rows):            # a left half: mirror it
        rows = [r + r[::-1] for r in rows]
    assert len(rows) == 16 and all(len(r) == 16 and r == r[::-1] for r in rows)
    return [[0 if c == "." else int(c) for c in r] for r in rows]


# The cars in the menu (fzero.asm CarStats has what each does).  Left halves, mirrored.
CAR_NAMES = ["ARROW", "HORNET", "BISON", "COMET"]
# HORNET: a slim dart.  BISON: twin hulls, a cockpit in each, leaning in to the nose.
# COMET: a finned rocket.
HORNET = """
........
.......3
......31
......31
......32
......32
.....312
.....311
....3111
...31113
..311133
.3111313
31113.31
3113..31
.33...3.
........
"""
BISON = """
........
.....3..
....313.
....313.
...3123.
...3123.
..31113.
..31113.
.311113.
.3111133
.3111111
.3111333
.31113..
.3223...
..33....
........
"""
COMET = """
.......3
.......3
......31
......31
......31
......32
......32
.....312
.3...312
.31.3111
.3113111
.3111111
31111111
31133311
3223.322
.33...3.
"""
CARS = [CAR, HORNET, BISON, COMET]


def hero_tiles():
    """The left half of each car in the menu, an 8x16 object each (the player's car)."""
    return b"".join(pack_object([r[:8] for r in car_image(a)]) for a in CARS)


RIVAL_SIZES = (12, 8, 4)        # smaller copies of the car for rivals further up the road
RIVAL_FROM = (80, 52, 30, 8)    # ground line d where the 16, 12, 8 and 4 pixel cars start
RIVAL_LANES = (-54, -18, 18, 54)


def shrink(img, n):
    """Scale the 16x16 car down to n x n, keeping the outline where it can."""
    out = [[0] * n for _ in range(n)]
    for y in range(n):
        for x in range(n):
            votes = [0, 0, 0, 0]
            for yy in range(y * 16 // n, max(y * 16 // n + 1, (y + 1) * 16 // n)):
                for xx in range(x * 16 // n, max(x * 16 // n + 1, (x + 1) * 16 // n)):
                    votes[img[yy][xx]] += 1
            solid = sum(votes[1:])
            if solid * 2 >= sum(votes):
                out[y][x] = max((1, 2, 3), key=lambda c: (votes[c], c == 3))
    return out


def small_car_objects():
    """8x16 objects for the shrunken cars, each drawn sitting on the bottom row."""
    objs = []
    for n in RIVAL_SIZES:
        img = shrink(car_image(), n)
        obj = [[0] * 8 for _ in range(16)]
        for y in range(n):
            for x in range(n):
                if n > 8:                         # left half only, against the right edge
                    if x < n // 2:
                        obj[16 - n + y][8 - n // 2 + x] = img[y][x]
                else:                             # whole car, centred
                    obj[16 - n + y][(8 - n) // 2 + x] = img[y][x]
        objs.append(obj)
    return objs


def car_tiles():
    out = bytearray(pack_object([r[:8] for r in car_image()]))
    for art in (SHADOW, SHADOW_SMALL):            # left halves; the right is the mirror image
        shadow = [[0 if c == "." else int(c) for c in r] for r in art.strip().split("\n")]
        out += pack_object(shadow + [[0] * 8] * 12)
    return bytes(out)


DIRT_HEIGHTS = (8, 12, 16)      # ground patch pieces: one 8-wide object each, tiled side by side
ARROW_ROWS = {16: (4, 10), 12: (4, 10), 8: (10,)}   # top row of each hidden arrow, per depth
BAYER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))


def mix(*values):
    """A fixed hash of some integers -> 0..1, for repeatable texture."""
    n = 0x9E3779B1
    for v in values:
        n = ((n ^ (v & 0xFFFFFFFF)) * 0x85EBCA6B) & 0xFFFFFFFF
        n ^= n >> 13
    return n / 2 ** 32


def arrow_half(r):
    """The left half of a flat ^ two pixels thick, from column 1 up to its point at column 7.
    A piece and its mirror image make one arrow; column 0 stays clear so that where two pieces
    meet back to back the arrows stay apart."""
    return [(x, y) for x in range(1, 8) for y in (r + (7 - x) // 2, r + (7 - x) // 2 + 1)]


def dirt_objects():
    """Ground patches: dirt, boost pads and recharge patches all draw these three pieces
    (8, 12 and 16 lines deep, bottom-aligned).  The colour numbers are roles, and the OBP1
    value painted on a patch's lines decides what shows:
        1  arrows       dirt: dark grey, lost in it    pads: white or black
        2  dirt         dirt: dark grey                pads: the road's grey, so gone
        3  specks       dirt: black                    pads: the road's grey
    The dirt is spilled: grains scattered at the far edge, thickening to a mottled core, in
    an ordered dither so it reads as a texture lying on the road rather than a lump on it."""
    objs = []
    for h, seed in zip(DIRT_HEIGHTS, (213, 112, 11)):
        obj = [[0] * 8 for _ in range(16)]
        top = 16 - h
        for x in range(8):
            near = 15 - int(1.7 * mix(seed + 9, x))             # a ragged near edge
            for y in range(top, 16):
                t = (y - top + 0.5) / h                         # 0 at the far edge, 1 near
                clump = mix(seed, x // 2, (y - top) // 2)
                density = min(0.94, 0.18 + 0.95 * t ** 0.8) * (0.7 + 0.45 * clump)
                if y > near:
                    density *= 0.45
                if (BAYER[y % 4][(x + seed) % 4] + 0.5) / 16 < density:
                    speck = mix(seed + 3, x, y) < 0.05 + 0.25 * clump * t
                    obj[y][x] = 3 if speck else 2
        for r in ARROW_ROWS[h]:
            for x, y in arrow_half(r):
                if y >= top:
                    obj[y][x] = 1
        objs.append(obj)
    return objs


def rival_lane_tables():
    """For each rival lane: ground line d -> pixels from the road centre."""
    return [int(round(u * d / GROUND)) & 255 for u in RIVAL_LANES for d in range(128)]


# Road objects are sprites drawn at a few sizes and swapped as they come closer.
MOUTH_SIZES = ((16, 8), (32, 12), (40, 16))              # tunnel mouth, width x height
MOUTH_FROM = (0, 48, 80)                                 # ground line d each size starts at
LANE = -42              # centre of the left lane, world units from the centre line
SPAWN_DIST = 768        # how far ahead road objects appear: three chunks (gen_tracks.py LEAD)
CAR_D = 80 if BORDER else 88      # ground line d where an object reaches the car


def mouth_image(w, h):
    """A dark ramp going down into the road: lit rim at the far end and sides, open near end."""
    img = [[0] * w for _ in range(16)]

    def inside(x, y):
        half = (0.74 + 0.26 * y / max(1, h - 1)) * w / 2.0
        return 0 <= y < h and abs(x + 0.5 - w / 2.0) <= half

    for y in range(h):
        for x in range(w):
            if not inside(x, y):
                continue
            rim = y == 0 or not inside(x - 1, y) or not inside(x + 1, y)
            c = 1 if rim else (2 if h >= 8 and y % 3 == 2 else 3)
            img[16 - h + y][x] = c                # bottom-aligned in the 8x16 objects
    return img


BARRIER_SIZES = ((16, 10, 2), (32, 15, 3))               # barricade: width, height, stripe width


def barrier_image(w, h, s):
    """A roadblock: a board of black and white stripes on two legs.  Only the left half is
    kept and mirrored, so the stripes meet in a chevron down the middle."""
    img = [[0] * w for _ in range(16)]
    legs = max(3, h // 4)
    for y in range(h):
        for x in range(w):
            if y >= h - legs:                         # the legs, near the ends
                c = 3 if x in (2, 3, w - 4, w - 3) else 0
            elif y in (0, h - legs - 1) or x in (0, w - 1):
                c = 3                                 # the board's black edge
            else:
                c = 1 if ((x + y) // s) % 2 == 0 else 3
            img[16 - h + y][x] = c                    # bottom-aligned in the 8x16 objects
    return img


def mouth_tiles():
    """Left halves only; the rest is mirrored.  The tunnel mouth's two smaller sizes, then
    the barricade's two (in the slots its third size had)."""
    out = bytearray()
    for img, w in [(mouth_image(w, h), w) for w, h in MOUTH_SIZES[:2]] + [(barrier_image(w, h, s), w) for w, h, s in BARRIER_SIZES]:
        for col in range((w // 8 + 1) // 2):
            out += pack_object([r[col * 8:col * 8 + 8] for r in img])
    assert len(out) == 12 * 16, "the object tiles must keep their places"
    return bytes(out)


def dist_to_line():
    """Distance ahead (in steps of 8 units) -> ground line d it appears on (255 = behind us)."""
    out = []
    for i in range(256):
        d = int(round(DEPTH / (i * 8 + 4)))
        out.append(d if d <= GROUND else 255)
    return out


def lane_offsets():
    """Ground line d -> how far the lane centre is from the road centre there, in pixels."""
    return [int(round(LANE * d / GROUND)) & 255 for d in range(128)]


def tunnel_pal_tables():
    """Inside the tunnel: black walls with ribs of light sweeping past, same road."""
    a = [0 if i % 64 < 6 else (2 if i % 64 < 10 else 3) for i in range(256)]
    b = [1 if i % 64 < 6 else 3 for i in range(256)]
    tabs = []
    for name, win in (("TNear0", 1), ("TNear1", 5), ("TNear2", 11), ("TNear3", 21)):
        sa, sb = smooth(a, win), smooth(b, win)
        tabs.append((name, [bgp(3, 1, sa[i], sb[i]) for i in range(256)]))
    tabs.append(("TFar", [bgp(3, 1, 3, 3)] * 256))
    return tabs


def water_pal_tables():
    """A causeway over dark water: flat dark blocks with glints of light running past."""
    a = [1 if i % 48 < 2 else (2 if i % 48 < 5 else 3) for i in range(256)]
    b = [1 if (i + 20) % 96 < 2 else 2 for i in range(256)]
    tabs = []
    for name, win in (("WNear0", 1), ("WNear1", 5), ("WNear2", 11), ("WNear3", 21)):
        sa, sb = smooth(a, win), smooth(b, win)
        tabs.append((name, [bgp(3, 1, sa[i], sb[i]) for i in range(256)]))
    tabs.append(("WFar", [bgp(3, 1, 3, 2)] * 256))
    return tabs


def field_pal_tables():
    """Wheat: pale fields with rows flowing past, dark soil between."""
    a = [2 if i % 16 < 2 else 0 for i in range(256)]
    b = [0 if i % 32 < 4 else 1 for i in range(256)]
    tabs = []
    for name, win in (("FNear0", 1), ("FNear1", 5), ("FNear2", 11), ("FNear3", 21)):
        sa, sb = smooth(a, win), smooth(b, win)
        tabs.append((name, [bgp(2, 1, sa[i], sb[i]) for i in range(256)]))
    tabs.append(("FFar", [bgp(2, 1, 0, 1)] * 256))
    return tabs


def sky_flash(mood):
    """Two brighter skies for the flash when a boost fires: white, then light grey.  In the glow
    everything but the buildings goes; in the far city, its sky."""
    band = ROW_PALS[mood][2] & ~3
    return [bgp(0, 3, 1, 2), bgp(0, 3, 0, 0), band] + [bgp(1, 3, 0, 2), bgp(1, 3, 1, 1), band | 1]


def darker(v, n):
    """A BGP value with every colour n shades darker."""
    return bgp(*[min(3, ((v >> (i * 2)) & 3) + n) for i in range(4)])


def with_fades(data):
    """A table followed by the same table one and two shades darker, for fading out."""
    return [darker(v, n) for n in (0, 1, 2) for v in data]


def shear_tables():
    """Camera moved sideways: lines slide in proportion to how near they are."""
    return [[int(round(s * d / GROUND)) & 255 for d in range(1, GROUND + 1)]
            for s in range(-SHEAR_SPAN, SHEAR_SPAN + 1)]


# ----------------------------------------------------------------------------------------
OBJ_RESERVE = 32        # tiles kept free for sprites at the end of the $8000 block


# Status bar glyphs: colour 2 is white, 1 dark grey, 0 black under HUD_BGP.
HUD_BGP = bgp(3, 2, 0, 1)
FONT = {
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "2": (".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
    "3": ("####.", "....#", "....#", ".###.", "....#", "....#", "####."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": (".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "..#..", "..#..", "..#..", "..#.."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "SLASH": ("....#", "....#", "...#.", "..#..", ".#...", "#....", "#...."),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
}
MENU_FONT = dict(FONT)
MENU_FONT.update({
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": (".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".###."),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": (".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "J": ("..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "N": ("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    "Q": (".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "V": ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    "0": (".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."),
    ">": ("#....", ".#...", "..#..", "...#.", "..#..", ".#...", "#...."),
    "-": (".....", ".....", ".....", "#####", ".....", ".....", "....."),
    " ": (".....",) * 7,
})
MENU_CHARS = " ABCDEFGHIKLMNOPRSTUVWXY>-"     # (only the letters the menu uses)


def menu_glyph(ch):
    """The menu's letters: colour 3 on colour 0.  They borrow the sky's tile slots."""
    data = bytearray()
    rows = MENU_FONT[ch] + (".....",)
    for row in rows:
        bits = 0
        for x, c in enumerate(row):
            if c == "#":
                bits |= 0x40 >> x
        data += bytes((bits, bits))
    return bytes(data)


HUD_ORDER = ["BLANK", "1", "2", "3", "4", "5", "6", "7", "8", "P", "L", "SLASH", "O", "U", "T", "A",
             "FULL", "HALF", "EMPTY"]
# The taller bar's top row: an energy gauge the width of the screen.  A tile is 4 of the car's
# 64 energy: BAR0..BAR4 are lit that many quarters.  (Never lent to the painted place.)
# (BORDER=2: the same tiles are the status bar's four cells of energy, each 16 of it.)
BAR_TILES = ["BARL", "BAR0", "BAR1", "BAR2", "BAR3", "BAR4", "BARR"] if BORDER else []
HUD_ORDER += BAR_TILES


def bar_glyph(name):
    """Colour numbers as hud_glyph: 2 white, 3 light grey, 1 dark grey, 0 black (HUD_BGP); on a
    Game Boy Color the gauge has a palette of its own, 2 and 3 its light (fzero.asm)."""
    px = [[0] * 8 for _ in range(8)]
    if name == "BARL":                            # a bolt, and the gauge's end
        for y, row in enumerate(("........", "...##..#", "..##...#", ".####..#", "..##...#", ".##....#", ".#.....#", "........")):
            for x, c in enumerate(row):
                px[y][x] = 2 if c == "#" and x < 7 else 1 if c == "#" else 0
    elif name == "BARR":
        for y in range(1, 7):
            px[y][0] = 1
    else:
        lit = 2 * int(name[3])
        for x in range(8):
            px[1][x] = px[6][x] = 1               # the tube
            for y in range(2, 6):
                if x < lit:
                    px[y][x] = 2 if y < 4 else 3  # lit: bright above, deeper below
                else:
                    px[y][x] = 1 if (x + y) % 4 == 0 else 0   # empty: a faint weave
    return px


def hud_glyph(name):
    px = [[0] * 8 for _ in range(8)]
    if name in BAR_TILES:
        px = bar_glyph(name)
    elif name in FONT:
        for y, row in enumerate(FONT[name]):
            for x, c in enumerate(row):
                if c == "#":
                    px[y][1 + x] = 2
    elif name != "BLANK":                         # a cell of the health bar
        lit = {"FULL": 7, "HALF": 4, "EMPTY": 0}[name]
        for y in range(1, 7):
            for x in range(7):
                px[y][x] = 2 if x < lit else 1
    data = bytearray()
    for row in px:
        lo = hi = 0
        for v in row:
            lo = (lo << 1) | (v & 1)
            hi = (hi << 1) | (v >> 1)
        data += bytes((lo, hi))
    return bytes(data)


def cut_tiles(pixels, ty0, ty1, bends, sky=False):
    """Tile rows ty0..ty1-1 of a picture -> tile data per map slot (None = never on screen)."""
    slots = []
    for ty in range(ty0, ty1):
        for tx in range(32):
            need = sky
            for y in range(ty * 8, ty * 8 + 8):
                if need or y < HORIZON:
                    need = True
                    break
                if y >= HUD_LINE:                 # behind the status bar
                    break
                d = y - HORIZON + 1
                reach = abs(VIEW_X - bends[0][d - 1]) + int(SHEAR_MAX * d / GROUND + 1)
                if tx * 8 + 7 >= VIEW_X - reach and tx * 8 <= VIEW_X + 159 + reach:
                    need = True
                    break
            if not need:
                slots.append(None)
                continue
            data = bytearray()
            for y in range(ty * 8, ty * 8 + 8):
                lo = hi = 0
                for x in range(tx * 8, tx * 8 + 8):
                    v = pixels[y - ty0 * 8][x]
                    lo = (lo << 1) | (v & 1)
                    hi = (hi << 1) | (v >> 1)
                data += bytes((lo, hi))
            slots.append(bytes(data))
    return slots


SKY_ROWS = HORIZON // 8         # tile rows of sky
SPLIT_ROW = 8                   # first tile row drawn from the $9000 block: line 64, which the
                                # HBlank handler can spot with a single mask (see fzero.asm)


def build():
    """Draw everything, cut it into tiles and spread those over the three VRAM blocks.

    The background can only name 256 tiles at once, but LCDC bit 4 picks which block tile
    numbers 0-127 come from.  Flipping it part way down the screen gives the picture up to
    384 tiles: block $8000 for the upper part, $9000 for the lower part, and $8800
    (numbers 128-255) visible to both.

    The ground is the same on every track and is placed first, always in the same tiles.
    Whatever is left of the upper and shared blocks is the "sky slots": each track's skyline
    is loaded into them, and so is the menu's lettering.
    """
    bends = bend_tables()
    ground = [ground_row(d) for d in range(1, GROUND + 1)]
    gslots = cut_tiles(ground, SKY_ROWS, 18, bends)          # tile rows 5..17
    glyphs = {name: hud_glyph(name) for name in HUD_ORDER}   # the status bar: lower tiles

    ntop = (SPLIT_ROW - SKY_ROWS) * 32
    gtop = {t for t in gslots[:ntop] if t}
    bot = {t for t in gslots[ntop:] if t} | set(glyphs.values())
    cap_top = 128 - OBJ_RESERVE
    only_gtop, only_bot = sorted(gtop - bot), sorted(bot - gtop)
    blk9000 = only_bot[:128]
    blk8000 = only_gtop[:cap_top]
    blk8800 = sorted(gtop & bot) + only_bot[128:] + only_gtop[cap_top:]
    sky_slots = list(range(len(blk8000), cap_top)) + list(range(128 + len(blk8800), 256))
    print(f"gen_gfx: ground {len(blk8000)} upper + {len(blk9000)} lower + {len(blk8800)} shared"
          f" tiles; {len(sky_slots)} slots left for a skyline")

    def top_id(t):
        return 128 + blk8800.index(t) if t in blk8800 else blk8000.index(t)

    tilemap = []
    for i, t in enumerate(gslots):
        if t is None:
            tilemap.append(0)
        elif i < ntop:
            tilemap.append(top_id(t))
        else:
            tilemap.append(128 + blk8800.index(t) if t in blk8800 else blk9000.index(t))
    hud = {name: 128 + blk8800.index(t) if t in blk8800 else blk9000.index(t)
           for name, t in glyphs.items()}

    skies = {}
    map_rows = SKY_TOP // 8                       # (of the sky's picture: above the sky)
    map_ids = [MAP_TILE + r * 20 + c % 20 for r in range(MAP_LINES // 8) for c in range(32)]
    for name in SKYLINE_NAMES:
        px = sky_pixels(name)
        slots = cut_tiles(px[SKY_TOP:], map_rows, SKY_ROWS, bends)
        band = cut_tiles(px[HORIZON:], SKY_ROWS, SKY_END // 8, bends, sky=True)
        band_tiles = sorted(set(band))
        assert len(band_tiles) <= 32, f"{name}: far city has {len(band_tiles)} tiles"
        reach = set(blk8000) | set(blk8800)
        new = sorted(set(slots) - reach)
        merged = 0
        while len(new) > len(sky_slots):          # over budget: the two most alike become one
            px = {t: [((t[2 * y] >> (7 - x)) & 1) | (((t[2 * y + 1] >> (7 - x)) & 1) << 1)
                      for y in range(8) for x in range(8)] for t in new}
            uses = {t: slots.count(t) for t in new}
            d, keep, drop = min((sum(a != b for a, b in zip(px[t], px[u])), t, u)
                                for i, t in enumerate(new) for u in new[i + 1:])
            if uses[drop] > uses[keep]:
                keep, drop = drop, keep
            if d > 2:
                break
            slots = [keep if t == drop else t for t in slots]
            new.remove(drop)
            merged += 1
        if merged:
            print(f"gen_gfx: skyline {name}: {merged} tile(s) merged into a near twin")
        if len(new) > len(sky_slots):
            sys.exit(f"skyline {name}: {len(new)} tiles, only {len(sky_slots)} slots")
        ids = {t: sky_slots[i] for i, t in enumerate(new)}
        skymap = map_ids + [ids[t] if t in ids else top_id(t) for t in slots] + \
            [BAND_TILE + band_tiles.index(t) for t in band]
        skies[name] = (new, skymap, band_tiles)
        print(f"gen_gfx: skyline {name}: {len(new)} tiles, far city {len(band_tiles)}")
    return {"bends": bends, "blocks": (blk8000, blk9000, blk8800), "tilemap": tilemap,
            "hud": hud, "sky_slots": sky_slots, "skies": skies}


def slot_blobs(tiles, sky_slots):
    """Tile data in sky-slot order, split into the part for $8000 and the part for $8800."""
    n8000 = sum(1 for s in sky_slots if s < 128)
    return b"".join(tiles[:n8000]), b"".join(tiles[n8000:])


# The end of a race: your place painted onto the road ahead, in perspective, as road markings
# are (fzero.asm Finale), the skyline left as it is.  The tiles for it are the status bar's
# letters, digits and health cells (the bar is blank meanwhile), and the ground tiles of the
# patch that are seen nowhere else, painted where they are.
RESULT_ROW, RESULT_COL, RESULT_W, RESULT_H = 10, 12, 8, 4      # tile rows 10-13 (lines 80-111)
RESULT_BAR = 0
RESULT_TEXTS = ["1ST", "2ND", "3RD", "4TH", "5TH", "6TH", "7TH", "8TH", "OUT"]
SCRN0, SCRN1 = 0x9800, 0x9C00
HUD_MAP = SCRN0                 # the status bar: the window's row 0 (the sky has $9C00)
HUD_INFO = HUD_MAP + 32 * (BORDER == 1)    # its row of place, lap and speed (the gauge above it, if any)
RESULT_MARGIN = 1                                              # pixels clear at the near edge
FONT4 = {     # 4x5, chunky: the letters are only 30-odd lines tall and 60 pixels across
    "1": ".##. ###. .##. .##. ####", "2": "###. ...# .##. #... ####", "3": "###. ...# .##. ...# ###.",
    "4": "#..# #..# #### ...# ...#", "5": "#### #... ###. ...# ###.", "6": ".##. #... ###. #..# .##.",
    "7": "#### ...# ..#. .#.. .#..", "8": ".##. #..# .##. #..# .##.", "S": ".### #... .##. ...# ###.",
    "T": "#### .##. .##. .##. .##.", "N": "#..# ##.# #.## #..# #..#", "D": "###. #..# #..# #..# ###.",
    "R": "###. #..# ###. #.#. #..#", "H": "#..# #..# #### #..# #..#", "O": ".##. #..# #..# #..# .##.",
    "U": "#..# #..# #..# #..# .##.",
}


def result_patch(art, text):
    """The place painted on the road: like real road markings, stretched along the road so that
    each row of the letters gets the same share of the screen's lines; across, in perspective,
    as wide as the patch of tiles allows at its near edge.  -> 32 tiles, row by row."""
    blk8000, blk9000, blk8800 = art["blocks"]
    tm = art["tilemap"]

    def ground_tile(row, col):
        tid = tm[(row - SKY_ROWS) * 32 + col]
        t = (blk9000[tid] if tid < 128 else blk8800[tid - 128]) if row >= SPLIT_ROW else \
            (blk8000[tid] if tid < 128 else blk8800[tid - 128])
        return [[((t[2 * y] >> (7 - x)) & 1) | (((t[2 * y + 1] >> (7 - x)) & 1) << 1) for x in range(8)] for y in range(8)]

    top, lines = RESULT_ROW * 8, RESULT_H * 8 - 1               # (a line clear below)
    d_near = top + lines - 1 - HORIZON + 1
    room = min(CX - RESULT_COL * 8, (RESULT_COL + RESULT_W) * 8 - CX) - RESULT_MARGIN
    half = room * GROUND / d_near                               # world units either side
    out = []
    if True:
        cols = 5 * len(text) - 1
        mark = [[False] * cols for _ in range(5)]
        for k, ch in enumerate(text):
            for r, row in enumerate(FONT4[ch].split()):
                for c, v in enumerate(row):
                    mark[r][k * 5 + c] = v == "#"
        for tr in range(RESULT_H):
            for tc in range(RESULT_W):
                pix = ground_tile(RESULT_ROW + tr, RESULT_COL + tc)
                for y in range(8):
                    line = (RESULT_ROW + tr) * 8 + y
                    d = line - HORIZON + 1
                    gr = (line - top) * 5 // lines if top <= line < top + lines else -1
                    for x in range(8):
                        u = ((RESULT_COL + tc) * 8 + x + 0.5 - CX) * GROUND / d
                        gc = int((u + half) / (2 * half) * cols) if -half <= u < half else -1
                        if gr >= 0 and 0 <= gc < cols and mark[gr][gc]:
                            pix[y][x] = 0
                data = bytearray()
                for row in pix:
                    lo = hi = 0
                    for v in row:
                        lo = (lo << 1) | (v & 1)
                        hi = (hi << 1) | (v >> 1)
                    data += bytes((lo, hi))
                out.append(bytes(data))
    return out


def result_scripts(art):
    """For each of RESULT_TEXTS, what Finale writes to VRAM, a piece a frame: records of
    (address, length, bytes), a zero length to end.  First the status bar goes blank, then
    the letters go into the bar's tiles, the patch of the road's tilemap is pointed at them,
    and last the patch's own unshared tiles are painted where they are.  Unpaint copies the
    tiles back from ROM.  -> a table of offsets (dw, one per text), then the scripts."""
    blk8000, blk9000, blk8800 = art["blocks"]
    tm, hud = art["tilemap"], art["hud"]
    lower_rows = range((SPLIT_ROW - SKY_ROWS) * 32, len(tm))
    use_low = {}                                  # ids < 128 in the lower rows ($9000 block)
    use_shared = {}                               # ids >= 128 anywhere: ground, any skyline
    for i, t in enumerate(tm):
        if t >= 128:
            use_shared[t] = use_shared.get(t, 0) + 1
        elif i in lower_rows:
            use_low[t] = use_low.get(t, 0) + 1
    for _, skymap, _band in art["skies"].values():
        for t in skymap:
            if t >= 128:
                use_shared[t] = use_shared.get(t, 0) + 1
    # Borrowed first: shared sky slots no skyline (nor the menu's lettering) ever fills, so
    # nothing on screen uses them; then, if those run out, the status bar's tiles (the bar
    # blank meanwhile).
    used_sky = max([len(new) for new, _, _band in art["skies"].values()] + [len(MENU_CHARS)])
    idle_sky = [t for t in art["sky_slots"][used_sky:] if t >= 128]
    bar = [hud[n] for n in HUD_ORDER if n != "BLANK" and n not in BAR_TILES]
    assert all(t < 128 and t not in use_low for t in bar), "a status bar tile is ground too"
    spare = idle_sky + bar
    lone = lambda t: (use_shared.get(t, 0) if t >= 128 else use_low.get(t, 0)) == 1 and t not in spare

    def vram(t):
        return 0x8800 + (t - 128) * 16 if t >= 128 else 0x9000 + t * 16

    def record(addr, data):
        assert 0 < len(data) <= 32
        return bytes((addr & 255, addr >> 8, len(data))) + bytes(data)

    scripts = []
    for text in RESULT_TEXTS:
        tiles = result_patch(art, text)
        free = list(spare)
        ids, borrowed, in_place = [], [], []
        where = [tm[(RESULT_ROW + k // RESULT_W - SKY_ROWS) * 32 + RESULT_COL + k % RESULT_W] for k in range(len(tiles))]
        painted = {t for k, t in enumerate(where) if lone(t) and tiles[k] != (blk9000[t] if t < 128 else blk8800[t - 128])}
        # a tile the ground already has, untouched by the painting, serves as it is (all black,
        # say, inside a stroke); so does one already made for this word
        have = {}
        for t, data in list(enumerate(blk9000)) + [(128 + i, d) for i, d in enumerate(blk8800)]:
            if t not in painted and t not in spare:
                have.setdefault(data, t)
        for k, new in enumerate(tiles):
            t = where[k]
            old = blk9000[t] if t < 128 else blk8800[t - 128]
            if new == old:
                ids.append(t)
            elif t in painted:
                ids.append(t)
                in_place.append(record(vram(t), new))
            elif new in have:
                ids.append(have[new])
            else:
                assert free, f"{text}: not enough of the status bar's tiles"
                s_ = free.pop(0)
                ids.append(s_)
                have[new] = s_
                borrowed.append(record(vram(s_), new))
        out = b"".join(borrowed)
        if set(bar) & set(spare) - set(free):          # (the bar's tiles borrowed: blank it first)
            out = record(HUD_INFO, [hud["BLANK"]] * 20) + out
        for r in range(RESULT_H):
            out += record(SCRN0 + (RESULT_ROW + r) * 32 + RESULT_COL, ids[r * RESULT_W:(r + 1) * RESULT_W])
        scripts.append(out + b"".join(in_place) + bytes((0, 0, 0)))
    global RESULT_BAR
    RESULT_BAR = int(any(sc[:2] == bytes((HUD_INFO & 255, HUD_INFO >> 8)) for sc in scripts))
    table, at = bytearray(), 2 * len(scripts)
    for sc in scripts:
        table += bytes((at & 255, at >> 8))
        at += len(sc)
    return bytes(table) + b"".join(scripts)


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    art = build()
    bends, blocks, hud, sky_slots = art["bends"], art["blocks"], art["hud"], art["sky_slots"]

    def put(name, data):
        with open(os.path.join(out, name), "wb") as f:
            f.write(bytes(data))

    for name, blk in zip(("tiles8000.bin", "tiles9000.bin", "tiles8800.bin"), blocks):
        put(name, b"".join(blk))
    put("map.bin", art["tilemap"])                # tile rows 5..17: the ground
    put("result.bin", result_scripts(art))        # the places painted on the road (Finale)
    for name in SKYLINE_NAMES:
        tiles, skymap, band = art["skies"][name]
        lo, hi = slot_blobs(tiles, sky_slots)
        put(f"sky_{name}_8000.bin", lo)
        put(f"sky_{name}_8800.bin", hi)
        put(f"sky_{name}_map.bin", skymap)
        put(f"sky_{name}_bgp.bin", with_fades(sky_bgp(SKY_MOOD[name])) + sky_flash(SKY_MOOD[name]))
        put(f"sky_{name}_band.bin", b"".join(band) + bytes(16 * (32 - len(band))))
    lo, hi = slot_blobs([menu_glyph(c) for c in MENU_CHARS], sky_slots)
    put("font_8000.bin", lo)
    put("font_8800.bin", hi)
    objs = (car_tiles() + mouth_tiles() + b"".join(pack_object(o) for o in small_car_objects())
            + b"".join(pack_object(o) for o in dirt_objects()) + hero_tiles()[:32])
    assert len(objs) == OBJ_RESERVE * 16, len(objs) // 16    # (the last two: the player's car)
    put("car.bin", objs)
    put("heroes.bin", hero_tiles())
    put("rlane.bin", rival_lane_tables())
    put("dist.bin", dist_to_line())
    put("lane.bin", lane_offsets())
    put("bend.bin", [v for row in bends for v in row])
    put("shear.bin", [v for row in shear_tables() for v in row])
    tabs = pal_tables() + tunnel_pal_tables() + water_pal_tables() + field_pal_tables()
    for name, data in tabs:
        put("pal_" + name.lower() + ".bin", with_fades(data))

    with open(os.path.join(out, "consts.inc"), "w") as f:
        f.write("; generated by gen_gfx.py\n")
        f.write(f"DEF HORIZON EQU {HORIZON + SHIFT}\nDEF GROUND_LINES EQU {GROUND}\n")
        f.write(f"DEF VISIBLE_D EQU {VISIBLE}\nDEF HUD_LINE EQU {HUD_LINE + SHIFT}\nDEF BORDER EQU {BORDER}\n")
        f.write(f"DEF FARON EQU {int(os.environ.get('FARON', '1'))}   ; make FARON=1 (render.asm FarOn)\n")
        f.write(f"DEF PHYS EQU {int(os.environ.get('PHYS', '60'))}   ; make PHYS=30 (fzero.asm MainLoop)\n")
        f.write(f"DEF SHORT EQU {int(BORDER != 0)}   ; 80 ground lines on screen, not 88\n")
        f.write(f"DEF BAR2 EQU {int(BORDER == 1)}    ; the status bar two rows: the gauge above\n")
        f.write(f"DEF TALLMAP EQU {int(BORDER == 2)} ; the course map three tile rows\n")
        f.write(f"DEF SKY_STATIC EQU {SKY_STATIC + SHIFT}\nDEF HUD_BGP EQU {HUD_BGP}\n")
        f.write(f"DEF SKY_END EQU {SKY_END + SHIFT}\nDEF MAP_LINES EQU {MAP_LINES}\nDEF MAP_TILES EQU {MAP_TILES}\n")
        f.write(f"DEF MAP_TILE EQU {MAP_TILE}\nDEF BAND_TILE EQU {BAND_TILE}\nDEF MAP_BGP EQU {MAP_BGP}\n")
        f.write(f"DEF SKY_PALS EQU 3   ; sky palettes a table has: rows 2-3, the glow, the far city\n")
        f.write("MACRO MAP_FADES\n    db " + ", ".join(str(darker(MAP_BGP, n)) for n in range(3)) + ", $FF\nENDM\n")
        f.write(f"DEF BEND_LEVELS EQU {LEVELS}\nDEF VIEW_X EQU {VIEW_X}\n")
        f.write(f"DEF SPLIT_LINE EQU {SPLIT_ROW * 8}\nDEF CAR_TILE EQU {128 - OBJ_RESERVE}\n")
        f.write(f"DEF SHEAR_MAX EQU {SHEAR_MAX}\nDEF ROAD_HALF EQU {ROAD}\n")
        f.write(f"DEF LANE_X EQU {LANE}\n")
        f.write(f"DEF INNER_LANE_X EQU {RIVAL_LANES[1]}  ; where patches are drawn (RivalLanes, lane 1)\n")
        f.write(f"DEF SHEAR_SPAN EQU {SHEAR_SPAN}\n")
        f.write(f"DEF SKY_8000_FIRST EQU {sky_slots[0]}\n")
        f.write(f"DEF SKY_8800_FIRST EQU {next(s for s in sky_slots if s >= 128) - 128}\n")
        f.write(f"DEF SKY_MAP_BYTES EQU {SKY_ROWS * 32}\nDEF SKY_ROWS_TOP EQU {SHIFT // 8}   ; tile rows the sky is down its map\n")
        f.write(f"DEF RESULT_ROW EQU {RESULT_ROW}\nDEF RESULT_COL EQU {RESULT_COL}\n")
        f.write(f"DEF RESULT_W EQU {RESULT_W}\nDEF RESULT_H EQU {RESULT_H}\nDEF RESULT_TEXTS EQU {len(RESULT_TEXTS)}\n")
        f.write(f"DEF NUM_CARS EQU {len(CARS)}\n")
        f.write(f"DEF RESULT_BAR EQU {RESULT_BAR}   ; the painted place borrows the status bar's tiles\n")
        for name in HUD_ORDER:
            f.write(f"DEF HUD_{name} EQU {hud[name]}\n")
        for i, ch in enumerate(MENU_CHARS):       # so that  db "TEXT"  gives menu tiles
            f.write(f'CHARMAP "{ch}", {sky_slots[i]}\n')
        f.write(f"DEF SPAWN_DIST EQU {SPAWN_DIST}\nDEF CAR_D EQU {CAR_D}\n")
        f.write(f"DEF MOUTH_D2 EQU {MOUTH_FROM[1]}\nDEF MOUTH_D3 EQU {MOUTH_FROM[2]}\n")
        f.write(f"DEF RIVAL_D16 EQU {RIVAL_FROM[0]}\nDEF RIVAL_D12 EQU {RIVAL_FROM[1]}\n")
        f.write(f"DEF RIVAL_D8 EQU {RIVAL_FROM[2]}\nDEF RIVAL_D4 EQU {RIVAL_FROM[3]}\n")
        f.write("MACRO RIVAL_LANE_U\n    db " + ", ".join(map(str, RIVAL_LANES)) + "\nENDM\n")
        # The per-line fill is unrolled: each line's depth is a constant in the code.
        phase = row_phase()
        f.write("MACRO FILL_ALL_BANDS\n")
        for k, (lo, hi, name, coarse) in enumerate(BANDS):
            if hi < SKY_END - HORIZON + 1:
                continue                          # (behind the far city)
            f.write("    LINK_PUMP\n")
            f.write(f"    FILL_BAND {k}, {1 if coarse else 0}\n")
            for d in range(max(lo, SKY_END - HORIZON + 1), min(hi, VISIBLE) + 1):
                f.write(f"    FILL_LINE {phase[HORIZON + d - 1]}\n")
        f.write("ENDM\n")
        f.write("MACRO BAND_TABLES  ; \\1 = prefix of a scenery's palette tables, far band first\n    db "
                + ", ".join(f"HIGH(Pal\\1{'Far' if coarse else name})" for _, _, name, coarse in BANDS) + "\nENDM\n")


if __name__ == "__main__":
    main()
