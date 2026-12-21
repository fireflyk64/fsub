#!/usr/bin/env python3
"""The COMET's pictures from the owner's hover-car sheet (design/art/hover_car_sheet.png: five
16 x 16 views from behind, the camera highest in the first and lowest in the last; its four
shades are clear, body, shade, outline, lightest first).

    python3 tools/hover_car.py [NEAR [FAR12 [FAR8 [FAR4]]]]     (which views, 1..5; default 2 3 4 5)

writes design/art/car_comet.png (the 16 px car: the view NEAR as drawn) and
rival_{12,8,4}px_comet.png (the car up the road, shrunk from the views FAR..: a car further
off is seen from lower).  The camera looks down at the player's car by 26 degrees (ground
line 80 of a picture whose focal length is 161 px), at a car on line 40 by 14 and on line 20
by 7.  Then `make` (and the NES's, which reads the same files).
"""
import os
import sys

import numpy as np
from PIL import Image

ART = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "design", "art")
GREY = np.array([255, 170, 85, 0], dtype=np.uint8)      # colour numbers 0..3 as the art files have them


def sheet():
    im = np.array(Image.open(os.path.join(ART, "hover_car_sheet.png")).convert("RGB")).astype(int).sum(axis=2)
    levels = sorted(set(im.flatten()), reverse=True)
    assert len(levels) == 4, levels
    c = np.zeros(im.shape, dtype=int)
    for i, v in enumerate(levels):
        c[im == v] = i
    return [c[:, 16 * n:16 * n + 16] for n in range(5)]


def shrink(s, n):
    """A view at n pixels wide: its car without the hover's dither under it, each pixel its
    block's body or shade by vote, and an outline put back round the silhouette where the
    car is big enough to have an inside (8 px and up; smaller, the darkest blocks only)."""
    rows = [y for y in range(16) if (s[y] != 0).any()]
    s = s[rows[0]:14]                                   # (rows 14, 15: the dither under the car)
    h = max(1, round(s.shape[0] * n / 16))
    ys = [(y * s.shape[0] // h, max((y + 1) * s.shape[0] // h, y * s.shape[0] // h + 1)) for y in range(h)]
    xs = [(x * 16 // n, max((x + 1) * 16 // n, x * 16 // n + 1)) for x in range(n)]
    solid = np.zeros((h, n), dtype=bool)
    out = np.zeros((h, n), dtype=int)
    for y, (y0, y1) in enumerate(ys):
        for x, (x0, x1) in enumerate(xs):
            blk = s[y0:y1, x0:x1].flatten()
            cnt = np.bincount(blk, minlength=4)
            solid[y, x] = cnt[0] * 2 <= len(blk)
            if solid[y, x]:
                if cnt[1] + cnt[2] == 0 or cnt[3] * 4 >= len(blk) * 3:
                    out[y, x] = 3
                else:
                    out[y, x] = 1 if cnt[1] >= cnt[2] else 2
    if n >= 8:
        pad = np.pad(solid, 1)
        edge = solid & ~(pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:])
        out[edge] = 3
    else:                                               # (a dot: a dark roof line on its body)
        out = np.concatenate([np.where(solid[:1], 3, 0), out], axis=0)
    return out


def save(name, c):
    Image.fromarray(np.kron(GREY[c], np.ones((8, 8), dtype=np.uint8)), "L").convert("RGB").save(os.path.join(ART, name))


def main():
    pick = [int(v) for v in sys.argv[1:]] + [2, 3, 4, 5][len(sys.argv) - 1:]
    views = sheet()
    save("car_comet.png", views[pick[0] - 1])
    s12 = shrink(views[pick[1] - 1], 12)
    cell = np.zeros((16, 8), dtype=int)
    cell[16 - s12.shape[0]:, 2:8] = s12[:, :6]          # (its left half: drawn mirrored)
    save("rival_12px_comet.png", cell)
    s8 = shrink(views[pick[2] - 1], 8)
    cell = np.zeros((16, 8), dtype=int)
    cell[16 - s8.shape[0]:, :] = s8
    save("rival_8px_comet.png", cell)
    s4 = shrink(views[pick[3] - 1], 4)
    cell = np.zeros((16, 8), dtype=int)
    cell[16 - s4.shape[0]:, 2:6] = s4
    save("rival_4px_comet.png", cell)
    for name in ("car_comet.png", "rival_12px_comet.png", "rival_8px_comet.png", "rival_4px_comet.png"):
        c = (255 - np.array(Image.open(os.path.join(ART, name)).convert("L"))[::8, ::8].astype(int) + 42) // 85
        print(name)
        for row in c:
            print("    " + "".join(".123"[v] for v in row))


if __name__ == "__main__":
    main()
