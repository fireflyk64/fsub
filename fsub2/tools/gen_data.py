#!/usr/bin/env python3
"""Graphics and lookup tables for fsub2, from design/art.  Writes build/*.bin and build/data.inc.

Also importable: the reference renderer (tools/ref.py) uses the same finalize tables.
"""
import math
import os
import sys

import numpy as np
from PIL import Image

from common import (A_SCALE, BUILD, CELLS, D_END, D_TOP, DESIGN, H, HORIZON_Y, STEP_RAD,
                    SUBS, THETA_MAX, load_tracks, chunk_levels)
import road

# DMG=1: the original Game Boy's build (build/dmg): 384 tiles in all, one background palette
# register, two sprite palettes.  Its ground is the same picture with like tiles merged.
DMG = bool(os.environ.get("DMG"))
if DMG:
    BUILD = os.path.join(BUILD, "dmg")
# DMG: the ground's lines from this depth down are set two at a time (src/main.asm D_SPLIT):
# the second of a pair has the first's scroll, and so shows the next row of the picture
DMG_SPLIT = int(os.environ.get("DMG_SPLIT", "8"))

GROUND_ROWS = 104
ADJ_PAGE = 0x40 - (road.C_RANGE + 1)  # the turn tables fill the top of bank 0
ROT_PAGE = ADJ_PAGE - SUBS - SUBS // 2
FULL_Y = 104                      # map row that is road from edge to edge
NONE_Y0 = 105                     # 7 map rows of ground with no road, far to near
NONE_DEPTHS = (60, 64, 68, 72, 76, 80, 85)
NONE_FROM = 60                    # nearer than this a ground row cannot hide its road: use those
NONE_SCX = 48
# A gap in the road (OLD PORT; src/objects.asm "The gap"): where in its pad's chunk it begins
# and how long it is (units), and the map rows that are the ground's over again with no road.
GAP_FROM = 96
GAP_LEN = 374                     # (even; most of the way through the chunk after the pad's)
GAP_ROW0 = 14
GAP_ROWS = 11
GAP_SCY = (GAP_ROW0 * 8 - 1 - HORIZON_Y) & 255        # (a row's line - HORIZON_Y - d)


