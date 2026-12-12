#!/usr/bin/env python3
"""RING ROAD's skyline, design/art/sky_rings.png: drawn here, as the other four were by the
30 Hz game's generator.  256 x 48 in colour numbers (0 white .. 3 black in the file): lines
0-15 blank (the course map), 16-31 the sky (0 sky, 1 black, 2 the "buildings" shade, 3
lights), 32-39 the glow at the skyline's feet, 40-47 the far band.

A ringed giant half risen, its rings run out to either side and across it; a small moon;
volcano cones with plumes; a broken ridge along the bottom.

usage: gen_sky_rings.py         (writes design/art/sky_rings.png)
"""
import math
import os

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
W, HGT = 256, 48
HORIZON = 40                          # the far band's first line


def main():
    c = np.zeros((HGT, W), dtype=int)
    rnd = 12345

    def rand(n):
        nonlocal rnd
        rnd = (rnd * 1103515245 + 12345) & 0x7FFFFFFF
        return (rnd >> 8) % n

    # stars (never one tile like another by chance: they are few)
    for _ in range(34):
        c[17 + rand(13), rand(W)] = 3
    # the giant: a disc centred below the skyline, banded, lit from the upper left
    cx, cy, r = 84, 44, 26
    for y in range(16, HORIZON):
        for x in range(W):
            d = math.hypot(x - cx, (y - cy) * 1.0)
            if d <= r:
                c[y, x] = 2
                band = (y - cy) + (x - cx) * 0.12
                if int(band) % 7 == 0 and d < r - 2:
                    c[y, x] = 1                              # a dark band
                if r - 1.2 < d and x < cx + 6:
                    c[y, x] = 3                              # the lit limb
    # its rings: a flat ellipse tilted a little, behind the top of the disc and in front below
    for k in range(-520, 521):
        a = k / 520.0 * math.pi
        for rr, shade in ((46, 3), (41, 3), (37, 2)):
            x = cx + rr * math.cos(a)
            y = cy - 9 + rr * 0.16 * math.sin(a) - (x - cx) * 0.10
            xi, yi = int(round(x)), int(round(y))
            if not (0 <= xi < W and 16 <= yi < HORIZON):
                continue
            behind = math.sin(a) < 0 and math.hypot(xi - cx, yi - cy) <= r
            if not behind:
                c[yi, xi] = shade if c[yi, xi] != 2 or shade == 3 else 1
    # a small moon, a crescent
    mx, my = 204, 22
    for y in range(my - 4, my + 5):
        for x in range(mx - 4, mx + 5):
            if math.hypot(x - mx, y - my) <= 4 and math.hypot(x - mx - 2, y - my + 1) > 3.6:
                c[y, x] = 3
    # volcano cones: black, a lit left flank, a notch at the top and a plume of sparks
    for vx, vh, vw in ((20, 13, 20), (150, 17, 26), (186, 9, 15), (236, 12, 18)):
        for y in range(HORIZON - vh, HORIZON):
            t = (y - (HORIZON - vh)) / float(vh)
            half = 2 + t * t * vw * 0.5 + t * vw * 0.5
            for x in range(int(vx - half), int(vx + half) + 1):
                if 0 <= x < W:
                    c[y, x] = 3 if x == int(vx - half) else 1
        c[HORIZON - vh, vx - 1:vx + 2] = 0                   # the crater's notch
        c[HORIZON - vh, vx - 2] = c[HORIZON - vh, vx + 2] = 3
        for n in range(6):                                   # the plume, leaning with the wind
            c[HORIZON - vh - 2 - 2 * n - rand(2), (vx + n + rand(3) - 1) % W] = 3
    # the glow's lines (32-39): keep what stands in them; the far band: a broken ridge
    for x in range(W):
        h = 2 + (0, 2, 1, 0, 0, 1, 3, 2, 0, 1, 0, 0, 2, 1, 0, 1)[x % 16]      # (16 px round: few tiles)
        for y in range(HORIZON, HGT):
            c[y, x] = 3 if y - HORIZON >= h + (x + y) % 2 else (2 if (x + 2 * y) % 4 else 3)
        c[HORIZON, x] = 3 if (x // 4) % 2 else c[HORIZON, x]
    # in the glow's lines colour 3 is the band between sky and glow (gen_data's sky_picture),
    # not a light: the rings and the lit flanks there take the giant's shade, the rings
    # across the giant its dark one
    disc = np.array([[math.hypot(x - cx, y - cy) <= r for x in range(W)] for y in range(32, HORIZON)])
    glow = c[32:HORIZON]
    glow[(glow == 3) & disc] = 1
    glow[glow == 3] = 2
    c[:16] = 0
    img = Image.fromarray((255 - c * 85).astype(np.uint8), "L").convert("RGB")
    img.save(os.path.join(HERE, "..", "design", "art", "sky_rings.png"))
    print("gen_sky_rings: design/art/sky_rings.png")


if __name__ == "__main__":
    main()
