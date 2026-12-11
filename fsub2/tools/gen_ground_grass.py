"""GOLD WIND's ground picture (design/art/ground_grass.png): the road, its kerb and its dashes
are ground.png's, pixel for pixel; beside them tall grass.  Grass is not lanes run to the
horizon: every 8 x 8 cell of a tile row is one of two tiles of blades, leaning to the right,
finer the farther off the row is.  So the field is a few dozen tiles, and a cell's blades lean
the other way if the cell is mirrored: that is how the wind is shown (tools/gen_data.py
grass_script, src/main.asm GrassStep).  Which lines of a blade are stem, leaf, tip or the dark
between two tufts is the palette's doing, as the city's roofs are (gen_data.py depth_strip).

usage: gen_ground_grass.py [OUT.png]
"""
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DESIGN  # noqa: E402

ROWS = 104
# by tile row (8 depths each, far to near): the two tiles' blades across a cell (colour numbers:
# 2 and 3 are blades, 0 the dark between them), and how many px a blade leans over the cell
FAR = ((2, 3, 2, 0, 3, 2, 3, 0), (3, 2, 0, 2, 3, 3, 0, 2), 1)
MID = ((2, 2, 0, 3, 3, 0, 2, 3), (3, 0, 2, 2, 3, 0, 3, 3), 2)
NEAR = ((2, 2, 2, 0, 3, 3, 0, 3), (3, 3, 0, 2, 2, 2, 0, 2), 3)
KIND = (FAR,) * 4 + (MID,) * 4 + (NEAR,) * 5


def row_left(m):
    return int(round(128 - 84 * 160.0 * (m + 1) / 16640.0))


def which(ty, tx):
    """Which of its row's two tiles a cell is: no rhythm to it."""
    return ((tx * 7 + ty * 13 + (tx * tx + ty) // 3) * 2654435761 >> 7) & 1


def cell(ty, tx):
    a, b, lean = KIND[ty]
    pat = b if which(ty, tx) else a
    out = np.zeros((8, 8), int)
    for y in range(8):
        shift = (lean * (7 - y) + 3) // 7             # the top of a blade is to the right
        for x in range(8):
            out[y, x] = pat[(x - shift) % 8]
    return out


def picture():
    g = np.array(Image.open(os.path.join(DESIGN, "art", "ground.png")).convert("L")).astype(int)
    g = (255 - g + 42) // 85
    out = np.zeros_like(g)
    for ty in range(ROWS // 8):
        for tx in range(32):
            out[ty * 8:ty * 8 + 8, tx * 8:tx * 8 + 8] = cell(ty, tx)
    for m in range(ROWS):
        lo = row_left(m) - max(1, (m + 1) // 8) - 1
        out[m, lo:256 - lo] = g[m, lo:256 - lo]
    return out


if __name__ == "__main__":
    px = picture()
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(DESIGN, "art", "ground_grass.png")
    Image.fromarray((255 - 85 * px).astype(np.uint8)).convert("RGB").save(path)
    print(f"gen_ground_grass: {path}")
