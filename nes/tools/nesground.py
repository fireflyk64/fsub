"""The ground's picture for the NES: 512 wide (two nametables side by side), a row for every
scanline depth 1..ROWS, then rows that are all road.

It is the Game Boy's picture continued: design/art/ground.png is fsub2/tools/minimap/gen_gfx.py's
ground_row() for a map 256 wide and depths 1..104 (checked here), a fan of lanes from a
vanishing point, and the view scaled by 1.6 is the same fan seen through a bigger window.
The moon's and the grass's pictures are made as fsub2/tools/gen_ground_moon.py and
gen_ground_grass.py make theirs.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FSUB2 = os.path.join(HERE, "..", "..", "fsub2")
W = 512
CX = 256
ROWS = 236              # rows of road, depth 1..236 (the road 381 wide in the last)
MAP_ROWS = 240          # ... and four rows that are all road
FULL_ROW = 236
GROUND = 104.0          # world units a pixel at depth d: GROUND / d


def _gfx():
    src = open(os.path.join(FSUB2, "tools", "minimap", "gen_gfx.py")).read().split("# Sky\n")[0]
    ns = {}
    keep, sys.argv = sys.argv, ["gen_gfx"]
    exec(compile(src, "gen_gfx", "exec"), ns)
    sys.argv = keep
    return ns


GFX = _gfx()


def row_left(m):
    """Map x of the first road pixel of row m (depth m + 1)."""
    return int(round(CX - 84 * (m + 1) / GROUND))


def void_left(m):
    """Map x of the first pixel of the dark strip beside the road."""
    return row_left(m) - max(1, (m + 1) // 8) - 1


def city_row(d):
    """ground_row() of gen_gfx.py for a map W wide."""
    scale = GROUND / d
    detail = 0 if scale < 2.2 else (1 if scale < 4.5 else (1.5 if scale < 9 else 2))
    lateral = GFX["lateral"]
    row = []
    n = 7 if scale > 1.5 else 1
    for x in range(W):
        votes = [0, 0, 0, 0]
        for s in range(n):
            votes[lateral((x + (s + 0.5) / n - CX) * scale, detail)] += 1
        row.append(max(range(4), key=lambda i: (votes[i], i)))
    return row


_cache = {}


def city():
    if "city" not in _cache:
        g = np.array([city_row(d) for d in range(1, ROWS + 1)])
        # the Game Boy's picture is the middle of the first 104 rows
        from PIL import Image
        ref = np.array(Image.open(os.path.join(FSUB2, "design", "art", "ground.png")).convert("L")).astype(int)
        ref = (255 - ref + 42) // 85
        assert (g[:104, 128:384] == ref).all(), "not the Game Boy's ground"
        _cache["city"] = g
    return _cache["city"]


MOON_LEFT = [(100, 112, 2), (112, 140, 3), (140, 152, 2)]
MOON_RIGHT = [(106, 126, 2)]
MOON_BOTH = [(200, 216, 2), (270, 284, 2), (284, 316, 3), (316, 330, 2), (420, 440, 2),
             (540, 558, 2), (558, 602, 3), (602, 620, 2), (760, 790, 2),
             (930, 954, 2), (954, 1016, 3), (1016, 1040, 2), (1250, 1290, 2),
             (1500, 1530, 2), (1530, 1610, 3), (1610, 1640, 2),
             # (further out than the Game Boy's map reaches)
             (1900, 1950, 2), (2300, 2350, 2), (2350, 2470, 3), (2470, 2520, 2), (3000, 3080, 2),
             (3700, 3780, 2), (3780, 3960, 3), (3960, 4040, 2), (4800, 4920, 2),
             (5900, 6020, 2), (6020, 6300, 3), (6300, 6420, 2), (7600, 7800, 2),
             (9400, 9600, 2), (9600, 10000, 3), (10000, 10200, 2), (12000, 12300, 2),
             (15000, 15300, 2), (15300, 16000, 3), (16000, 16300, 2), (19000, 19500, 2),
             (24000, 26000, 3)]


def moon():
    g = city()
    out = np.zeros_like(g)
    for m in range(ROWS):
        d = m + 1
        lo = void_left(m)
        for x in range(W):
            if lo <= x < W - lo:
                out[m, x] = g[m, x]
                continue
            w = (x + 0.5 - CX) * GROUND / d
            for a, b, c in (MOON_LEFT if w < 0 else MOON_RIGHT) + MOON_BOTH:
                if a <= abs(w) < b:
                    out[m, x] = c
    return out


GRASS_FAR = ((2, 3, 2, 0, 3, 2, 3, 0), (3, 2, 0, 2, 3, 3, 0, 2), 1)
GRASS_MID = ((2, 2, 0, 3, 3, 0, 2, 3), (3, 0, 2, 2, 3, 0, 3, 3), 2)
GRASS_NEAR = ((2, 2, 2, 0, 3, 3, 0, 3), (3, 3, 0, 2, 2, 2, 0, 2), 3)


def grass_kind(ty):
    return GRASS_FAR if ty < 6 else GRASS_MID if ty < 13 else GRASS_NEAR


def grass_which(ty, tx):
    return ((tx * 7 + ty * 13 + (tx * tx + ty) // 3) * 2654435761 >> 7) & 1


def grass_cell(ty, tx, mirror=False):
    a, b, lean = grass_kind(ty)
    pat = b if grass_which(ty, tx) else a
    out = np.zeros((8, 8), int)
    for y in range(8):
        shift = (lean * (7 - y) + 3) // 7
        for x in range(8):
            out[y, x] = pat[(x - shift) % 8]
    return out[:, ::-1] if mirror else out


# The wind in the grass (fsub2/tools/gen_data.py grass_cells, grass_calm; tools/gen_grass.py
# the script): the cells that are grass and nothing else, which way each leans when no wind is
# on it, and the four ways one can be drawn.
GRASS_LIT = (5, 5, 7, 7)    # a lit cell's colour numbers: 4 + the palette's entry, whatever the
#                             stripes (nesfin.Ground.pages): the dark between two blades in the
#                             walls' colour, the blades in the lit roofs' (the lightest)


def grass_cells():
    """(ty, tx) of the map's cells with no pixel of the road, its kerb or the dark strip beside
    it on any of their lines (rows past the last of road, all road, have none), from the
    second tile row on (the first is never shown: as on the Game Boy)."""
    out = []
    for ty in range(1, MAP_ROWS // 8):
        if ty * 8 + 8 > ROWS:
            continue
        lo = min(void_left(m) for m in range(ty * 8, ty * 8 + 8))
        out += [(ty, tx) for tx in range(W // 8) if tx * 8 + 8 <= lo or tx * 8 >= W - lo]
    return out


def grass_calm(ty, tx):
    """1: the cell is mirrored (its blades lean left) when no wind is on it (the Game Boy's
    rule: no rhythm to it)."""
    return ((tx * 11 + ty * 5 + (tx * ty) // 2) * 2246822519 >> 9) & 1


def grass_variant(ty, tx, k):
    """The cell drawn as k: 0 its blades leaning right, 1 left, 2 right and lit, 3 left and lit."""
    c = grass_cell(ty, tx, mirror=k & 1)
    return np.array(GRASS_LIT)[c] if k & 2 else c


def grass():
    g = city()
    out = np.zeros_like(g)
    pure = set(grass_cells())
    for ty in range((ROWS + 7) // 8):
        for tx in range(W // 8):
            c = grass_cell(ty, tx, mirror=(ty, tx) in pure and grass_calm(ty, tx))
            out[ty * 8:ty * 8 + 8, tx * 8:tx * 8 + 8] = c[:min(8, ROWS - ty * 8)]
    for m in range(ROWS):
        lo = void_left(m)
        out[m, lo:W - lo] = g[m, lo:W - lo]
    return out


def picture(style="city"):
    """The whole map, MAP_ROWS x 512, colour numbers 0..3."""
    if style not in _cache or style == "city" and "city_full" not in _cache:
        g = {"city": city, "moon": moon, "grass": grass}[style]()
        px = np.ones((MAP_ROWS, W), dtype=int)
        px[:ROWS] = g
        _cache[style + "_full"] = px
    return _cache[style + "_full"]


if __name__ == "__main__":
    from PIL import Image
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    for style in ("city", "moon", "grass"):
        px = picture(style)
        Image.fromarray((255 - 85 * px).astype(np.uint8)).save(os.path.join(out, f"ground_{style}.png"))
        rows = []
        tiles = set()
        for ty in range(30):
            row = {px[ty * 8:ty * 8 + 8, tx * 8:tx * 8 + 8].tobytes() for tx in range(64)}
            rows.append(len(row))
            tiles |= row
        print(style, len(tiles), "tiles; by tile row", rows)
