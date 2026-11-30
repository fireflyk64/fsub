#!/usr/bin/env python3
"""The course map at the top of the screen (fsub2): each track's shape, squashed into a strip
160 pixels across and 15 lines tall, drawn once into 40 tiles; the cars are single pixels on it
that fzero.asm moves one at a time (UpdateMap).

A track is chunks of straight and of arc (gen_tracks.py), turning once round in a lap, but its
ends do not meet: the straights are stretched or shortened, as little as can be, until they do
(the corners are left as they are).  The shape is then turned to lie as flat as it can and
squashed to fit.

minimap.bin, per track 1536 bytes (fzero.asm reads them by page):
    0     where the car is drawn, at each of the lap's 256 steps of 64 units: VRAM address, low
    256   ...high
    512   ...and the pixel's bit
    768   the 40 tiles: 20 across, two rows (VRAM bank 1, from MAP_TILE)

usage: gen_minimap.py OUT.bin [PREVIEW.png]
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_gfx import MAP_LINES, MAP_TILE  # noqa: E402
from gen_tracks import TRACKS, course  # noqa: E402

STEP = 8                        # units between the points the course is drawn through
COLS = 20
X0, X1 = 3, 156                 # the strip: pixels across...
Y0, Y1 = 1, MAP_LINES - 3       # ...and lines (the last two left blank: see fzero.asm StatISR)
TRACK, START = 1, 1             # colours: the course, the start line's tick


def headings(bends):
    th, out = 0.0, []
    for b in bends:
        turn = math.radians(((b & 127) - 32) * 90 / 16)
        out.append((th, turn))
        th += turn
    return out


def walk(hs, lens, per_chunk):
    """Points along the course, per_chunk to a chunk (and the end point)."""
    x = y = 0.0
    pts = []
    for (th, turn), length in zip(hs, lens):
        for i in range(per_chunk):
            pts.append((x, y))
            a = th + turn * (i + 0.5) / per_chunk
            x += length / per_chunk * math.cos(a)
            y += length / per_chunk * math.sin(a)
    return pts, (x, y)


def closed_lengths(hs):
    """Each chunk's length, straights changed (least squares) so that the lap ends where it began."""
    lens = [256.0] * 64
    straight = [i for i, (_, turn) in enumerate(hs) if turn == 0]
    _, (gx, gy) = walk(hs, lens, 64)
    # minimise the sum of squared changes subject to sum(change_i * dir_i) = -gap
    cs = [math.cos(hs[i][0]) for i in straight]
    sn = [math.sin(hs[i][0]) for i in straight]
    a, b, d = sum(c * c for c in cs), sum(c * s for c, s in zip(cs, sn)), sum(s * s for s in sn)
    det = a * d - b * b
    lx = (-gx * d + gy * b) / det
    ly = (gx * b - gy * a) / det
    for i, c, s in zip(straight, cs, sn):
        lens[i] += lx * c + ly * s
    assert min(lens) > 32, f"a straight shrinks to {min(lens):.0f} units"
    return lens


def flattest(pts):
    best = None
    for tenth in range(0, 1800, 5):
        a = math.radians(tenth / 10)
        c, s = math.cos(a), math.sin(a)
        xs = [px * c - py * s for px, py in pts]
        ys = [px * s + py * c for px, py in pts]
        r = (max(ys) - min(ys)) / (max(xs) - min(xs))
        if best is None or r < best[0]:
            best = (r, a)
    return best[1]


def track_map(t):
    hs = headings(course(t["course"]))
    lens = closed_lengths(hs)
    pts, _ = walk(hs, lens, 256 // STEP)
    a = flattest(pts)
    c, s = math.cos(a), math.sin(a)
    q = [(px * c - py * s, px * s + py * c) for px, py in pts]
    ys = [p[1] for p in q]
    if q[0][1] - min(ys) < max(ys) - q[0][1]:       # the start line in the lower half
        q = [(-px, -py) for px, py in q]
    xs, ys = [p[0] for p in q], [p[1] for p in q]
    lx, hx, ly, hy = min(xs), max(xs), min(ys), max(ys)
    pix = [(round(X0 + (px - lx) / (hx - lx) * (X1 - X0)), round(Y0 + (py - ly) / (hy - ly) * (Y1 - Y0)))
           for px, py in q]
    img = [[0] * (COLS * 8) for _ in range(MAP_LINES)]
    for i, (x0, y0) in enumerate(pix):
        x1, y1 = pix[(i + 1) % len(pix)]
        n = max(abs(x1 - x0), abs(y1 - y0), 1)
        for k in range(n + 1):
            img[round(y0 + (y1 - y0) * k / n)][round(x0 + (x1 - x0) * k / n)] = TRACK
    sx, sy = pix[0]
    for dy in (-1, 1):
        if Y0 <= sy + dy <= Y1:
            img[sy + dy][sx] = START
    steps = [pix[i * 64 // STEP] for i in range(256)]
    return img, steps


def tiles(img):
    out = bytearray()
    for ty in range(MAP_LINES // 8):
        for tx in range(COLS):
            for y in range(ty * 8, ty * 8 + 8):
                lo = hi = 0
                for x in range(tx * 8, tx * 8 + 8):
                    v = img[y][x]
                    lo = (lo << 1) | (v & 1)
                    hi = (hi << 1) | (v >> 1)
                out += bytes((lo, hi))
    return bytes(out)


def block(t):
    img, steps = track_map(t)
    assert all(v == 0 for v in img[MAP_LINES - 1]), "the map's last line must be blank"
    addr = [0x8000 + (MAP_TILE + (y >> 3) * COLS + (x >> 3)) * 16 + (y & 7) * 2 for x, y in steps]
    out = bytes(a & 255 for a in addr) + bytes(a >> 8 for a in addr)
    out += bytes(0x80 >> (x & 7) for x, _ in steps)
    out += tiles(img)
    assert len(out) <= 1536
    return out + bytes(1536 - len(out)), img


def main():
    imgs = []
    with open(sys.argv[1], "wb") as f:
        for t in TRACKS:
            data, img = block(t)
            f.write(data)
            imgs.append(img)
    print(f"gen_minimap: {len(TRACKS)} course maps")
    if len(sys.argv) > 2:
        from PIL import Image
        shades = [(8, 8, 8), (90, 90, 90), (170, 170, 170), (255, 255, 255)]
        rows = [r for img in imgs for r in img + [[0] * (COLS * 8)] * 2]
        im = Image.new("RGB", (COLS * 8, len(rows)))
        im.putdata([shades[v] for r in rows for v in r])
        im.resize((im.width * 4, im.height * 4), Image.NEAREST).save(sys.argv[2])


if __name__ == "__main__":
    main()
