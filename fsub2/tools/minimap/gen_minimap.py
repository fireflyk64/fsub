#!/usr/bin/env python3
"""The course map at the top of the screen (fsub2): each track's shape, squashed into a strip
160 pixels across and 15 lines tall, drawn once into 40 tiles; the cars are single pixels on it
that fzero.asm moves one at a time (UpdateMap).

Drawn as a metro map: a track is chunks of straight and of arc (gen_tracks.py) turning a
multiple of 45 degrees each, so its straights all run in one of 8 directions; each corner is
made sharp, and the legs laid out in pixels, across ones across, up and down ones up and down,
slanted ones at exactly 45 degrees, each about its share of the strip.  (The courses' ends do
not quite meet: the legs are lengthened and shortened, as little as can be, until they do.)
The map is turned whichever quarter turn lays it out best.

minimap.bin, per track 1536 bytes (fzero.asm reads them by page):
    0     where the car is drawn, at each of the lap's 256 steps of 64 units: VRAM address, low
    256   ...high
    512   ...and the pixel's bit
    768   the 40 tiles: 20 across, two rows (VRAM bank 1, from MAP_TILE)

make BORDER=2: the strip is 23 lines tall (three rows of tiles, 2048 bytes a track), and the map
is no longer pulled out to the strip's whole width: it is drawn nearer its true shape (at most
STRETCH times as wide for its height as the course is), in the middle, between brackets, with
rules and chevrons running out to the strip's ends where there is room.

usage: gen_minimap.py OUT.bin [PREVIEW.png]
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gen_gfx import MAP_LINES, MAP_TILE, MAP_TILES  # noqa: E402
from gen_tracks import TRACKS, course  # noqa: E402

STEP = 8                        # units between the points the course is drawn through
COLS = 20
X0, X1 = 3, 156                 # the strip: pixels across...
Y0, Y1 = 0, MAP_LINES - 2       # ...and lines (the last left blank: see fzero.asm StatISR)
TRACK, START = 1, 1             # colours: the course, the start line's tick
TALL = MAP_LINES > 16
STRETCH = 1.8                   # (TALL) how much wider for its height than the course it may be
BLOCK = 2048 if TALL else 1536  # a track's bytes in minimap.bin
if TALL:
    Y0, Y1 = 2, MAP_LINES - 4   # (a line of the brackets above and below, and a line clear)


DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]   # 45 degrees each


def legs(bends):
    """The course as a metro map's line: straight legs, each in one of 8 directions (every
    corner turns a multiple of 45 degrees, so every straight already runs in one).  A corner
    becomes sharp, where its entry and exit lines meet; a hairpin, the two ends of a bar across.
    -> [direction, length, [(lap distance from, to, along the leg from, to)...]] in lap order."""
    out = []

    def add(d, length, s0, s1):
        d %= 8
        if out and out[-1][0] == d:
            leg = out[-1]
        else:
            leg = [d, 0.0, []]
            out.append(leg)
        leg[2].append((s0, s1, leg[1], leg[1] + length))
        leg[1] += length

    def unit(h):
        return math.cos(h * math.pi / 4), math.sin(h * math.pi / 4)
    heading, s, i = 0, 0.0, 0
    while i < 64:
        level = (bends[i] & 127) - 32
        if level == 0:
            add(heading, 256.0, s, s + 256)
            s += 256
            i += 1
            continue
        cx = cy = 0.0                             # a corner: as many chunks as turn this way
        h = heading * math.pi / 4
        j = i
        while j < 64 and ((bends[j] & 127) - 32) * level > 0:
            turn = math.radians(((bends[j] & 127) - 32) * 90 / 16)
            for k in range(64):
                a = h + turn * (k + 0.5) / 64
                cx += 4 * math.cos(a)
                cy += 4 * math.sin(a)
            h += turn
            j += 1
        steps = round((h - heading * math.pi / 4) / (math.pi / 4))
        span = 256.0 * (j - i)
        e0, e1 = unit(heading), unit(heading + steps)
        if abs(steps) == 4:                       # a hairpin: in, across, back
            em = unit(heading + steps // 2)
            along = cx * e0[0] + cy * e0[1]
            across = cx * em[0] + cy * em[1]
            parts = [(heading, max(along, 0.0)), (heading + steps // 2, across), (heading + steps, max(-along, 0.0))]
        else:                                     # where the lines in and out meet
            det = e0[0] * e1[1] - e0[1] * e1[0]
            a = (cx * e1[1] - cy * e1[0]) / det
            b = (e0[0] * cy - e0[1] * cx) / det
            parts = [(heading, a), (heading + steps, b)]
        total = sum(L for _, L in parts)
        for d, L in parts:
            if L > 0:
                add(d, L, s, s + span * L / total)
                s += span * L / total
        heading += steps
        i = j
    assert heading % 8 == 0, "a lap turns once round"
    if len(out) > 1 and out[0][0] == out[-1][0]:  # the lap's last leg runs on into its first
        first = out.pop(0)
        last = out[-1]
        for s0, s1, a0, a1 in first[2]:
            last[2].append((s0 + 64 * 256, s1 + 64 * 256, last[1] + a0, last[1] + a1))
        last[1] += first[1]
    return out


def close(lg, unit):
    """Lengthen and shorten legs, each in proportion to its length and as little as can be,
    until the lap ends where it began (in units of `unit`: x and y scale apart)."""
    vec = [(DIRS[d][0] * unit[0], DIRS[d][1] * unit[1]) for d, _, _ in lg]
    lens = [leg[1] for leg in lg]
    gx = sum(v[0] * L for v, L in zip(vec, lens))
    gy = sum(v[1] * L for v, L in zip(vec, lens))
    w = [L * L for L in lens]
    a = sum(wi * v[0] * v[0] for wi, v in zip(w, vec))
    b = sum(wi * v[0] * v[1] for wi, v in zip(w, vec))
    d = sum(wi * v[1] * v[1] for wi, v in zip(w, vec))
    det = a * d - b * b
    lx = (-gx * d + gy * b) / det
    ly = (gx * b - gy * a) / det
    return [L + wi * (lx * v[0] + ly * v[1]) for L, wi, v in zip(lens, w, vec)]


MIN_LEG = 2                     # pixels: a hairpin's arms a line apart, with a gap between


def touching(dirs, p):
    """Pixels where legs that do not meet in the lap lie next to each other (they would read as
    one thick line, or cross)."""
    owner = {}
    x = y = 0
    n = len(dirs)
    for i, (d, k) in enumerate(zip(dirs, p)):
        for j in range(k + 1):
            owner.setdefault((x + DIRS[d][0] * j, y + DIRS[d][1] * j), set()).add(i)
        x += DIRS[d][0] * k
        y += DIRS[d][1] * k
    bad = 0
    for (cx, cy), legs_here in owner.items():
        for ox in (-1, 0, 1):
            for oy in (-1, 0, 1):
                for j in owner.get((cx + ox, cy + oy), ()):
                    for i in legs_here:
                        if min((i - j) % n, (j - i) % n) > 1:
                            bad += 1
    return bad


def layout(lg, rot):
    """Pixel lengths for the legs, turned rot * 45 degrees: across legs keep their share of the
    strip's width, up and down ones (and slants, which go as far up as across) their share of
    its height; the lap closed in whole pixels.  Of the sizes that fit, the one with the fewest
    legs lying against others, then the biggest."""
    dirs = [(d + rot) % 8 for d, _, _ in lg]
    lens = close([[d] + leg[1:] for d, leg in zip(dirs, lg)], (1, 1))
    lg2 = [[d, L, leg[2]] for d, L, leg in zip(dirs, lens, lg)]
    xs = ys = 0.0
    px, py = [0.0], [0.0]
    for d, L, _ in lg2:
        dx, dy = DIRS[d]
        f = L / math.hypot(dx, dy)
        xs += dx * f
        ys += dy * f
        px.append(xs)
        py.append(ys)
    width, height = max(px) - min(px), max(py) - min(py)
    best = None
    for kx in range(12):
        for ky in range(24):
            sx = (X1 - X0) / width * (1 - kx / 24)
            sy = (Y1 - Y0) / height * (1.3 - ky / 20)
            want = []
            for d, L, _ in lg2:
                dx, dy = DIRS[d]
                f = L / math.hypot(dx, dy)
                want.append(f * (sy if dy else sx))
            p = [max(MIN_LEG, round(t)) for t in want]
            if not (fix(p, want, dirs, 1, lambda d: True) and fix(p, want, dirs, 0, lambda d: DIRS[d][1] == 0)):
                continue
            x = y = 0
            pts = [(0, 0)]
            for d, n in zip(dirs, p):
                x += DIRS[d][0] * n
                y += DIRS[d][1] * n
                pts.append((x, y))
            w = max(q[0] for q in pts) - min(q[0] for q in pts)
            h = max(q[1] for q in pts) - min(q[1] for q in pts)
            if w > X1 - X0 or h > Y1 - Y0:
                continue
            key = (touching(dirs, p), -w - 8 * h)
            if best is None or key < best[0]:
                best = (key, (dirs, p, pts, lg2))
    if best is None:
        raise SystemExit("course map: no layout fits")
    return best[1] + (best[0][0],)


def fix(p, want, dirs, axis, may):
    """Make the legs' moves along an axis add up to 0, a pixel at a time, changing the legs that
    can best take it (those `may` allows, never below a pixel)."""
    for _ in range(400):
        r = sum(DIRS[d][axis] * n for d, n in zip(dirs, p))
        if r == 0:
            return True
        sign = 1 if r > 0 else -1
        best = None
        for i, d in enumerate(dirs):
            u = DIRS[d][axis]
            if u == 0 or not may(d):
                continue
            step = -sign * u                      # +1 or -1 to this leg's length
            if p[i] + step < MIN_LEG:
                continue
            cost = abs(p[i] + step - want[i]) / max(want[i], 1) - abs(p[i] - want[i]) / max(want[i], 1)
            if best is None or cost < best[0]:
                best = (cost, i, step)
        if best is None:
            return False
        p[best[1]] += best[2]
    return False


def aspect(lg):
    """How many times longer than wide the course is, as laid out (its legs' true lengths)."""
    x = y = 0.0
    xs, ys = [0.0], [0.0]
    for d, L, _ in lg:
        dx, dy = DIRS[d % 8]
        f = L / math.hypot(dx, dy)
        x += dx * f
        y += dy * f
        xs.append(x)
        ys.append(y)
    a = (max(xs) - min(xs)) / (max(ys) - min(ys))
    return max(a, 1 / a)


def decorate(img, x0, x1):
    """(TALL) Brackets round the map (x0..x1), and to either side of them a pair of dashed rules
    with chevrons between, pointing in at it."""
    top, bottom = 0, MAP_LINES - 2
    mid = (top + bottom) // 2
    for x, inward in ((x0 - 5, 1), (x1 + 5, -1)):
        for y in list(range(top, top + 3)) + list(range(bottom - 2, bottom + 1)):
            img[y][x] = TRACK
        for k in range(3):
            img[top][x + inward * k] = img[bottom][x + inward * k] = TRACK
    for xs in (range(4, x0 - 9), range(x1 + 10, 156)):
        for x in xs:
            if (x // 2) % 2 == 0:
                img[mid - 4][x] = img[mid + 4][x] = TRACK
    for cx in list(range(8, x0 - 13, 12)) + list(range(x1 + 14, 150, 12)):
        for k in range(3):
            x = cx + k if cx < 80 else cx + 2 - k
            img[mid - 2 + k][x] = img[mid + 2 - k][x] = 2


def track_map(t):
    """The course's picture and where a car at each step of the lap is on it.  (TALL: as near the
    course's shape as it can be; wider only if that keeps legs from lying against each other.)"""
    global X0, X1
    if not TALL:
        return track_map_in(t)[:2]
    a = aspect(legs(course(t["course"])))
    best = None
    for tenths in range(int(STRETCH * 10), 80, 4):
        w = int(min(150, max(40, a * (Y1 - Y0) * tenths / 10))) // 2 * 2
        X0, X1 = 80 - w // 2, 80 + w // 2
        img, steps, bad = track_map_in(t)
        if best is None or bad < best[0]:         # (wider only if that parts legs)
            best = (bad, img, steps)
        if not bad or w == 150:
            break
    _, img, steps = best
    xs = [x for row in img for x, v in enumerate(row) if v]
    if max(xs) - min(xs) < 116:
        decorate(img, min(xs) - 1, max(xs) + 1)
    return img, steps


def track_map_in(t):
    lg = legs(course(t["course"]))
    best = None
    for rot in range(0, 8, 2):                   # (a quarter turn at a time: the straights stay
        try:                                      # across and up)
            dirs, p, pts, lg2, bad = layout(lg, rot)
        except SystemExit:
            continue
        xs, ys = [q[0] for q in pts], [q[1] for q in pts]
        # no legs against each other first; then the most of it across; then the start low down
        across = sum(n for d, n in zip(dirs, p) if DIRS[d][1] == 0)
        start_low = -(0 - min(ys))
        key = (bad, -across, start_low)
        if best is None or key < best[0]:
            best = (key, dirs, p, pts, lg2)
    (bad, _, _), dirs, p, pts, lg2 = best
    if bad and not TALL:
        print(f"gen_minimap: track {TRACKS.index(t)}: {bad} pixels where legs lie against each other")
    ox = X0 + ((X1 - X0) - (max(q[0] for q in pts) - min(q[0] for q in pts))) // 2 - min(q[0] for q in pts)
    oy = Y0 + ((Y1 - Y0) - (max(q[1] for q in pts) - min(q[1] for q in pts))) // 2 - min(q[1] for q in pts)
    img = [[0] * (COLS * 8) for _ in range(MAP_LINES)]
    m = len(dirs)
    cover = {}                                    # pixel -> the legs on it
    for i, ((d, n), (x0, y0)) in enumerate(zip(zip(dirs, p), pts)):
        for k in range(n + 1):
            cover.setdefault((ox + x0 + DIRS[d][0] * k, oy + y0 + DIRS[d][1] * k), set()).add(i)
    rounded = set()                               # corners (leg i's start) cut off a pixel: a
    for i in range(m):                            # turn of 90 degrees or more, where no other leg
        turn = (dirs[i] - dirs[i - 1]) % 8        # needs the pixel
        if min(turn, 8 - turn) >= 2 and cover[(ox + pts[i][0], oy + pts[i][1])] <= {i, (i - 1) % m}:
            rounded.add(i)
    for (x, y), on in cover.items():
        if not any(i in rounded and (x, y) == (ox + pts[i][0], oy + pts[i][1]) for i in on):
            img[y][x] = TRACK
    where = {}                                    # lap distance (every 64 units) -> pixel, leg
    for i, ((d, n), (x0, y0), (_, L, pieces)) in enumerate(zip(zip(dirs, p), pts, lg2)):
        dx, dy = DIRS[d]
        total = pieces[-1][3]
        for s0, s1, a0, a1 in pieces:
            for st in range(int(math.ceil(s0 / 64)), int(math.ceil(s1 / 64))):
                along = a0 + (a1 - a0) * (st * 64 - s0) / (s1 - s0)
                k = min(n, int(along / total * n + 0.5))
                if k == 0 and i in rounded:
                    k = 1
                if k == n and (i + 1) % m in rounded:
                    k = n - 1
                where[st % 256] = (ox + x0 + dx * k, oy + y0 + dy * k, d)
    assert len(where) == 256, len(where)
    sx, sy, sd = where[0]                         # the start line: a tick either side, across
    for tx, ty in ((-DIRS[sd][1], DIRS[sd][0]), (DIRS[sd][1], -DIRS[sd][0])):
        if Y0 <= sy + ty <= Y1 and not img[sy + ty][sx + tx]:
            img[sy + ty][sx + tx] = START
    where = {i: (x, y) for i, (x, y, _) in where.items()}
    return img, [where[i] for i in range(256)], bad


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


# A gap in the road (fsub2's OLD PORT: tools/gen_data.py thing_table, GAP_FROM, GAP_LEN; it checks
# these): by track, the lap distances it runs between.
GAPS = {3: [(51 * 256 + 96, 51 * 256 + 512)],
        4: [(38 * 256 + 96, 38 * 256 + 512), (58 * 256 + 96, 58 * 256 + 512)]}
GAP_PIXELS = 2                  # the least of the course's line left out for it


def gap(img, steps, g):
    """The course's line is left out where the gap is, and a car there is drawn at the gap's
    nearer end (its dot's pixel is given back as course when it moves on: UpdateMap)."""
    steps = list(steps)
    first, last = (g[0] + 63) // 64, g[1] // 64 - 1      # the steps wholly in it
    out = []
    for st in range(first, last + 1):
        if steps[st] not in out:
            out.append(steps[st])
    st = last
    while len(out) < GAP_PIXELS:                         # (too small to see: on round the lap)
        st += 1
        if steps[st % 256] not in out:
            out.append(steps[st % 256])
    for x, y in out:
        assert sum(1 for q in set(steps) if abs(q[0] - x) <= 1 and abs(q[1] - y) <= 1) <= 3 + len(out), \
            "the gap is where the course's legs meet"
        img[y][x] = 0
    inside = [i for i in range(256) if steps[i] in out]
    mid = (inside[0] + inside[-1]) / 2
    before, after = steps[(inside[0] - 1) % 256], steps[(inside[-1] + 1) % 256]
    for i in inside:
        steps[i] = before if i <= mid else after
    return img, steps


def block(t):
    img, steps = track_map(t)
    for g in GAPS.get(TRACKS.index(t), ()):
        img, steps = gap(img, steps, g)
    assert all(v == 0 for v in img[MAP_LINES - 1]), "the map's last line must be blank"
    addr = [0x8000 + (MAP_TILE + (y >> 3) * COLS + (x >> 3)) * 16 + (y & 7) * 2 for x, y in steps]
    out = bytes(a & 255 for a in addr) + bytes(a >> 8 for a in addr)
    out += bytes(0x80 >> (x & 7) for x, _ in steps)
    out += tiles(img)
    assert len(out) == 768 + MAP_TILES * 16 <= BLOCK
    return out + bytes(BLOCK - len(out)), img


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