def gap_city():
    """Per map row of the ground: how many tiles from the picture's edge are city, clear of the
    road and its kerb on every line of the row (GapRows in src/main.asm)."""
    out = []
    for r in range(GAP_ROWS):
        lo = min(row_left(m) - max(1, (m + 1) // 8) - 2 for m in range(8 * r, 8 * r + 8))
        out.append(lo // 8)
    return out


def colour_numbers(path):
    g = np.array(Image.open(path).convert("L")).astype(int)
    return (255 - g + 42) // 85       # 255 -> 0, 170 -> 1, 85 -> 2, 0 -> 3


# The glow's lines of a skyline picture (32..39) as the game shows them: the sky above passes
# into the glow by a band half way between the two, then a line of the two in a checker, in
# place of the white line the pictures have where sky and glow meet.  The glow's palette
# has that half-way colour as its colour 3 (it was white: sky_joined), so what else was
# white there, a building's lit edge, takes the buildings' shade.
def sky_picture(path, stipple=False):
    sky = colour_numbers(path)
    for y in range(32, 40):
        line = sky[y].copy()
        white = [line[x % 256] == 3 for x in range(-2, 258)]          # (white[x + 2])
        for x in range(256):
            if line[x] == 3:                          # three or more in a row: the white line
                run = (white[x + 1] and white[x + 3] or white[x] and white[x + 1]
                       or white[x + 3] and white[x + 4])
                sky[y, x] = 0 if run else 2
            if sky[y, x] == 0 and (y < 35 or y < 37 and (x + y) % 2):
                sky[y, x] = 3
    # the far band's backdrop (its lightest colour, in from the top line) is the dark at the
    # skyline's feet, not a light strip under them: the darkest for a line, a line of
    # checker, then the dark shade, and the far city stands against that
    back = np.zeros((8, 256), dtype=bool)
    todo = [(0, x) for x in range(256) if sky[40, x] == 0]
    while todo:
        y, x = todo.pop()
        if 0 <= y < 8 and not back[y, x % 256] and sky[40 + y, x % 256] == 0:
            back[y, x % 256] = True
            todo += [(y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)]
    for y in range(8):
        for x in range(256):
            if back[y, x]:
                sky[40 + y, x] = 3 if y == 0 or y == 1 and (x + y) % 2 else 2
    if stipple:                                       # (OLD PORT) the houses come up out of that
        for y, share in ((42, 2), (43, 2), (44, 3), (45, 3)):         # dark: stippled with it,
            for x in range(256):                                      # less the further down
                if sky[y, x] == 1 and ((x + y) % 2 if share == 2 else x % 2 and (x // 2 + y) % 2):
                    sky[y, x] = 2
    return sky


# ----------------------------------------------------------------------------------------
# Ground rows and the span -> scroll tables
# ----------------------------------------------------------------------------------------
def row_left(m):
    """Map x of the first road pixel of ground row m (depth d = m + 1)."""
    return int(round(128 - 84 * 160.0 * (m + 1) / H))


ROW_W = [256 - 2 * row_left(m) for m in range(GROUND_ROWS)]


def finalize_tables():
    row_n, row_c, la, ra = [], [], [], []
    # (DMG: a pair's second line shows the row after its first's, so no line is given the
    # last row of the road, the last of the road-less rows, or the row that is all road)
    last = GROUND_ROWS - 2 if DMG else GROUND_ROWS - 1
    for w in range(256):
        m = min(range(last + 1), key=lambda i: (abs(ROW_W[i] - w), i))
        row_n.append((m - HORIZON_Y) & 255)
        c = next((i for i in range(last + 1) if ROW_W[i] >= w), last)
        row_c.append((c - HORIZON_Y) & 255)
        la.append((row_left(c) + 48) & 255)
        ra.append((256 - row_left(c) + 48) & 255)
    # A line with no road on screen shows its own depth's row, slid until the row's road is
    # just off one side (far lines), or a road-less copy of a row (near lines).
    none_scy, none_l, none_r, full_scy = [], [], [], []
    for d in range(128):
        if 1 <= d < NONE_FROM:
            m = d - 1
            gap = 2 + d // 6
            none_scy.append((m - HORIZON_Y - d) & 255)
            none_l.append((256 - row_left(m) + gap) & 255)        # road off the left edge
            none_r.append((row_left(m) - gap - 160) & 255)        # road off the right edge
        else:
            k = min(range(len(NONE_DEPTHS)), key=lambda i: abs(NONE_DEPTHS[i] - d))
            if DMG:
                k = min(k, len(NONE_DEPTHS) - 2)
            none_scy.append((NONE_Y0 + k - HORIZON_Y - d) & 255)
            none_l.append(NONE_SCX)
            none_r.append(NONE_SCX)
        # (DMG: the widest row of the road, centred, fills the screen; all road comes after it)
        full_scy.append(((GROUND_ROWS - 1 if DMG else FULL_Y) - HORIZON_Y - d) & 255)
    return row_n, row_c, la, ra, none_scy, none_l, none_r, full_scy


ROW_N, ROW_C, LA, RA, NONE_SCY, NONE_L, NONE_R, FULL_SCY = finalize_tables()


def finalize(left, right):
    """Span bytes -> (SCY, SCX) for lines 8..87.  The assembly's Finalize, integer for integer."""
    out = []
    for d in range(D_TOP, D_END):
        if DMG and d > DMG_SPLIT and (d - DMG_SPLIT) % 2:
            continue                                  # (the second line of a pair has no record)
        l, r = left[d], right[d]
        if l <= 48:
            kind = "full" if r >= 208 else ("none_l" if r <= 48 else "right")
        elif r >= 208:
            kind = "none_r" if l >= 208 else "left"
        elif r <= l:
            kind = "none_r"
        else:
            kind = "centre"
        w = (r - l) & 255
        if kind == "none_l":
            out.append((NONE_SCY[d], NONE_L[d]))
        elif kind == "none_r":
            out.append((NONE_SCY[d], NONE_R[d]))
        elif kind == "full":
            out.append((FULL_SCY[d], 48 if DMG else 0))
        elif kind == "right":
            out.append(((ROW_C[w] - d) & 255, (RA[w] - r) & 255))
        elif kind == "left":
            out.append(((ROW_C[w] - d) & 255, (LA[w] - l) & 255))
        else:
            out.append(((ROW_N[w] - d) & 255, (176 - l - (w >> 1)) & 255))
    return out


def gap_chunks(track):
    """The chunks the track's gap pads are in (two at most, eight chunks apart or more: one
    is in sight at a time)."""
    t = thing_table(track)
    out = [i for i, v in enumerate(t) if v & 7 == 6]
    assert len(out) <= 2 and all(min((a - b) % 64, (b - a) % 64) >= 8 for a in out for b in out if a != b)
    return out


def gap_pick(chunks, s):
    """The gap the game goes by this frame (wGapChunk) for the car's wS: the second if the car
    is within a few chunks of it, else the first.  The assembly's UpdateObjects."""
    if not chunks:
        return None
    if len(chunks) > 1 and (chunks[1] - ((s >> 16) & 63) + 2) & 63 < 8:
        return chunks[1]
    return chunks[0]


def gap_lines(s, theta, chunk):
    """The ground lines the gap is on (first, one past the last) for the car's wS and wTheta
    (24 bits each), or None.  The assembly's GapLines, integer for integer."""
    if chunk is None:
        return None
    t = (chunk * 256 + GAP_FROM - (s >> 8)) & 0x3FFF
    if t & 0x2000:
        t -= 0x4000
    hi, lo = t >> 8, t & 255
    if not -(GAP_LEN + 208 - RIV_NEAR_Z) <= t < 896:
        return None
    th = (theta >> 8) & 0xFFFF
    h = ((th >> 8) + 32) & 255
    if h >= 64:
        return None
    c = road.COS[h * 4 + ((th & 255) >> 6)]
    zs = 208 + ((t * c) >> 8)
    ze = zs + (((GAP_LEN // 2) * c) >> 7)

    def line(z):
        if z < RIV_NEAR_Z:
            return D_END
        if z - RIV_NEAR_Z < 256:
            return min(int(round(H / z)), D_END)
        if z >= 2048:
            return D_TOP
        return max(min(int(round(H / max(8 * (z >> 3) + 4, 1))), 255), D_TOP)
    first, end = line(ze), line(zs)
    return (first, end) if end > first else None


def gap_scroll(lines, left, right, span):
    """finalize()'s lines with the gap's (span: gap_lines) put in.  The assembly's GapScroll."""
    if not span:
        return lines
    out = list(lines)
    i = -1
    for d in range(D_TOP, D_END):
        if DMG and d > DMG_SPLIT and (d - DMG_SPLIT) % 2:
            continue
        i += 1
        if not span[0] <= d < span[1]:
            continue
        l, r = left[d], right[d]
        hw = min(int(round(2 * 84 * d / 104.0)), 255) >> 1
        if l >= 49:
            mid = (l + r) >> 1 if r < 208 else l + hw
        elif 49 <= r < 208:
            mid = r - hw
        else:
            mid = None
        out[i] = (GAP_SCY, NONE_SCX if mid is None else (176 - mid) & 255)
    return out


# ----------------------------------------------------------------------------------------
# Tiles
# ----------------------------------------------------------------------------------------
def tile_bytes(px, tx, ty):
    out = bytearray()
    for y in range(ty * 8, ty * 8 + 8):
        lo = hi = 0
        for x in range(tx * 8, tx * 8 + 8):
            v = int(px[y][x])
            lo = (lo << 1) | (v & 1)
            hi = (hi << 1) | (v >> 1)
        out += bytes((lo, hi))
    return bytes(out)


class TileSet:
    """Background tiles over both VRAM banks (256 each, numbered as LCDC.4 = 0 sees them)."""

    def __init__(self):
        self.tiles = []
        self.index = {}

    def add(self, data):
        if data not in self.index:
            self.index[data] = len(self.tiles)
            self.tiles.append(data)
        return self.index[data]

    def ref(self, i, palette):
        """(tile number, attribute) for tile i."""
        return i % 256, palette | (8 if i >= 256 else 0)

    def bank(self, b):
        """4096 bytes for VRAM $8800-$97FF of bank b: tile numbers 128..255 then 0..127."""
        chunk = self.tiles[b * 256:(b + 1) * 256]
        chunk = chunk + [bytes(16)] * (256 - len(chunk))
        return b"".join(chunk[128:] + chunk[:128])


# A track's ground is the city's picture and palettes unless its skyline says otherwise.
GROUND_OF = {"rings": "moon", "plains": "grass"}
GROUNDS = ("city", "moon", "grass")


def ground_of(track):
    return GROUND_OF.get(track["skyline"], "city")


def ground_pixels(style="city"):
    g = colour_numbers(os.path.join(DESIGN, "art", "ground.png" if style == "city" else f"ground_{style}.png"))
    assert g.shape == (GROUND_ROWS, 256)
    px = np.zeros((112, 256), dtype=int)
    px[:GROUND_ROWS] = g
    px[FULL_Y] = 1
    for k, d in enumerate(NONE_DEPTHS):
        row = g[d - 1].copy()
        lo = row_left(d - 1) - max(1, d // 8) - 1
        for x in range(lo, 256 - lo):
            row[x] = g[d - 1][(x + 128) % 256]
        px[NONE_Y0 + k] = row
    return px


def result_glyphs():
    """The place past the flag (FinishSprites): 1ST .. 8TH, each three 16 x 16 glyphs (the menu's
    letters and the status bar's digits at twice the size), white with a black edge; a glyph is
    two 8 x 16 sprites, its left column's two tiles then its right's (colour 1 white, 3 black in
    the player's palette on both machines)."""
    letters = " ABCDEFGHIKLMNOPRSTUVWXY>-"
    menu = colour_numbers(os.path.join(DESIGN, "art", "menu_font.png"))[::4, ::4] > 0
    hud = colour_numbers(os.path.join(DESIGN, "art", "hud_tiles.png"))[::4, ::4] > 0

    def ink(ch):
        if ch.isdigit():
            i = HUD_ORDER.index(ch)
            return hud[(i // 16) * 8:(i // 16) * 8 + 8, (i % 16) * 8:(i % 16) * 8 + 8]
        i = letters.index(ch)
        return menu[(i // 13) * 8:(i // 13) * 8 + 8, (i % 13) * 8:(i % 13) * 8 + 8]

    out = bytearray()
    for word in ("1ST", "2ND", "3RD", "4TH", "5TH", "6TH", "7TH", "8TH"):
        for ch in word:
            g = np.kron(ink(ch), np.ones((2, 2), int)).astype(bool)
            ys, xs = np.nonzero(g)                    # centred, for a pixel of edge all round
            g = np.roll(g, ((16 - ys.max() - 1 - ys.min()) // 2, (16 - xs.max() - 1 - xs.min()) // 2), (0, 1))
            pad = np.pad(g, 1)
            edge = np.zeros_like(g)
            for dy in (0, 1, 2):
                for dx in (0, 1, 2):
                    edge |= pad[dy:dy + 16, dx:dx + 16]
            px = np.where(g, 1, np.where(edge, 3, 0))
            for tx in range(2):
                out += tile_bytes(px, tx, 0) + tile_bytes(px, tx, 1)
    assert len(out) == 8 * 3 * 64
    return bytes(out)


def sprite_tiles(name, cols=2):
    c = colour_numbers(os.path.join(DESIGN, "art", name))[::8, ::8]
    out = bytearray()
    for tx in range(cols):                      # 8x16 objects: two tiles each, top first
        out += tile_bytes(c, tx, 0) + tile_bytes(c, tx, 1)
    return bytes(out)


# ----------------------------------------------------------------------------------------
# Ground palettes: what the four colour numbers look like on a line, by depth and distance
# ----------------------------------------------------------------------------------------
# The moon's (RING ROAD): shade 2 is the dust's own (so is colour number 0 there: a lane out
# of a crater is not seen).  A pit from its near lip to its far one, by tenths of its length.
MOON_DUST = 2
MOON_PITS_A = ((32, 36), (96, 30), (160, 36), (224, 26))    # (middle, length)
MOON_PITS_B = ((32, 88), (160, 76))


def moon_strip(pits):
    """A pit from its near lip to its far one: a lit lip, the floor in the light, the far wall's
    shadow, the far lip."""
    out = [MOON_DUST] * 256
    for mid, n in pits:
        lip = 3 if n < 50 else 5
        lit = lip + (n - 2 * lip) * 2 // 5
        for i in range(n):
            out[(mid - n // 2 + i) % 256] = 0 if i < lip or i >= n - lip else 1 if i < lit else 3
    return out


# Grass (GOLD WIND): a blade's colour number is one of two sets of tufts.  A tuft from its foot
# (the near end) to its tip, which is seen against the ground behind it: the dark between two
# tufts, stem, leaf, the tip in the light.
GRASS_TUFTS_A = (40, 48, 36, 44, 52, 36)
GRASS_TUFTS_B = (48, 36, 44, 40, 36, 52)


def grass_strip(tufts, start):
    out = []
    for n in tufts:
        stem, tip = n * 3 // 10, max(5, n // 5)
        out += [3] * 5 + [2] * stem + [1] * (n - 5 - stem - tip) + [0] * tip
    assert len(out) == 256
    return out[-start:] + out[:-start] if start else out


def depth_strip(style="city"):
    """256 units of city along the direction of travel -> shade of building sets A and B."""
    if style == "moon":
        return moon_strip(MOON_PITS_A), moon_strip(MOON_PITS_B)
    if style == "grass":
        return grass_strip(GRASS_TUFTS_A, 0), grass_strip(GRASS_TUFTS_B, 22)
    a, b = [], []

    def block(dst, wall, roof, street, roof_shade, seam_shade, wall_shade=2):
        dst += [wall_shade] * wall
        for i in range(roof):
            dst.append(seam_shade if roof > 20 and roof // 2 <= i < roof // 2 + 2 else roof_shade)
        dst += [3] * street

    a += [3] * 24
    for roof in (19, 27, 27, 19, 35, 27):
        block(a, 5, roof, 8, 0, 1)
    b += [3] * 32
    for i, roof in enumerate((27, 19, 35, 19, 27, 27)):
        block(b, 5, roof, 8 if i < 5 else 0, 2, 1, 1)
    assert len(a) == 256 and len(b) == 256
    return a, b


def smooth(strip, window):
    n = len(strip)
    return [int(sum(strip[(i + k - window // 2) % n] for k in range(window)) / window + 0.5)
            for i in range(n)]


# (first d, last d, table, coarse phase)
BANDS = [(8, 11, "Far1", True), (12, 25, "Far0", True), (26, 35, "Near3", False),
         (36, 49, "Near2", False), (50, 69, "Near1", False), (70, 87, "Near0", False)]
SHADE = (31, 21, 10, 0)


def palette_tables(style="city"):
    """-> (names, tables of 256 palette ids, palette data bytes).  An id is 8 * (n + 1): the
    low byte of the palette's 8 bytes in the page-aligned PalData."""
    a, b = depth_strip(style)
    c0 = MOON_DUST if style == "moon" else 3
    raw = {}
    for name, win in (("Near0", 1), ("Near1", 5), ("Near2", 11), ("Near3", 21)):
        sa, sb = smooth(a, win), smooth(b, win)
        raw[name] = [(c0, 1, sa[i], sb[i]) for i in range(256)]
    if style == "moon":
        # far off (16 units a step): a pit is a dark line, or the dust
        def far(strip, i):
            return 3 if sum(v == 3 for v in strip[i * 16 % 256:i * 16 % 256 + 16]) >= 6 else MOON_DUST
        raw["Far0"] = [(c0, 1, far(a, i), far(b, i)) for i in range(256)]
        raw["Far1"] = [(c0, 1, MOON_DUST, far(b, i)) for i in range(256)]
    elif style == "grass":
        # far off (16 units a step): the tuft's shade there, never the dark between two
        def far(strip, i):
            return min(2, strip[(i * 16 + 8) % 256])
        raw["Far0"] = [(c0, 1, far(a, i), far(b, i)) for i in range(256)]
        raw["Far1"] = [(c0, 1, max(1, far(a, i)), max(1, far(b, i + 1))) for i in range(256)]
    else:
        raw["Far0"] = [(3, 1, 3, 3) if i % 16 == 0 else (3, 1, 1, 2) for i in range(256)]
        raw["Far1"] = [(3, 1, 1, 2) if (i // 48) % 2 == 0 else (3, 1, 2, 3) for i in range(256)]
    pals = []
    tables = {}
    for name, entries in raw.items():
        ids = []
        for e in entries:
            if e not in pals:
                pals.append(e)
            ids.append(8 * (pals.index(e) + 1))
        tables[name] = ids
    assert len(pals) <= 30, len(pals)
    data = bytearray(8)
    for e in pals:
        for s in e:
            v = SHADE[s]
            c = v | (v << 5) | (v << 10)
            data += bytes((c & 255, c >> 8))
    return tables, bytes(data).ljust(256, b"\0")


FAR_LINES = [d for lo, hi, _n, coarse in BANDS if coarse for d in range(lo, hi + 1)]
NEAR_LINES = [d for lo, hi, _n, coarse in BANDS if not coarse for d in range(lo, hi + 1)]


def flag_tables(tables):
    """For every distance driven, the palette flag of every ground line, ready to copy into
    the line buffer: a line's flag is its palette's id, or 0 if the line above loaded it.
    Far lines go by distance / 16 (rows of 32), near lines by distance (rows of 64)."""
    band = {d: (name, coarse) for lo, hi, name, coarse in BANDS for d in range(lo, hi + 1)}

    def rows(lines, width):
        out = bytearray()
        for pos in range(256):
            prev = 0
            row = bytearray()
            for d in lines:
                name, coarse = band[d]
                z = int(H / d + 0.5)
                pid = tables[name][(((z >> 4) if coarse else z) + pos) & 255]
                # (| 4: its colours 2 and 3.  DMG: every line loads its palette, one byte)
                row.append((pid | 4) if (pid != prev or DMG) else 0)
                prev = pid
            out += row.ljust(width, b"\0")
        return bytes(out)

    return rows(FAR_LINES, 32), rows(NEAR_LINES, 64)


# ----------------------------------------------------------------------------------------
# Grass in the wind (GOLD WIND): the cells of the ground's map that are grass and nothing
# else, and what is written to them, a few a frame (src/main.asm GrassStep)
# ----------------------------------------------------------------------------------------
# A cell's blades lean right as drawn, left if the cell is mirrored.  Left alone half the cells
# are mirrored, by no rule.  A gust is a band that crosses the map with the wind, the far rows
# first: in its head the blades lean with the wind and are lit (the Color: palette 1), behind
# it they spring back the other way for a moment.  Between gusts a cell here and there stirs.
# The script goes round with the car's own gusts (src/drive.asm: a second on, a second off):
# the band is seen coming across the far field just before the car is pushed.
GRASS_FILES = {}
GRASS_HEAD, GRASS_TAIL = (2, 0) if DMG else (3, 2)
GRASS_MOST = 14 if DMG else 20        # cells written in a step at most (the rest wait a step):
#                                       on the original Game Boy 14 cost 1,000 dots of the vertical
#                                       blank's 4,560, of which the status bar may need 2,200


def grass_cells():
    """(ty, tx) of the map's cells with no pixel of the road or its kerb, in the rows shown."""
    out = []
    for ty in range(1, 13):
        lo = min(max(0, row_left(m) - max(1, (m + 1) // 8) - 3) for m in range(ty * 8, ty * 8 + 8))
        out += [(ty, tx) for tx in range(32) if tx * 8 + 8 <= lo or tx * 8 >= 256 - lo]
    return out


def grass_calm(ty, tx):
    """1: the cell is mirrored when no wind is on it."""
    return ((tx * 11 + ty * 5 + (tx * ty) // 2) * 2246822519 >> 9) & 1


def grass_script(vals):
    """vals[(ty, tx)] = what to write to the cell for its blades to lean (right, left, right
    in a gust, left in a gust).  -> the two scripts (the wind to the right, to the left): for
    each step a count, then (address low, high, value) for each cell that changes.  A script
    ends as it began: every cell as grass_calm has it."""
    import random
    steps, speed, lag = (64, 0.75, 1) if DMG else (128, 0.5, 2)
    life = int(math.ceil((32 + GRASS_HEAD + GRASS_TAIL) / speed))
    t0 = steps - life - lag * 11 - 4
    assert t0 > 0
    rnd = random.Random(7)
    cells = sorted(vals)
    stir = {}                                         # (cell, step): it leans the other way
    for t in range(2, steps - 14):
        for _ in range(1 if DMG or t % 2 else 2):
            c = rnd.choice(cells)
            for k in range(rnd.randint(4, 6) if DMG else rnd.randint(7, 12)):
                stir[c, t + k] = 1

    def state(c, t, wind):
        ty, tx = c
        calm = grass_calm(ty, tx)
        u = t - t0 - lag * (ty - 1) - (ty & 1 if not DMG else 0)
        if 0 <= u < life:
            back = int(u * speed) - (tx if wind > 0 else 31 - tx)
            if 0 <= back < GRASS_HEAD:
                return 2 if wind > 0 else 3
            if GRASS_HEAD <= back < GRASS_HEAD + GRASS_TAIL:
                return 1 if wind > 0 else 0
        return calm ^ stir.get((c, t), 0)

    out, most = [], 0
    for wind in (1, -1):
        script = bytearray()
        now = {c: grass_calm(*c) for c in cells}
        for t in range(1, steps + 1):                 # (step 0 of the next round is as step 0)
            put = []
            for c in cells[t * 37 % len(cells):] + cells[:t * 37 % len(cells)]:
                st = state(c, t % steps, wind)
                if st != now[c] and len(put) < 3 * GRASS_MOST:
                    now[c] = st
                    a = 0x9800 + c[0] * 32 + c[1]
                    put += [a & 255, a >> 8, vals[c][st]]
            most = max(most, len(put) // 3)
            script += bytes([len(put) // 3]) + bytes(put)
        assert all(now[c] == grass_calm(*c) for c in cells)
        out.append(bytes(script))
    print(f"gen_data: grass: {len(cells)} cells, {len(out[0])} + {len(out[1])} bytes, "
          f"at most {most} cells a step")
    return out


TRK_SIZE = 9984 + 1280 + 64 + 64 + 256 + 64
SCENERY_SETS = {0: ("city", "underpass", "water"), 1: ("fields", "underpass", "city"),
                2: ("city", "underpass", "lava")}


# The moon's ground in grey: a pit's floor in the light is paler than the road, to be told from
# it.  Its lava: the lanes run with it (dim: the road must still be seen), the pits are pools.
MOON_GREY = {31: 31, 21: 27, 10: 10, 0: 0}
MOON_LAVA_GREY = {31: 2, 21: 27, 10: 13, 0: 31}
MOON_LAVA = {31: (6, 1, 2), 21: (31, 17, 2), 10: (21, 6, 2), 0: (31, 28, 12)}


# Grass (GOLD WIND): green by the hour's light; in grey darker than the road, but for the tips.
# The last two: the blades of a cell the gust is in (the background's palette 1, GRASS_GUST).
GRASS = {31: (24, 31, 10), 21: (9, 25, 6), 10: (3, 15, 5), 0: (1, 7, 3)}
GRASS_GREY = {31: 27, 21: 10, 10: 5, 0: 0}
GRASS_GUST = ((28, 31, 18), (17, 30, 10))
# ... and at every hour but the morning the field is wheat, gold (the owner: "waving fields
# of gold", "night should also be dark gold.  Only morning as green"); the evening's light
# would turn gold grey, so the wheat has a dim light of its own then
WHEAT_HOURS = ("afternoon", "sunset", "evening")
WHEAT_NIGHT = (0.56, 0.5, 0.42)


def field_light(look):
    return WHEAT_NIGHT if look.get("hour") == "evening" else look["light"]

WHEAT = {31: (31, 29, 13), 21: (29, 21, 5), 10: (18, 11, 3), 0: (7, 4, 1)}
WHEAT_GUST = ((31, 31, 23), (31, 26, 10))
GRASS_GUST_GREY = (31, 16)


def grass_gust(look):
    """The four bytes of the gust's two colours (grey without a look)."""
    if not look:
        return grey(*GRASS_GUST_GREY)
    return b"".join(rgb(*[min(31, int(round(x * l))) for x, l in zip(c, field_light(look))])
                    for c in (WHEAT_GUST if look.get("hour") in WHEAT_HOURS else GRASS_GUST))


def scenery_colours(pal, kind, tint, look=None, ground="city"):
    """A ground palette's two city colours as another scenery: the same pattern of shades,
    seen as an underpass (dark), water (dark and flat, blue in colour) or fields (pale; wheat
    in colour).  tint: the track's, with COLOUR ON; None for grey."""
    out = bytearray()
    for i in range(0, len(pal), 2):
        c = pal[i] | (pal[i + 1] << 8)
        v = c & 31                                    # (the base is grey)
        if ground == "moon" and kind == "lava":
            ch = MOON_LAVA[v] if tint else (MOON_LAVA_GREY[v],) * 3
        elif ground == "moon" and kind == "city" and not tint:
            ch = (MOON_GREY[v],) * 3
        elif ground == "grass" and kind == "fields":
            field = WHEAT if tint and look.get("hour") in WHEAT_HOURS else GRASS
            ch = [x * l for x, l in zip(field[v], field_light(look))] if tint else (GRASS_GREY[v],) * 3
        elif kind == "city":
            ch = city_rgb(v, look, tint) if tint else (v, v, v)
        elif kind == "underpass":
            ch = [x * 0.35 for x in (city_rgb(v, look, tint) if tint else (v, v, v))]
        elif kind == "water":
            ch = (v * 0.2, v * 0.5 + 3, v * 0.8 + 8) if tint else (4 + v * 0.3,) * 3
        elif kind == "lava":                          # (RING ROAD) the shades the other way up:
            g = 31 - v                                # what was dark glows, what was lit is crust
            ch = (min(31, 6 + g * 1.1), g * g / 44.0, max(0, g - 26) * 2) if tint else (3 + g * 0.85,) * 3
        else:                                         # fields
            ch = (v * 0.7 + 9, v * 0.6 + 7, v * 0.2 + 1) if tint else (12 + v * 0.6,) * 3
        if tint and look and kind in ("water", "fields") and ground != "grass":
            ch = [x * l for x, l in zip(ch, look["light"])]
        out += rgb(*[min(31, int(round(x))) for x in ch])
    return out
TINTS = {"future": (0.72, 0.85, 1.0), "ocean": (0.5, 0.9, 1.0), "plains": (1.0, 0.86, 0.45),
         "oldtown": (1.0, 0.72, 0.55), "rings": (0.85, 0.75, 1.0)}

# COLOUR (the menu): OFF, or a time of day: MORNING, AFTERNOON, SUNSET, EVENING.  Starting
# a race again moves it on (the sun goes down as you play); the menu sets it back.  Each
# track has a scheme for each: its own colours for the city's four shades (the grey's 31,
# 21, 10, 0: lit roofs, the second set's roofs and seams, walls, streets) and the sky's
# palettes 2..4 (sky / silhouettes / buildings / stars and lights, the glow under the
# skyline, the far city band).  Water and fields take the hour's light.
TIMES = ("morning", "afternoon", "sunset", "evening")
LIGHT = {"morning": (0.95, 0.95, 1.0), "afternoon": (1.0, 1.0, 1.0), "sunset": (1.0, 0.72, 0.62),
         "evening": (0.5, 0.55, 0.85)}
SKIES = {   # the hour's sky, unless the track's scheme has its own
    "morning": (((20, 25, 31), (6, 8, 14), (13, 15, 22), (23, 27, 31)),
                ((31, 26, 20), (6, 8, 14), (14, 14, 20), (31, 31, 31)),
                ((26, 26, 28), (18, 19, 24), (10, 11, 17), (3, 4, 9))),
    "afternoon": (((12, 20, 31), (3, 4, 9), (10, 12, 19), (16, 23, 31)),
                  ((24, 29, 31), (3, 4, 9), (11, 13, 19), (31, 31, 31)),
                  ((28, 29, 30), (20, 22, 26), (11, 13, 18), (3, 4, 8))),
    "sunset": (((14, 6, 16), (3, 1, 5), (11, 5, 14), (31, 26, 12)),
               ((31, 16, 6), (3, 1, 5), (13, 6, 12), (31, 31, 31)),
               ((31, 22, 14), (22, 10, 12), (10, 4, 10), (3, 1, 4))),
    "evening": (((3, 2, 11), (0, 0, 3), (7, 10, 26), (31, 29, 14)),
                ((14, 24, 31), (0, 0, 3), (6, 10, 24), (31, 31, 31)),
                ((22, 26, 31), (9, 14, 30), (4, 6, 20), (1, 1, 7))),
}
MUTED_YELLOW = {"city": ((31, 27, 12), (15, 18, 21), (7, 8, 10), (0, 0, 0))}   # NEO CITY's old tint, its lit roofs yellow
BLUE = {"city": ((26, 30, 31), (8, 22, 31), (4, 9, 27), (1, 1, 8))}
VIOLET = {"city": ((31, 27, 12), (27, 9, 25), (9, 5, 24), (2, 1, 8)),
          "sky": (((5, 2, 12), (1, 0, 4), (12, 6, 24), (31, 28, 12)),
                  ((31, 12, 20), (1, 0, 4), (14, 5, 18), (31, 31, 31)),
                  ((31, 18, 22), (18, 8, 26), (8, 4, 18), (2, 1, 7)))}
AMBER = {"city": ((31, 30, 24), (31, 19, 3), (5, 9, 25), (1, 2, 9)),
         "sky": (((2, 3, 12), (0, 0, 4), (6, 9, 22), (31, 27, 8)),
                 ((31, 20, 8), (0, 0, 4), (8, 8, 20), (31, 31, 31)),
                 ((25, 26, 31), (19, 13, 14), (5, 8, 22), (1, 1, 7)))}   # (its lightest is the glow: sky_joined)
EMERALD = {"city": ((28, 31, 29), (12, 27, 21), (4, 14, 15), (1, 5, 7))}
CRIMSON = {"city": ((31, 27, 20), (31, 10, 9), (15, 3, 10), (4, 0, 4)),
           "sky": (((8, 1, 7), (2, 0, 2), (18, 4, 12), (31, 26, 14)),
                   ((31, 16, 8), (2, 0, 2), (16, 4, 10), (31, 31, 31)),
                   ((31, 22, 18), (26, 8, 10), (12, 2, 8), (4, 0, 3)))}
# by track (NEO CITY, BLUE DEEP, GOLD WIND, OLD PORT), a scheme for each hour
SCHEMES = [
    (EMERALD, MUTED_YELLOW, CRIMSON, BLUE),
    ({"city": ((28, 31, 31), (12, 24, 28), (4, 12, 18), (1, 4, 8))},
     {"city": ((24, 31, 31), (6, 24, 28), (2, 12, 20), (0, 4, 9))},
     {"city": ((31, 24, 16), (28, 12, 14), (8, 6, 18), (2, 1, 7))},
     {"city": ((16, 28, 31), (4, 14, 28), (2, 6, 18), (0, 1, 6))}),
    ({"city": ((31, 30, 24), (26, 22, 12), (14, 11, 6), (4, 3, 2))},
     {"city": ((31, 31, 20), (30, 24, 6), (16, 12, 3), (5, 3, 1))},
     {"city": ((31, 24, 14), (30, 12, 4), (14, 5, 4), (4, 1, 2))},
     {"city": ((24, 24, 31), (14, 10, 24), (6, 4, 14), (1, 1, 5))}),
    ({"city": ((31, 29, 26), (24, 18, 14), (12, 8, 8), (4, 2, 3))},
     {"city": ((31, 28, 22), (30, 18, 10), (16, 8, 6), (5, 2, 2))},
     AMBER, VIOLET),
    # RING ROAD: a moon's crust (sulphur, ash, rust, frost by the hour) under a ringed giant;
    # the sky's "buildings" shade is the giant, its "lights" the rings and the stars
    ({"city": ((30, 29, 18), (20, 21, 14), (11, 13, 11), (2, 3, 4)),
      "sky": (((3, 9, 13), (0, 1, 3), (27, 17, 9), (31, 30, 22)),
              ((14, 20, 18), (0, 1, 3), (27, 17, 9), (31, 31, 31)),
              ((20, 22, 16), (12, 13, 10), (6, 7, 7), (1, 2, 3)))},
     {"city": ((29, 27, 30), (18, 15, 22), (12, 10, 16), (2, 1, 5)),
      "sky": (((9, 5, 17), (1, 0, 4), (30, 19, 11), (31, 29, 24)),
              ((26, 14, 20), (1, 0, 4), (30, 19, 11), (31, 31, 31)),
              ((22, 18, 24), (13, 10, 17), (7, 5, 10), (2, 1, 4)))},
     {"city": ((31, 24, 14), (25, 12, 8), (15, 7, 8), (3, 1, 3)),
      "sky": (((15, 3, 7), (2, 0, 2), (31, 14, 5), (31, 28, 14)),
              ((31, 17, 4), (2, 0, 2), (31, 14, 5), (31, 31, 31)),
              ((28, 14, 8), (17, 6, 6), (8, 2, 5), (2, 0, 2)))},
     {"city": ((22, 28, 31), (10, 16, 26), (6, 9, 18), (0, 1, 6)),
      "sky": (((1, 1, 6), (0, 0, 2), (11, 16, 28), (31, 31, 26)),
              ((6, 10, 22), (0, 0, 2), (11, 16, 28), (31, 31, 31)),
              ((16, 20, 28), (8, 11, 20), (3, 5, 12), (0, 1, 4)))}),
]


def city_rgb(v, track_look, tint):
    """A city grey (0..31) in colour: the scheme's own shade for it, else the grey tinted."""
    if track_look:
        return track_look["city"][SHADE.index(v)] if v in SHADE else (v, v, v)
    return tuple(v * t for t in tint)


def scheme_sky(bgpal, tint, look):
    """The sky's palettes 2..4 (24 bytes) in a scheme's colours."""
    if look and look.get("sky"):
        sky = bytearray(b"".join(rgb(*c) for pal in look["sky"] for c in pal))
    else:
        sky = bytearray(tinted(bgpal[16:40], tint))
        if look and look.get("lights"):               # (palette 2's colour 3: the lights)
            sky[6:8] = rgb(*look["lights"])
    return bytes(sky_joined(sky))


def sky_joined(sky):
    """The sky's three palettes made to meet: the glow's colour 3 is half way from the sky
    to the glow (sky_picture's band between them; it was white), and the far band's
    lightest is the glow (it was near white), which so runs on behind the far city down to
    the ground."""
    a, b = sky[0] | sky[1] << 8, sky[8] | sky[9] << 8
    sky[14:16] = rgb(*[((a >> s & 31) + (b >> s & 31) + 1) // 2 for s in (0, 5, 10)])
    sky[16:18] = sky[8:10]
    return sky


def tinted(pal, tint):
    """Palette bytes with every colour scaled by the tint (greys take its hue)."""
    out = bytearray()
    for i in range(0, len(pal), 2):
        c = pal[i] | (pal[i + 1] << 8)
        ch = [min(31, int(round(((c >> s) & 31) * t))) for s, t in zip((0, 5, 10), tint)]
        out += rgb(*ch)
    return out
HUD_ORDER = ("BLANK 1 2 3 4 5 6 7 8 P L SLASH O U T A FULL HALF EMPTY BARL BAR0 BAR1 BAR2 BAR3 "
             "BAR4 BARR").split()
HUD_IDS = {}
RIV_HALF = 52           # the road's half width in wA's units (84 * 64 / 104)
RIV_NEAR_Z = 180        # nearest a rival is drawn (ground line 92)


PATCH_ROLES = {                     # the art's colour numbers are roles: 1 arrows, 2 body, 3 specks
    "dirt": {1: 1, 2: 1, 3: 3},     # (in the patches' palette) brown, black specks
    "heal": {1: 3, 2: 1, 3: 2},     # (in a rival's green palette) green, black arrows
    "jump": {1: 2, 2: 3, 3: 3},     # black, light arrows
    "pad": {1: 3, 2: 2, 3: 2},      # light, black arrows: a boost pad
}


def patch_tiles():
    """Sprite tiles for the patches on the road, a set per kind (they share one palette), then
    the car's shadow for when it is in the air."""
    out = bytearray()
    for kind in ("dirt", "heal", "jump", "pad"):
        for name in ("patch_8.png", "patch_12.png", "patch_16.png"):
            c = colour_numbers(os.path.join(DESIGN, "art", name))[::8, ::8]
            m = np.zeros_like(c)
            for role, colour in PATCH_ROLES[kind].items():
                m[c == role] = colour
            out += tile_bytes(m, 0, 0) + tile_bytes(m, 0, 1)
    sh = np.zeros((16, 8), dtype=int)                 # left half of a 14 x 4 blob, bottom rows
    for y, x0 in ((12, 4), (13, 1), (14, 1), (15, 4)):
        sh[y, x0:] = 3
    out += tile_bytes(sh, 0, 0) + tile_bytes(sh, 0, 1)
    # barriers: a striped roadblock (black, light stripes; in the rows of its legs only the
    # legs show) at five sizes, so that it grows as it comes: 32, 24 and 16 px wide as left
    # halves (the right half is the same sprite flipped), 8 and 4 px whole.  Each stands on the
    # bottom of its 8 x 16 sprites.
    c = colour_numbers(os.path.join(DESIGN, "art", "barrier_32.png"))[::8, ::8]
    m = np.where(c == 3, 3, np.where(c == 0, 0, 2))
    for y in [y for y in range(16) if (c[y] == 0).any()]:
        m[y] = np.where(c[y] == 0, 3, 0)
    full = np.concatenate([m, m[:, ::-1]], axis=1)    # 32 x 16

    def five_sizes(full):
        out = bytearray()
        for w in (32, 24, 16, 8, 4):
            h = w // 2
            small = full[(np.arange(h) * 16) // h][:, (np.arange(w) * 32) // w]
            if w == 4:                                # (too small for stripes: a block)
                small = np.full((2, 4), 3)
            canvas = np.zeros((16, 16), dtype=int)
            if w >= 16:                               # left half, against the canvas's right
                canvas[16 - h:, 16 - w // 2:] = small[:, :w // 2]
                cols = (0, 1) if w > 16 else (1,)
            else:
                canvas[16 - h:, :w] = small
                cols = (0,)
            for tx in cols:
                out += tile_bytes(canvas, tx, 0) + tile_bytes(canvas, tx, 1)
        return out

    out += five_sizes(full)
    # the wreck: noise, as fsub's (an 8-bit shift register's): four 8 x 16 pieces of it dense,
    # then four thinned out.  The game picks two of them at random, flipped at random, every
    # few frames (rivals.asm, .wrecked): smoke that churns, with no tile written.
    reg = 0xA5
    def noise():
        nonlocal reg
        reg = (reg >> 1) ^ (0xB8 if reg & 1 else 0)
        return reg
    for thin in (False, True):
        for _ in range(4):
            for _ in range(32):
                v = noise()
                out.append(v & ((v >> 1) | ((v & 1) << 7)) if thin else v)
    mk = np.zeros((16, 8), dtype=int)                 # the player's mark on the course map
    for y, xs in enumerate(((1,), (0, 1, 2), (0, 2))):
        for x in xs:
            mk[y, x] = 1
    out += tile_bytes(mk, 0, 0) + tile_bytes(mk, 0, 1)
    # the jump pad: a ramp standing up off the road (a black wedge, a light lip, two light
    # chevrons pointing up it), at the barrier's five sizes
    ramp = np.zeros((16, 32), dtype=int)
    for y in range(3, 16):
        inset = (15 - y) * 7 // 12
        ramp[y, inset:32 - inset] = 3                 # black, to stand out from the road
    ramp[3, 7:25] = 2                                 # a light lip along its top
    ramp[4, 7:25] = 2
    for top in (6, 10):                               # light chevrons
        for k in range(5):
            for x in (15 - k, 16 + k, 14 - k, 17 + k, 13 - k, 18 + k):
                if top + k < 15:
                    ramp[top + k, x] = 2
    out += five_sizes(ramp)
    return bytes(out)


def thing_table(track):
    """Per chunk: 0 nothing, 1 dirt, 2 recharge, 3 jump pad, 4 boost pad, 6 the pad before a
    gap in the road (+ 128 on the right side, + 64 in the middle; a gap's pad + 8: the road's
    whole width, OLD PORT's); 5 + 8 * lane a barrier.  Every track has the pit: two recharge patches on the left
    after the line (gen_tracks.py RECHARGE).  (Not yet: 1, the tunnel's mouth.)"""
    kinds = {2: 5, 3: 5 | 8, 4: 5 | 16, 5: 5 | 24, 6: 1, 7: 1 | 128, 8: 4, 9: 4 | 128,
             10: 2, 11: 2 | 128, 12: 3, 13: 3 | 128, 14: 3 | 64, 15: 6 | 64, 16: 6 | 64 | 8}
    # The owner found the race too hard on energy (2026-12-03: "fewer signs"): every other
    # barrier of the design is left out, but OLD PORT keeps all of its ("since it's old and all").
    bends = chunk_levels(track)
    things = {int(k): v for k, v in track["things"].items()}
    if track["name"] == "RING ROAD":                  # (laid out for this game: as it is)
        out = [0] * 64
        out[1] = out[2] = 2
        for chunk, code in things.items():
            out[chunk] = kinds[code]
            if code in (14, 15):                      # a pad's flight, a gap: on a straight (the
                lead = 3 if code == 15 else 1         # gap's from three chunks before: GapLines)
                assert all(bends[(chunk + i) % 64] == 0 for i in range(-lead, 3)), chunk
        # The Leap's first pad (chunk 35, three chunks before the chasm's) is a boost pad, in
        # the middle of the road.  The owner, 2026-12-21, in the COMET: "I keep getting wrecked
        # when I have just too little velocity on the long jump and fall short.  Maybe instead
        # of the double jump pads we should have a boost earlier on in that section of road?"
        # (Out of the hairpin before it the COMET, slow to gather speed, left the chasm's pad
        # at 6.65 with a clean line, and across wants 6.75: the jump before it cost it its
        # landing, more since build AA's bounce.)
        assert out[35] == 3 | 64 and out[38] & 7 == 6
        out[35] = 4 | 64
        return out
    barriers = sorted(k for k, v in things.items() if 2 <= v <= 5)
    for k in ([] if track["name"] == "OLD PORT" else barriers[1::2]):
        del things[k]
    # Jump pads (the owner: "always showed up right after turns so I couldn't anticipate them
    # ... more on the straightaway", "maybe one can be in the middle"): the design's are not
    # used.  Two a track, each with three chunks of straight before it, to see it coming and
    # line up, and straight on through its own chunk and the two after, for the flight: the
    # first such chunk from 8 on, in the middle of the road (14), and the one furthest round
    # the lap from it (ten chunks at least), on the left (12).  Whatever stood there, or in
    # the chunk after, goes.
    for k in [k for k, v in things.items() if v in (12, 13)]:
        del things[k]
    spots = [k for k in range(8, 62) if all(bends[(k + i) % 64] == 0 for i in range(-3, 3))]
    jumps = spots[:1]
    apart = lambda k: min((k - jumps[0]) % 64, (jumps[0] - k) % 64)
    rest = [k for k in spots[1:] if apart(k) >= 10]
    if rest:
        jumps.append(max(rest, key=apart))
    for n, k in enumerate(jumps):
        things.pop((k + 1) % 64, None)
        things[k] = 14 if n == 0 else 12
    # NEO CITY (the owner, 2026-12-21: "it would be nice to move the jump pad from just behind
    # the rough road/bush to on the long straightaway that just has a sign.  In fact we could
    # move the sign to where the bush was and the bush to where the jump pad was...then the
    # player has a nice long straightaway to jump on in the first level"): its second pad
    # goes from chunk 43, on the left, to 30, in the middle of the road, on the seven chunks of straight from 27 (three before it and
    # three after), the sign that stood at 31 to 41 and the dirt of 41 to 43.
    if track["name"] == "NEO CITY":
        assert jumps[1:] == [43] and things.get(31) == 2 and things.get(41) == 6, (jumps, things)
        assert all(bends[i] == 0 for i in range(27, 34))
        del things[43]
        things[30] = 14                               # ("can we move it to the center of the track too?")
        things[41] = things.pop(31)
        things[43] = 6
    # OLD PORT's middle pad is the one before the gap in the road (6, src/objects.asm "The
    # gap"): the road is not there from GAP_FROM to GAP_FROM + GAP_LEN units into the pad's
    # chunk.  The barrier a chunk before it, in line with the pad, goes.
    if track["name"] == "OLD PORT" and jumps:
        things[jumps[0]] = 16                         # (+ 8: ramps right across the road)
        things.pop((jumps[0] - 1) % 64, None)
    out = [0] * 64
    out[1] = out[2] = 2
    for chunk, code in things.items():
        out[chunk] = kinds.get(code, 0)
    return out


def rival_tables(put):
    """Rivals: where a distance ahead shows (ground line), where across the road, the pace."""
    # ground line for a depth z: one unit apart near the car, eight apart further off
    put("dnear.bin", [min(int(round(H / (RIV_NEAR_Z + i))), 255) for i in range(256)])
    put("dfar.bin", [min(int(round(H / max(8 * i + 4, 1))), 255) for i in range(256)])
    # how far across the road, as a fraction of 256, by offset + 64
    put("rfrac.bin", [min(max(int(round((i - 64 + RIV_HALF) * 256 / (2 * RIV_HALF))), 0), 255)
                      for i in range(128)] + [0] * 128)
    # the road's width on a ground line when it runs straight ahead
    put("rwidth.bin", [min(int(round(2 * 84 * d / 104.0)), 255) for d in range(256)])
    # sin of a heading in quarter steps, index (steps + 32) * 4, times 128 / A_SCALE: magnitude
    put("rsin.bin", [min(int(round(abs(math.sin((i / 4.0 - 32) * STEP_RAD)) * 128 / A_SCALE)), 255)
                     for i in range(256)])
    # quarter squares for multiplying: sq[n] = n * n // 4, n = 0..511, low bytes then high
    sq = [n * n // 4 for n in range(512)]
    put("sqr.bin", [v & 255 for v in sq] + [v >> 8 for v in sq])


def rgb(r, g, b):
    c = r | (g << 5) | (b << 10)
    return bytes((c & 255, c >> 8))


def grey(*shades):
    return b"".join(rgb(s, s, s) for s in shades)


MAP_COLS, MAP_ROWS, MAP_PAL = 20, 3, 5


# ----------------------------------------------------------------------------------------
# The original Game Boy (DMG=1)
# ----------------------------------------------------------------------------------------
SPR_TILES = 82                # sprite tiles at $8000 (car.bin); the rest of that block is the sky's
DMG_BGP = 0x1B                # colour numbers 0..3 -> black, dark, light, white (map, sky, bar)


def shade_of(c):
    """A 15-bit colour as one of the four shades (0 white .. 3 black)."""
    lum = ((c & 31) * 2 + ((c >> 5) & 31) * 5 + ((c >> 10) & 31)) / 8.0
    return int(round((31 - lum) * 3 / 31.0))


def bgp_of(pal8):
    """Eight palette bytes (four colours) as a BGP value."""
    return sum(shade_of(pal8[2 * i] | (pal8[2 * i + 1] << 8)) << (2 * i) for i in range(4))


def lut_page(paldata):
    """A page of ground palettes (8 bytes each) as BGP values: the byte at a palette's flag
    (its address + 4) is its BGP."""
    out = bytearray(256)
    for i in range(0, 256, 8):
        out[i + 4] = bgp_of(paldata[i:i + 8])
    return bytes(out)


def ground_tiles_dmg(budget, style="city"):
    """The ground's map (14 x 32 cells) as indices into a list of at most `budget` tiles: like
    tiles merged, the least seen first, never changing a pixel of the road or its kerb.  How
    alike two tiles are is judged on their colours a little blurred, so that an edge a pixel
    over counts for less than a blot; then every cell takes the nearest tile kept, and each
    group the member that suits the whole group best, a few times over."""
    gp = ground_pixels(style)
    road_zone = np.zeros(gp.shape, bool)
    for y in range(GROUND_ROWS):
        lo = max(0, row_left(y) - max(1, (y + 1) // 8) - 3)
        road_zone[y, lo:256 - lo] = True
    road_zone[FULL_Y] = True
    tiles, index, cells = [], {}, np.zeros((14, 32), int)
    for ty in range(14):
        for tx in range(32):
            t = gp[ty * 8:ty * 8 + 8, tx * 8:tx * 8 + 8]
            k = t.tobytes()
            if k not in index:
                index[k] = len(tiles)
                tiles.append(t.copy())
            cells[ty, tx] = index[k]
    n = len(tiles)
    counts = np.array([int((cells == i).sum()) for i in range(n)], float)
    P = np.zeros((n, 64), bool)
    for ty in range(14):
        for tx in range(32):
            P[cells[ty, tx]] |= road_zone[ty * 8:ty * 8 + 8, tx * 8:tx * 8 + 8].reshape(64)
    T = np.array(tiles)
    oh = (T[..., None] == np.arange(4)).astype(float)
    pad = np.pad(oh, ((0, 0), (1, 1), (1, 1), (0, 0)), mode="edge")
    blur = sum(pad[:, dy:dy + 8, dx:dx + 8] for dy in range(3) for dx in range(3)) / 9.0
    F = (0.5 * oh + 0.5 * blur).reshape(n, -1)
    D = ((F[:, None, :] - F[None, :, :]) ** 2).sum(axis=2)
    T = T.reshape(n, 64)
    ok = ~((T[:, None, :] != T[None, :, :]) & P[:, None, :]).any(axis=2)   # may j stand for i?
    INF = 1e12
    alive, cnt, to, both = np.ones(n, bool), counts.copy(), np.arange(n), ok & ok.T
    while alive.sum() > budget:
        cost = D * np.minimum(cnt[:, None], cnt[None, :])
        cost[~both] = INF
        cost[~alive, :] = INF
        cost[:, ~alive] = INF
        np.fill_diagonal(cost, INF)
        a, b = np.unravel_index(np.argmin(cost), cost.shape)
        assert cost[a, b] < INF, "the ground will not fit"
        if cnt[a] < cnt[b]:
            a, b = b, a
        to[to == b] = a
        cnt[a] += cnt[b]
        alive[b] = False
        both[a, :] = ok[np.where(to == a)[0]].all(axis=0) & ok[:, a]
        both[:, a] = both[a, :]
    kept = np.where(alive)[0]
    for _ in range(6):
        c = D[:, kept].copy()
        c[~ok[:, kept]] = INF
        assign = kept[np.argmin(c, axis=1)]
        new = []
        for k in kept:
            mem = np.where(assign == k)[0]
            if len(mem):
                cand = [j for j in mem if ok[mem, j].all()]
                new.append(min(cand, key=lambda j: ((D[mem, j] * counts[mem]).sum(), j)))
        kept = np.array(sorted(set(new)))
    c = D[:, kept].copy()
    c[~ok[:, kept]] = INF
    assign = kept[np.argmin(c, axis=1)]
    assert len(kept) <= budget
    renum = {int(v): i for i, v in enumerate(kept)}
    return [tiles[v] for v in kept], np.vectorize(lambda v: renum[int(assign[v])])(cells)


def tile_of(px8):
    return tile_bytes(px8, 0, 0)


def track_pictures_dmg(track, t, bgpal):
    """The same blob as track_pictures for the original Game Boy.  Tile numbers:
      sky, course map (LCDC.4 = 1):  SPR_TILES..127 at $8000 after the sprites, then 128.. at $8800
      ground, status bar (LCDC.4 = 0): 0..127 at $9000 (the bar's first), 128..255 at $8800
    so the $8800 block is shared: the sky's overflow from 128 up, the ground's after it.
    In the blob the attribute maps are unused, "tiles 0" is $8800-$97FF and "tiles 1" what
    goes at $8000 + 16 * SPR_TILES."""
    global HUD_IDS
    hud = np.array([0, 1, 3, 2])[colour_numbers(os.path.join(DESIGN, "art", "hud_tiles.png"))[::4, ::4]]
    z = [bytes(16)]                                   # $9000 block: blank, the status bar ...
    HUD_IDS = {}
    for i, name in enumerate(HUD_ORDER):
        d = tile_bytes(hud, i % 16, i // 16)
        if d not in z:
            z.append(d)
        HUD_IDS[name] = z.index(d)
    n_hud = len(z)
    # --- the sky's side: blank (black), the course map, the skyline
    sk = [bytes(16)]
    mm = open(os.path.join(os.path.dirname(BUILD), "minimap.bin"), "rb").read()[t * 2048:(t + 1) * 2048]
    live = set()                                      # cells a car's pixel can be in: their own tile
    for i in range(256):
        a = mm[i] | (mm[256 + i] << 8)
        live.add((a - 0x8000) // 16 - 196)
    map_cell = []
    for i in range(MAP_COLS * MAP_ROWS):
        d = mm[768 + 16 * i:784 + 16 * i]
        if i in live:
            sk.append(d)
            map_cell.append(len(sk) - 1)
        else:
            if d not in sk:
                sk.append(d)
            map_cell.append(sk.index(d))
    sky = sky_picture(os.path.join(DESIGN, "art", f"sky_{track['skyline']}.png"),
                      track["skyline"] == "oldtown")
    SKY_PAL = (1, 1, 2, 2, 3, 4)
    # the shades of the sky's palettes here (0 white .. 3 black): the night sky dark grey, so
    # that the black buildings stand against it; the glow at their feet light, not white
    SKY_SHADES = {1: (3, 3, 3, 3), 2: (2, 3, 1, 0), 3: (1, 3, 2, 2)}   # (the glow's 3: the band under the sky)
    sky_cell = {}
    for ty in range(6):
        pal = bgpal[8 * SKY_PAL[ty]:8 * SKY_PAL[ty] + 8]
        shades = SKY_SHADES.get(SKY_PAL[ty]) or [shade_of(pal[2 * i] | (pal[2 * i + 1] << 8)) for i in range(4)]
        # colour number -> the number that DMG_BGP shows as that shade
        remap = np.array([3 - v for v in shades])
        for tx in range(32):
            d = tile_of(remap[sky[ty * 8:ty * 8 + 8, tx * 8:tx * 8 + 8]])
            if d not in sk:
                sk.append(d)
            sky_cell[ty, tx] = sk.index(d)
    x_room = 128 - SPR_TILES
    y_sky = max(0, len(sk) - x_room)

    def sky_no(i):
        return SPR_TILES + i if i < x_room else 128 + (i - x_room)

    pages = [bytearray(256) for _ in range(5)]
    for i in range(256):
        a = mm[i] | (mm[256 + i] << 8)
        tile, row = (a - 0x8000) // 16 - 196, (a & 15) // 2
        new = 0x8000 + sky_no(map_cell[tile]) * 16 + row * 2
        bit = mm[512 + i]
        pages[0][i], pages[1][i], pages[2][i] = new & 255, new >> 8, bit
        pages[3][i] = (tile % MAP_COLS) * 8 + (7 - bit.bit_length() + 1)
        pages[4][i] = (tile // MAP_COLS) * 8 + row
    sky_map = bytearray(32 * 32)
    for tx in range(32):
        sky_map[tx] = 0                               # the status bar's row: its blank
        sky_map[32 + tx] = sky_no(0)
    for ty in range(6):
        for tx in range(32):
            sky_map[(2 + ty) * 32 + tx] = sky_no(sky_cell[ty, tx])
    for ty in range(MAP_ROWS):
        for tx in range(MAP_COLS):
            sky_map[(1 + ty) * 32 + tx] = sky_no(map_cell[ty * MAP_COLS + tx])
    # --- the ground: what is left of the two blocks it can see
    budget = (128 - n_hud) + (128 - y_sky)
    gt, cells = ground_tiles_dmg(budget, ground_of(track))
    mirror = {}
    if ground_of(track) == "grass":                   # a grass cell's tile mirrored is a tile too
        for room in range(budget, 0, -1):
            gt, cells = ground_tiles_dmg(room, "grass")
            keys = [g.tobytes() for g in gt]
            extra = []
            for ty, tx in grass_cells():
                k = np.fliplr(gt[cells[ty, tx]]).tobytes()
                if k not in keys:
                    keys.append(k)
                    extra.append(np.fliplr(gt[cells[ty, tx]]).copy())
                mirror[ty, tx] = keys.index(k)
            if len(gt) + len(extra) <= budget:
                gt = gt + extra
                break

    def ground_no(i):
        return n_hud + i if i < 128 - n_hud else 128 + y_sky + (i - (128 - n_hud))

    gmap = bytearray(32 * 32)
    for ty in range(14):
        for tx in range(32):
            gmap[ty * 32 + tx] = ground_no(int(cells[ty, tx]))
    if mirror:
        vals = {}
        for c, m in mirror.items():
            a, b = ground_no(int(cells[c])), ground_no(m)
            vals[c] = (a, b, a, b)
            gmap[c[0] * 32 + c[1]] = vals[c][grass_calm(*c)]
        GRASS_FILES["script"] = grass_script(vals)
    zblock = z + [tile_of(g) for g in gt[:128 - n_hud]]
    yblock = sk[x_room:] + [tile_of(g) for g in gt[128 - n_hud:]]
    zblock += [bytes(16)] * (128 - len(zblock))
    yblock += [bytes(16)] * (128 - len(yblock))
    assert len(zblock) == 128 and len(yblock) == 128
    xblock = b"".join(sk[:x_room]).ljust(4096, b"\0")
    print(f"gen_data (DMG): {len(sk)} sky and map tiles, {n_hud} bar, {len(gt)} ground "
          f"(of {budget} free), {SPR_TILES} sprite")
    return (bytes(sky_map[:256]) + bytes(256) + bytes(gmap[:448]).ljust(512, b"\0") + bytes(512)
            + b"".join(yblock) + b"".join(zblock) + xblock
            + b"".join(bytes(p) for p in pages))


def track_pictures(track, t):
    """A track's background: sky map and attributes (256 each), ground map and attributes
    (512 each), the tiles of both VRAM banks (4096 each), then the course map's five pages:
    for each of the lap's 256 steps of 64 units the VRAM address of its pixel (low, high),
    the pixel's bit, and its screen x and y."""
    ts = TileSet()
    blank = ts.add(bytes(16))                         # tile 0: colour 0 everywhere
    # the status bar's tiles next, so that they have the same numbers on every track
    # (the sheet holds fsub2's colour numbers: 0 black, 1 dark grey, 2 white, 3 light grey)
    hud = np.array([0, 1, 3, 2])[colour_numbers(os.path.join(DESIGN, "art", "hud_tiles.png"))[::4, ::4]]
    global HUD_IDS
    HUD_IDS = {name: ts.add(tile_bytes(hud, i % 16, i // 16)) for i, name in enumerate(HUD_ORDER)}
    assert all(HUD_IDS[str(n + 1)] == HUD_IDS["1"] + n for n in range(8))
    assert all(HUD_IDS[f"BAR{n}"] == HUD_IDS["BAR0"] + n for n in range(5))
    assert HUD_IDS["HALF"] == HUD_IDS["FULL"] + 1 and HUD_IDS["EMPTY"] == HUD_IDS["FULL"] + 2
    # the course map (fsub2's gen_minimap.py, BORDER=2): 60 tiles of its own, never shared,
    # since the cars are pixels written into them
    mm = open(os.path.join(BUILD, "minimap.bin"), "rb").read()[t * 2048:(t + 1) * 2048]
    map0 = len(ts.tiles)
    for i in range(MAP_COLS * MAP_ROWS):
        ts.tiles.append(mm[768 + 16 * i:784 + 16 * i])
    assert len(ts.tiles) <= 128
    pages = [bytearray(256) for _ in range(5)]
    for i in range(256):
        a = mm[i] | (mm[256 + i] << 8)
        tile, row = (a - 0x8000) // 16 - 196, (a & 15) // 2
        new = 0x9000 + (map0 + tile) * 16 + row * 2
        bit = mm[512 + i]
        pages[0][i], pages[1][i], pages[2][i] = new & 255, new >> 8, bit
        pages[3][i] = (tile % MAP_COLS) * 8 + (7 - bit.bit_length() + 1)
        pages[4][i] = (tile // MAP_COLS) * 8 + row
    # --- sky map ($9C00): row 0 status bar, row 1 blank, rows 2..7 the skyline picture
    sky = sky_picture(os.path.join(DESIGN, "art", f"sky_{track['skyline']}.png"),
                      track["skyline"] == "oldtown")
    assert sky.shape == (48, 256)
    sky_map = bytearray(32 * 32)
    sky_attr = bytearray(32 * 32)
    SKY_PAL = (1, 1, 2, 2, 3, 4)                      # palette per picture tile row
    for tx in range(32):
        sky_map[tx], sky_attr[tx] = blank, 7          # status bar
        sky_map[32 + tx], sky_attr[32 + tx] = blank, 1
    for ty in range(6):
        for tx in range(32):
            n, at = ts.ref(ts.add(tile_bytes(sky, tx, ty)), SKY_PAL[ty])
            sky_map[(2 + ty) * 32 + tx], sky_attr[(2 + ty) * 32 + tx] = n, at
    n_sky = len(ts.tiles)
    # --- ground map ($9800)
    gp = ground_pixels(ground_of(track))
    gmap = bytearray(32 * 32)
    gattr = bytearray(32 * 32)
    for ty in range(14):
        for tx in range(32):
            n, at = ts.ref(ts.add(tile_bytes(gp, tx, ty)), 0)
            gmap[ty * 32 + tx], gattr[ty * 32 + tx] = n, at
    assert len(ts.tiles) <= 512, len(ts.tiles)
    print(f"gen_data: {len(ts.tiles)} background tiles ({n_sky} sky)")
    if ground_of(track) == "grass":                   # (mirrored: attribute bit 5; palette 1 in a gust)
        vals = {}
        for ty, tx in grass_cells():
            b = gattr[ty * 32 + tx]
            vals[ty, tx] = (b, b | 0x20, b | 1, b | 0x21)
            gattr[ty * 32 + tx] = vals[ty, tx][grass_calm(ty, tx)]
        GRASS_FILES["script"] = grass_script(vals)
    for ty in range(MAP_ROWS):                        # (over the sky picture's blank top)
        for tx in range(MAP_COLS):
            sky_map[(1 + ty) * 32 + tx] = map0 + ty * MAP_COLS + tx
            sky_attr[(1 + ty) * 32 + tx] = MAP_PAL
    return (bytes(sky_map[:256]) + bytes(sky_attr[:256]) + bytes(gmap[:448]).ljust(512, b"\0")
            + bytes(gattr[:448]).ljust(512, b"\0") + ts.bank(0) + ts.bank(1)
            + b"".join(bytes(p) for p in pages))


# ----------------------------------------------------------------------------------------
def build():
    os.makedirs(BUILD, exist_ok=True)

    def put(name, data):
        with open(os.path.join(BUILD, name), "wb") as f:
            f.write(bytes(data))

    car = (sprite_tiles("car_arrow.png") + sprite_tiles("rival_12px.png", 1)
           + sprite_tiles("rival_8px.png", 1) + sprite_tiles("rival_4px.png", 1) + patch_tiles())
    assert len(car) == 16 * SPR_TILES
    if DMG:
        # two sprite palettes: OBP0 (white, dark, black) is the player's and, with colours 1
        # and 2 changed over, the patches', barriers' and ramps'; OBP1 the rivals'
        car = bytearray(car)
        for tile in list(range(10, 16)) + list(range(22, 34)) + list(range(36, 50)) + list(range(68, 82)):
            for k in range(tile * 16, tile * 16 + 16, 2):
                lo, hi = car[k], car[k + 1]
                car[k], car[k + 1] = hi, lo
    put("car.bin", car)

    # --- palettes
    tables, paldata = palette_tables()
    put("paldata.bin", paldata)
    far, near = flag_tables(tables)
    put("palflags_far.bin", far)
    put("palflags_near.bin", near)
    # ... and the moon's (RING ROAD): its own flags, in banks of their own, and its own palettes
    paldata_of = {"city": paldata}
    for style in GROUNDS[1:]:
        tables, paldata_of[style] = palette_tables(style)
        far, near = flag_tables(tables)
        put(f"palflags_far_{style}.bin", far)
        put(f"palflags_near_{style}.bin", near)
    bgpal = bytearray()
    bgpal += grey(0, 21, 10, 0)                       # 0: ground (rewritten every line)
    bgpal += grey(0, 0, 0, 0)                         # 1: above the sky: black
    bgpal += rgb(4, 4, 7) + grey(0, 16) + rgb(31, 31, 31)   # 2: night sky, dark buildings, lights
    bgpal += rgb(24, 26, 31) + grey(0, 12, 31)        # 3: the glow behind the skyline's feet
    bgpal += grey(26, 16, 8, 0)                       # 4: far city band
    bgpal += grey(0, 16, 24, 31)                      # 5: the course map: course, marks, a car
    bgpal += grey(0, 10, 21, 31)                      # 6: the energy cells (2 and 3 recoloured)
    bgpal += grey(0, 10, 21, 31)                      # 7: status bar
    bgpal[16:40] = sky_joined(bgpal[16:40])
    # --- a blob per track, the same layout in each (TRK_* in data.inc)
    scenery = bytearray()
    for t, track in enumerate(load_tracks()):
        base, paldata = bytes(bgpal), paldata_of[ground_of(track)]
        if ground_of(track) == "moon":                # (colour number 0 is the dust, not a street)
            bgpal = bytearray(base)
            bgpal[0:2] = grey(SHADE[MOON_DUST])
        if ground_of(track) == "grass":               # (palette 1 is the black above the sky:
            bgpal = bytearray(base)                   # its colours 2 and 3 are not seen there)
            bgpal[12:16] = grass_gust(None)
        if gap_chunks(track):                         # (the course map leaves the gaps out)
            from minimap import gen_minimap
            assert gen_minimap.GAPS[t] == [(c * 256 + GAP_FROM, c * 256 + GAP_FROM + GAP_LEN)
                                           for c in gap_chunks(track)]
        blob = bytes((3 * v) & 255 for v in chunk_levels(track))
        blob += bytes(track["pace_per_chunk"]) + bytes(thing_table(track))
        blob += bytes(v & 255 for v in track["wind_per_chunk"])
        blob = blob.ljust(256, b"\0") + (track_pictures_dmg(track, t, bgpal) if DMG
                                          else track_pictures(track, t)) + bytes(bgpal)
        # COLOUR ON (the menu): the city's shades and the sky's take the track's tint; the road
        # itself stays grey
        tint = TINTS[track["skyline"]]
        blob += bytes(bgpal[:16]) + scheme_sky(bgpal, tint, None) + bytes(bgpal[40:])
        pd = bytearray(paldata)
        for i in range(0, 256, 8):
            pd[i + 4:i + 8] = scenery_colours(pd[i + 4:i + 8], "city", tint, None)
        blob += bytes(pd)                             # (not read now: the scenery pages are)
        # (+ 128: the road is ice in this chunk, src/main.asm IceStep)
        blob += bytes(v | (128 if i else 0) for v, i in zip(track["scenery_per_chunk"],
                                                           track.get("ice_per_chunk") or [0] * 64))
        # the ground's palettes for each of the track's three sceneries, in grey
        for kind in SCENERY_SETS[track["palette_set"]]:
            sp = bytearray(paldata)
            for i in range(0, 256, 8):
                sp[i + 4:i + 8] = scenery_colours(sp[i + 4:i + 8], kind, None, None, ground_of(track))
            scenery += lut_page(sp) if DMG else sp
        assert len(blob) == TRK_SIZE, len(blob)
        put(f"track{t}.bin", blob)
        bgpal = bytearray(base)
    put("scenery.bin", scenery)
    # ... and in colour, a file per track (it goes in its song's bank): three pages for each
    # hour, then the hour's background palettes
    tracks = load_tracks()
    for t, track in enumerate(tracks):
        tint = TINTS[track["skyline"]]
        pages, pals = bytearray(), bytearray()
        for hour, scheme in zip(TIMES, SCHEMES[t]):
            look = dict(scheme, light=LIGHT[hour], sky=scheme.get("sky") or SKIES[hour], hour=hour)
            for kind in SCENERY_SETS[track["palette_set"]]:
                sp = bytearray(paldata_of[ground_of(track)])
                for i in range(0, 256, 8):
                    sp[i + 4:i + 8] = scenery_colours(sp[i + 4:i + 8], kind, tint, look, ground_of(track))
                pages += sp
            pal0 = bytearray(bgpal[:16])
            if ground_of(track) == "moon":
                pal0[0:2] = rgb(*city_rgb(SHADE[MOON_DUST], look, tint))
            if ground_of(track) == "grass":
                pal0[12:16] = grass_gust(look)
            pals += bytes(pal0) + scheme_sky(bgpal, tint, look) + bytes(bgpal[40:])
        assert len(pages) == 12 * 256 and len(pals) == 4 * 64
        put(f"colours{t}.bin", pages + pals)
    put("grass.bin", b"".join(GRASS_FILES["script"]))
    order = [8 * (1 + (n * 37) % 31) + 4 + 2 * ((n * 37) // 31 % 2) for n in range(62)]
    assert len(set(order)) == 62
    put("fade_order.bin", order)
    # sprite palettes: 0 the player's car; 1..7 the rivals' liveries (body, shade, outline)
    objpal = grey(31, 31, 10, 0)
    for body, shade in (((31, 12, 8), (14, 4, 4)), ((8, 20, 31), (3, 8, 16)), ((30, 28, 6), (14, 12, 2)),
                        ((10, 28, 10), (3, 12, 4)), ((28, 12, 30), (12, 4, 14)), ((31, 20, 6), (14, 8, 2))):
        objpal += grey(31) + rgb(*body) + rgb(*shade) + grey(0)
    objpal += grey(31) + rgb(14, 9, 4) + rgb(31, 30, 18) + grey(0)   # 7: patches (dirt, light, black)
    put("objpal.bin", objpal)
    # ... and with COLOUR OFF: the liveries as greys
    og = grey(31, 31, 10, 0)
    for body, shade in ((27, 12), (22, 8), (30, 15), (18, 6), (25, 10), (20, 9)):
        og += grey(31, body, shade, 0)
    og += grey(31, 12, 28, 0)
    put("objpal_grey.bin", og)
    rival_tables(put)

    # --- finalize tables
    put("row_n.bin", ROW_N)
    put("row_c.bin", ROW_C)
    put("la.bin", LA)
    put("ra.bin", RA)
    put("none_scy.bin", NONE_SCY + [0] * 128)
    put("none_l.bin", NONE_L + [0] * 128)
    put("none_r.bin", NONE_R + [0] * 128)
    put("full_scy.bin", FULL_SCY + [0] * 128)

    # --- turn tables (bank 0, fixed pages): x shift per sub-rotation, y stretch class, and
    #     the quarter lines each class moves a line
    rot = bytearray()
    for j in range(SUBS):
        rot += bytes(int(v) for v in road.ROTD[j])
    for j in range(SUBS // 2):
        rot += bytes((ADJ_PAGE + abs(int(v))) | (0x80 if v < 0 else 0) for v in road.ROTC[j])
    for c in range(road.C_RANGE + 1):
        rot += bytes(int(v) for v in road.ADJM[c]) + bytes(128)
    put("rot.bin", rot)
    # --- forward tables: per level one page (new y low | page of its x correction + y bit 8)
    fwd = bytearray()
    for ti in range(road.FWD_LEVELS):
        fwd += bytes(int(v) & 255 for v in road.FWDY[ti])
        fwd += bytes((0x40 + road.FWD_LEVELS + int(gi)) | ((int(v) >> 8) << 7)
                     for v, gi in zip(road.FWDY[ti], road.GIDX[ti]))
    for gi in range(road.G_LEVELS):
        fwd += bytes(int(v) for v in road.CORR[gi])
    assert len(fwd) == 16384
    put("fwd.bin", fwd)
    put("cos.bin", road.COS)
    put("gapcity.bin", gap_city())
    put("sina.bin", road.SINA)

    # --- driving tables, by heading in quarter steps: index (theta + 27 steps) * 4
    sec, tan = [], []
    for i in range(216):
        th = min(abs(i / 4.0 - 27), THETA_MAX + 0.5) * STEP_RAD
        sec.append(min(int(round((1 / math.cos(th) - 1) * 256)), 255))
        tan.append(min(int(round(math.tan(th) * A_SCALE * 256)), 255))
    put("sec.bin", sec + [0] * 40)
    put("tan.bin", tan + [0] * 40)
    import json
    with open(os.path.join(DESIGN, "data", "physics.json")) as f:
        phys = json.load(f)
    put("accel.bin", phys["accel_per_frame_256ths"])
    put("turnf.bin", phys["turn_factor"])
    font = np.array([0, 1, 3, 2])[colour_numbers(os.path.join(DESIGN, "art", "menu_font.png"))[::4, ::4]]
    put("menu_font.bin", b"".join(tile_bytes(font, i % 13, i // 13) for i in range(26)))
    put("result.bin", result_glyphs())
    put("cars.bin", b"".join(sprite_tiles(f"car_{n}.png") for n in ("arrow", "hornet", "bison", "comet")))
    # the Color's rivals' hulls, in VRAM bank 1 from $8000 (tiles 0..15: the four 16 px cars as
    # above; 16..23: each one's 12 px left half, drawn mirrored as rival_12px.png is; then the
    # 8 px and 4 px ones, whole)
    put("rivals.bin", b"".join(sprite_tiles(f"car_{n}.png") for n in ("arrow", "hornet", "bison", "comet"))
        + sprite_tiles("rival_12px.png", 1)
        + b"".join(sprite_tiles(f"rival_12px_{n}.png", 1) for n in ("hornet", "bison", "comet"))
        + b"".join(sprite_tiles("rival_8px.png" if n == "arrow" else f"rival_8px_{n}.png", 1)
                   for n in ("arrow", "hornet", "bison", "comet"))       # 24..31: 8 px
        + b"".join(sprite_tiles("rival_4px.png" if n == "arrow" else f"rival_4px_{n}.png", 1)
                   for n in ("arrow", "hornet", "bison", "comet")))      # 32..39: 4 px
    put("brake.bin", phys["brake_per_frame_256ths"])

    with open(os.path.join(BUILD, "data.inc"), "w") as f:
        f.write("; generated by tools/gen_data.py\n")
        for k, v in (("D_TOP", D_TOP), ("D_END", D_END), ("HORIZON_Y", HORIZON_Y),
                     ("NONE_SCX", NONE_SCX), ("CELLS", CELLS), ("SUBS", SUBS),
                     ("THETA_MAX", THETA_MAX), ("CH_END", road.END), ("CH_GAP", road.GAP),
                     ("CH_HOLD", road.HOLD), ("CH_HOLDA", road.HOLDA), ("FWD_LEVELS", road.FWD_LEVELS), ("SHEAR_MAX", road.SHEAR_MAX),
                     ("SHEAR_LINES", road.SHEAR_LINES), ("XO_BASE", road.XO_BASE),
                     ("ROT_PAGE", ROT_PAGE), ("RIV_NEAR_Z", RIV_NEAR_Z),
                     ("GAP_FROM", GAP_FROM), ("GAP_LEN", GAP_LEN), ("GAP_ROW0", GAP_ROW0),
                     ("GAP_ROWS", GAP_ROWS), ("GAP_SCY", GAP_SCY),
                     ("TRK_TABLES", 0), ("TRK_SKY_MAP", 256), ("TRK_SKY_ATTR", 512),
                     ("TRK_GROUND_MAP", 768), ("TRK_GROUND_ATTR", 1280), ("TRK_TILES0", 1792),
                     ("TRK_TILES1", 5888), ("TRK_MAP", 9984), ("TRK_BGPAL", 11264),
                     ("TRK_BGPAL_C", 11328), ("TRK_PALDATA_C", 11392), ("TRK_SCENERY", 11648), ("TRK_SIZE", TRK_SIZE)):
            f.write(f"DEF {k} EQU {v}\n")
        for name, i in HUD_IDS.items():
            f.write(f"DEF HUDT_{name} EQU {i}\n")
        f.write(f"DEF FAR_LINES EQU {len(FAR_LINES)}\nDEF NEAR_LINES EQU {len(NEAR_LINES)}\n")
        for t, track in enumerate(tracks):            # (which ground's palette flags: BuildPal)
            f.write(f"DEF GROUND{t} EQU {GROUNDS.index(ground_of(track))}\n")
            if ground_of(track) == "grass":
                f.write(f"DEF GRASS_TRACK EQU {t}\n")
        f.write(f"DEF GRASS_LEFT EQU $4000 + {len(GRASS_FILES['script'][0])}\n")
        f.write(f"DEF GRASS_STEPS EQU {64 if DMG else 128}\n")
        if DMG:
            f.write(f"DEF D_SPLIT EQU {DMG_SPLIT}\n")



if __name__ == "__main__":
    build()
