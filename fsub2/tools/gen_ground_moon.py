"""RING ROAD's ground picture (design/art/ground_moon.png): the road, its kerb and its dashes
are ground.png's, pixel for pixel; beside them, in place of the city's lanes, the lanes craters
are made of.  A crater is three lanes side by side: the middle one (colour number 3) dark for
the crater's whole length, the two beside it (colour number 2) for the middle half of it, which
makes an eight-sided pit; a lane on its own is a row of small pits.  Which lines are in a crater
is the palette's doing, as the city's roofs are (tools/gen_data.py depth_strip).

usage: gen_ground_moon.py [OUT.png]
"""
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DESIGN  # noqa: E402

ROWS = 104
# lanes by distance from the road's middle (units; the road's edge is at 84): (from, to, colour
# number).  The picture wraps 128 px either side of the middle, so only what is nearer than
# that at the nearest row (153 units) may differ between the sides.
LEFT = [(100, 112, 2), (112, 140, 3), (140, 152, 2)]
RIGHT = [(106, 126, 2)]
BOTH = [(200, 216, 2),
        (270, 284, 2), (284, 316, 3), (316, 330, 2),
        (420, 440, 2),
        (540, 558, 2), (558, 602, 3), (602, 620, 2),
        (760, 790, 2),
        (930, 954, 2), (954, 1016, 3), (1016, 1040, 2),
        (1250, 1290, 2),
        (1500, 1530, 2), (1530, 1610, 3), (1610, 1640, 2)]


def row_left(m):
    return int(round(128 - 84 * 160.0 * (m + 1) / 16640.0))


def picture():
    g = np.array(Image.open(os.path.join(DESIGN, "art", "ground.png")).convert("L")).astype(int)
    g = (255 - g + 42) // 85
    out = np.zeros_like(g)
    for m in range(ROWS):
        d = m + 1
        lo = row_left(m) - max(1, d // 8) - 1
        for x in range(256):
            if lo <= x < 256 - lo:
                out[m, x] = g[m, x]
                continue
            w = (x + 0.5 - 128) * 104.0 / d
            for a, b, c in (LEFT if w < 0 else RIGHT) + BOTH:
                if a <= abs(w) < b:
                    out[m, x] = c
    return out


if __name__ == "__main__":
    px = picture()
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(DESIGN, "art", "ground_moon.png")
    Image.fromarray((255 - 85 * px).astype(np.uint8)).convert("RGB").save(path)
    print(f"gen_ground_moon: {path}")
