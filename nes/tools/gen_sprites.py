#!/usr/bin/env python3
"""The sprites: fsub2's art (design/art, 8 x 8 Game Boy pixels to the cell) at 1.5 times the
size, cut into 8 x 16 pieces; the shapes the game draws by (PutShape in src/sprites.s).

    -> build/sprites.chr   4 KB pages: one for each of the four cars the player can have
                           (the car is in the same places in each), all else the same
       build/hulls.chr     the MMC5's second page: every hull in the rivals' liveries
       build/shapes.inc    the shapes: SH_* numbers and each one's list of pieces
usage: gen_sprites.py [OUTDIR] [PREVIEW.png]
"""
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nesfin as F  # noqa: E402  (tile_bytes; and fsub2's gen_data as F.GD)

GD = F.GD
ART = os.path.join(GD.DESIGN, "art")
CARS = ("arrow", "hornet", "bison", "comet")


def art(name, step=8):
    return GD.colour_numbers(os.path.join(ART, name))[::step, ::step]


def scale3x(a):
    """Scale3x (AdvMAME3x): three times the size, edges kept."""
    h, w = a.shape
    p = np.pad(a, 1, mode="edge")
    out = np.zeros((3 * h, 3 * w), dtype=a.dtype)
    for y in range(h):
        for x in range(w):
            A, B, C = p[y, x], p[y, x + 1], p[y, x + 2]
            D, E, Fv = p[y + 1, x], p[y + 1, x + 1], p[y + 1, x + 2]
            G, H, I = p[y + 2, x], p[y + 2, x + 1], p[y + 2, x + 2]
            o = [E] * 9
            if B != H and D != Fv:
                o[0] = D if D == B else E
                o[1] = B if (D == B and E != C) or (B == Fv and E != A) else E
                o[2] = Fv if B == Fv else E
                o[3] = D if (D == B and E != G) or (D == H and E != A) else E
                o[5] = Fv if (B == Fv and E != I) or (H == Fv and E != C) else E
                o[6] = D if D == H else E
                o[7] = H if (D == H and E != I) or (H == Fv and E != G) else E
                o[8] = Fv if H == Fv else E
            out[3 * y:3 * y + 3, 3 * x:3 * x + 3] = np.array(o).reshape(3, 3)
    return out


def half(a):
    """Half the size: of each 2 x 2 the colour most seen (the darker on a tie: outlines stay)."""
    h, w = a.shape[0] // 2, a.shape[1] // 2
    out = np.zeros((h, w), dtype=int)
    for y in range(h):
        for x in range(w):
            blk = a[2 * y:2 * y + 2, 2 * x:2 * x + 2].flatten().tolist()
            out[y, x] = max(set(blk), key=lambda v: (blk.count(v), v))
    return out


def x15(a):
    return half(scale3x(a))


def tall15(a):
    """One and a half times as tall, as wide as it was (the patches' pieces)."""
    h, w = a.shape
    rows = (np.arange(h * 3 // 2) * 2 + 1) // 3
    return a[rows]


class Sheet:
    """The sprite tiles (8 x 16 each, numbered in twos) and the shapes."""

    def __init__(self):
        self.cells = []                 # 16 x 8 arrays (or, a page's own: car -> the array)
        self.index = {}
        self.cells2 = []                # the second page's (the MMC5's: the rivals' hulls);
        self.index2 = {}                # a piece's cell there is 128 + its number
        self.shapes = []                # (name, [(dx, rows up, cell, flips, half)])
        self.names = {}

    def cell(self, px):
        key = px.tobytes()
        if key not in self.index:
            self.index[key] = len(self.cells)
            self.cells.append(px.copy())
        return self.index[key]

    def cell2(self, px):
        key = px.tobytes()
        if key not in self.index2:
            self.index2[key] = len(self.cells2)
            self.cells2.append(px.copy())
        return 128 + self.index2[key]

    def own(self, fn):
        """A cell that is each page's own: fn(the page's car) -> its 16 x 8 pixels."""
        self.cells.append(fn)
        return len(self.cells) - 1

    def cut(self, pic, mirror=False, lean=True, cell=None):
        """A picture -> pieces: its bottom row is the shape's bottom row, its middle column the
        shape's middle.  mirror: the right half is the left one flipped.  cell(px, r, c): the
        cell for a piece (self.cell(px) if not given)."""
        cell = cell or (lambda px, r, c: self.cell(px))
        h, w = pic.shape
        rows = -(-h // 16)
        canvas = np.zeros((rows * 16, -(-w // 8) * 8), dtype=int)
        canvas[rows * 16 - h:, :w] = pic
        pieces = []
        for r in range(rows):
            for c in range(canvas.shape[1] // 8):
                px = canvas[r * 16:r * 16 + 16, c * 8:c * 8 + 8]
                if not px.any():
                    continue
                x0 = c * 8
                dx = x0 - w // 2
                side = 0
                if lean:
                    side = 1 if dx + 8 <= 0 else (2 if dx >= 0 else 0)
                if mirror and w % 8 == 0 and x0 >= (w + 1) // 2:
                    continue                                    # (the left one's twin)
                pieces.append((dx, (rows - r) * 16 - 1, cell(px, r, c), 0, side))
                if mirror and w % 8 == 0 and x0 + 8 <= w // 2:
                    pieces.append((w - x0 - 8 - w // 2, (rows - r) * 16 - 1, cell(px, r, c), 0x40,
                                   2 if side == 1 else side))
        return pieces

    def shape(self, name, pieces, count=1):
        if name not in self.names:
            self.names[name] = len(self.shapes)
        self.shapes.append((name, pieces))


LIVERY_A = {1: 1, 2: 3, 3: 3}         # a rival's body in colour 1, its shade black
LIVERY_B = {1: 2, 2: 3, 3: 3}         # ... in colour 2


def recolour(a, m):
    out = np.zeros_like(a)
    for k, v in m.items():
        out[a == k] = v
    return out


def canopy(car, top=14):
    # The shade at the back (the engines and pods, row 14 down) alternates with
    # the body colour; the glass in front stays solid (the user, 2026-12-17: the
    # checker on the cockpit "doesn't look good--maybe it belongs at the back of
    # the vehicle where it's shaded").  In the two-colour rival liveries the
    # shade is black: the back a body-and-black checker, the glass black.
    # Do this after scaling, before cutting into tiles.
    y, x = np.indices(car.shape)
    car[(car == 2) & (y >= top) & ((x + y) % 2 == 0)] = 1
    return car


def piece_px(pic, r, c):
    """The 16 x 8 pixels of cut()'s piece (r, c) of a picture."""
    h, w = pic.shape
    rows = -(-h // 16)
    canvas = np.zeros((rows * 16, -(-w // 8) * 8), dtype=int)
    canvas[rows * 16 - h:, :w] = pic
    return canvas[r * 16:r * 16 + 16, c * 8:c * 8 + 8]


def far_pics(n):
    """A hull's three far sizes: fsub2's 12, 8 and 4 pixel cars at 16, 12 and 6 (the ARROW's
    are the files with no name on them)."""
    sfx = "" if n == "arrow" else "_" + n
    r12 = art(f"rival_12px{sfx}.png")
    full12 = np.concatenate([r12[4:, 2:], r12[4:, 2:][:, ::-1]], axis=1)      # 12 x 12
    idx = (np.arange(16) * 12) // 16
    return [full12[idx][:, idx], x15(art(f"rival_8px{sfx}.png")[8:, :]),
            x15(art(f"rival_4px{sfx}.png")[12:, 2:6])]


FAR = (("SH_RIV18", True), ("SH_RIV12", True), ("SH_RIV6", False))


def build(solo=False):
    sh = Sheet()
    blank = sh.cell(np.zeros((16, 8), dtype=int))                # tile 0: nothing
    # the player's car, 24 x 24: its six places are the first after the blank in every page
    # (The COMET, the hover car seen from behind, is mostly shade: all of it alternates with
    # the body, and up the road it is the body's colour, or a rival's, whose shade is black,
    # is a black lump: the user, 2026-12-20, "needs to be lightened a bit on NES".)
    cars = [canopy(x15(art(f"car_{n}.png")), 0 if n == "comet" else 14) for n in CARS]
    fars = [[np.where(f == 2, 1, f) for f in far_pics(n)] if n == "comet" else far_pics(n) for n in CARS]
    for k in range(3):                                          # (every hull's pieces in the same places)
        assert len({tuple((p[0], p[1], p[3], p[4]) for p in Sheet().cut(f[k], lean=FAR[k][1])) for f in fars}) == 1

    def car24(ci, k):
        canvas = np.zeros((32, 24), dtype=int)
        car = cars[ci]
        canvas[32 - car.shape[0]:, :car.shape[1]] = car
        return canvas[(k // 3) * 16:(k // 3) * 16 + 16, (k % 3) * 8:(k % 3) * 8 + 8]
    hero_cells = [sh.own(lambda ci, k=k: car24(ci, k)) for k in range(6)]
    hero = []
    for i, (r, c) in enumerate((r, c) for r in range(2) for c in range(3)):
        hero.append((c * 8 - 12, (2 - r) * 16 - 1, hero_cells[i], 0, (1, 0, 2)[c]))
    for k in range(4):
        sh.shape("SH_HERO" if k == 0 else None, hero)
    sh.shape("SH_RIV24", hero)
    # the player's own car further off (past the flag): its hull's 12-pixel car at 16, the 8
    # at 12, the 4 at 6, in its own colours: each page's own
    for k, (name, lean) in enumerate(FAR):
        sh.shape(name, sh.cut(fars[0][k], lean=lean, cell=lambda px, r, c, k=k: sh.own(
            lambda ci: piece_px(fars[ci][k], r, c))))
    # ... and the rivals': a body and black (the Color's shade black), the body in the
    # palette's colour 1 (A) or 2 (B), so that a palette has two liveries: the four sizes
    # for each, in the same order (SH_RIV24 + RIV_A, + RIV_B).  On the MMC5 every hull has its
    # set (+ RIV_HULL x the hull), in the second page, the same whatever the player's car;
    # the MMC3 has the one page, with room for one set: the hull after the player's own, so
    # that no rival is the player's car
    for h in range(1 if solo else 4):
        for var, m in (("A", LIVERY_A), ("B", LIVERY_B)):
            if solo:
                cells = [sh.own(lambda ci, k=k, m=m: recolour(car24((ci + 1) & 3, k), m)) for k in range(6)]
            else:
                cells = [sh.cell2(recolour(car24(h, k), m)) for k in range(6)]
            sh.shape(f"SH_RIV24{var}" if h == 0 else None,
                     [(dx, up, cells[hero_cells.index(c)], fl, sd) for dx, up, c, fl, sd in hero])
            for k, (name, lean) in enumerate(FAR):
                if solo:
                    cell = lambda px, r, c, k=k, m=m: sh.own(
                        lambda ci: recolour(piece_px(fars[(ci + 1) & 3][k], r, c), m))
                else:
                    cell = lambda px, r, c: sh.cell2(px)
                sh.shape(name + var if h == 0 else None, sh.cut(recolour(fars[h][k], m), lean=lean, cell=cell))
    riv = {"RIV_A": sh.names["SH_RIV24A"] - sh.names["SH_RIV24"],
           "RIV_B": sh.names["SH_RIV24B"] - sh.names["SH_RIV24"],
           "RIV_HULL": 8}
    # the car's shadow in the air: a blob 21 x 6
    blob = np.zeros((4, 14), dtype=int)
    for y, x0 in ((0, 4), (1, 1), (2, 1), (3, 4)):
        blob[y, x0:14 - x0] = 3
    sh.shape("SH_SHADOW", sh.cut(x15(blob), lean=False))
    # the patches' pieces: 8 wide, 12, 18 and 24 scanlines deep.  The art's colour numbers are
    # roles (1 arrows, 2 body, 3 specks); here in the sprites' palette 3 (1 dirt (orange),
    # 2 light (white), 3 black), the recharge in palette 2 (the green livery: 1 body, 3 black)
    roles = {"DIRT": {1: 1, 2: 1, 3: 3}, "HEAL": {1: 3, 2: 1, 3: 3}, "JUMP": {1: 2, 2: 3, 3: 3},
             "PAD": {1: 3, 2: 2, 3: 2}}
    for kind in ("DIRT", "HEAL", "JUMP", "PAD"):
        for i, (name, deep) in enumerate((("patch_8.png", 8), ("patch_12.png", 12), ("patch_16.png", 16))):
            pic = tall15(recolour(art(name)[16 - deep:, :], roles[kind]))
            pieces = sh.cut(pic, lean=False)
            sh.shape(f"SH_{kind}" if i == 0 else None, [(-4,) + p[1:] for p in pieces])
    # barriers and ramps, as fsub2's gen_data.py draws them, at five sizes: 40, 32, 24, 12, 6
    c = art("barrier_32.png")
    m = np.where(c == 3, 3, np.where(c == 0, 0, 1))
    for y in [y for y in range(16) if (c[y] == 0).any()]:
        m[y] = np.where(c[y] == 0, 3, 0)
    barrier = np.concatenate([m, m[:, ::-1]], axis=1)             # 32 x 16
    ramp = np.zeros((16, 32), dtype=int)
    for y in range(3, 16):
        inset = (15 - y) * 7 // 12
        ramp[y, inset:32 - inset] = 3
    ramp[3:5, 7:25] = 1
    for top in (6, 10):
        for k in range(5):
            for x in (15 - k, 16 + k, 14 - k, 17 + k, 13 - k, 18 + k):
                if top + k < 15:
                    ramp[top + k, x] = 1
    barrier = np.where(barrier == 1, 2, barrier)                 # (the light: palette 3's 2)
    ramp = np.where(ramp == 1, 2, ramp)
    for name, full in (("SH_BAR", barrier), ("SH_RAMP", ramp)):
        for i, w in enumerate((40, 32, 24, 12, 6)):
            h = w // 2
            small = full[(np.arange(h) * 16) // h][:, (np.arange(w) * 32) // w]
            if w == 6 and name == "SH_BAR":
                small = np.full((3, 6), 3)
            sh.shape(name if i == 0 else None, sh.cut(small, mirror=w >= 24, lean=False))
    # the wreck: noise, four pieces dense and four thin (as fsub2's)
    reg = 0xA5
    for thin in (False, True):
        for k in range(4):
            px = np.zeros((16, 8), dtype=int)
            for y in range(16):
                planes = []
                for _ in range(2):
                    reg = (reg >> 1) ^ (0xB8 if reg & 1 else 0)
                    v = reg & ((reg >> 1) | ((reg & 1) << 7)) if thin else reg
                    planes.append(v)
                for x in range(8):
                    px[y, x] = ((planes[0] >> (7 - x)) & 1) | (((planes[1] >> (7 - x)) & 1) << 1)
            sh.shape("SH_WRECK" if not thin and k == 0 else None, [(-4, 15, sh.cell(px), 0, 0)])
    # the player's mark on the course map
    mk = np.zeros((16, 8), dtype=int)
    for y, xs in enumerate(((1,), (0, 1, 2), (0, 2))):
        for x in xs:
            mk[y, x] = 1
    mark_cell = sh.cell(mk)
    sh.shape("SH_MARK", [(-1, 2, mark_cell, 0, 0)])
    dot = np.zeros((16, 8), dtype=int)                # a rival on the course map: a pixel (two wide)
    dot[0, 0:2] = 1
    sh.consts = dict(riv, SPR_DOT=2 * sh.cell(dot))
    # the status bar's energy cells, as sprites so that they can be coloured (the Color's
    # green, amber, red): its tiles' white is the sprite's colour 1 (bright), its greys 2 (dim),
    # black clear
    hud = np.array([0, 1, 3, 2])[GD.colour_numbers(os.path.join(ART, "hud_tiles.png"))[::4, ::4]]
    to_spr = np.array([0, 3, 3, 1])                   # (dim: black; a palette's 2 is a livery)
    for k, name in enumerate(("FULL", "HALF", "EMPTY")):
        i = GD.HUD_ORDER.index(name)
        cell = np.zeros((16, 8), dtype=int)
        cell[:8] = to_spr[hud[(i // 16) * 8:(i // 16) * 8 + 8, (i % 16) * 8:(i % 16) * 8 + 8]]
        n = sh.cell(cell)
        if k == 0:
            sh.consts["SPR_CELL"] = 2 * n
        assert 2 * n == sh.consts["SPR_CELL"] + 2 * k, "the cells' tiles one after another"
    # the place past the flag: 1ST .. 8TH, three 16 x 16 glyphs each (fsub2's result_glyphs)
    res = GD.result_glyphs()
    for place in range(8):
        pieces = []
        for g in range(3):
            for tx in range(2):
                raw = res[place * 192 + g * 64 + tx * 32:place * 192 + g * 64 + tx * 32 + 32]
                px = np.zeros((16, 8), dtype=int)
                for y in range(16):
                    lo, hi = raw[2 * y], raw[2 * y + 1]
                    for x in range(8):
                        px[y, x] = ((lo >> (7 - x)) & 1) | (((hi >> (7 - x)) & 1) << 1)
                pieces.append((g * 16 + tx * 8 - 24, 15, sh.cell(px), 0, 0))
        sh.shape("SH_PLACE" if place == 0 else None, pieces)
    return sh, cars


def main():
    args = [a for a in sys.argv[1:] if a != "--solo"]
    out = args[0] if args else os.path.join(HERE, "..", "build")
    # MMC3 clocks its counter from sprite fetches at $1000. The low
    # tile bit selects that pattern table for every 8x16 sprite.
    solo = "--solo" in sys.argv
    sh, cars = build(solo)
    assert len(sh.cells) <= 128 and len(sh.cells2) <= 128, (len(sh.cells), len(sh.cells2))
    pages = []
    for ci in range(len(cars)):
        page = bytearray()
        for px in sh.cells:
            if callable(px):
                px = px(ci)
            page += F.tile_bytes(px[:8]) + F.tile_bytes(px[8:])
        pages.append(bytes(page).ljust(4096, b"\0"))
    with open(os.path.join(out, "sprites.chr"), "wb") as f:
        f.write(b"".join(pages))
    if not solo:                                        # the MMC5's second page: the hulls
        with open(os.path.join(out, "hulls.chr"), "wb") as f:
            f.write(b"".join(F.tile_bytes(px[:8]) + F.tile_bytes(px[8:]) for px in sh.cells2).ljust(4096, b"\0"))
    lines = ["; generated by tools/gen_sprites.py"]
    for i, (name, _p) in enumerate(sh.shapes):
        if name:
            lines.append(f"{name} = {i}")
    allp = [p for _n, ps in sh.shapes for p in ps]
    sh.consts["SH_DXMIN"] = min(p[0] for p in allp)
    sh.consts["SH_DXMAX"] = max(p[0] for p in allp)
    sh.consts["SH_UPMAX"] = max(p[1] for p in allp)
    if solo:
        for key in ("SPR_DOT", "SPR_CELL"):
            sh.consts[key] |= 1
    for k, v in sh.consts.items():
        lines.append(f"{k} = {v}")
    lines.append(f"SH_COUNT = {len(sh.shapes)}")
    lines.append("ShapeTab:")
    for i in range(len(sh.shapes)):
        lines.append(f"    .word Shape{i}")
    for i, (_n, pieces) in enumerate(sh.shapes):
        lines.append(f"Shape{i}:\n    .byte {len(pieces)}")
        for dx, up, cell, flips, side in pieces:
            lines.append(f"    .byte <({dx}), {up}, {2 * (cell & 127) + (1 if solo else cell >> 7)}, ${flips:02X}, {side}")
    with open(os.path.join(out, "shapes.inc"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"gen_sprites: {len(sh.cells)} sprite tiles of 128, {len(sh.cells2)} in the hulls' page, {len(sh.shapes)} shapes")
    if len(args) > 1:                               # a sheet of every shape, to look at
        grey = np.array([40, 255, 150, 0], dtype=np.uint8)
        sheet = np.full((70, 60 * len(sh.shapes) + 300), 90, dtype=np.uint8)
        x0 = 4
        for i, (_n, pieces) in enumerate(sh.shapes):
            if not pieces:
                continue
            lo = min(p[0] for p in pieces)
            hi = max(p[0] for p in pieces) + 8
            for dx, up, cell, flips, side in pieces:
                px = sh.cells2[cell - 128] if cell >= 128 else sh.cells[cell]
                if callable(px):
                    px = px(0)
                if flips & 0x40:
                    px = px[:, ::-1]
                y = 60 - up
                for yy in range(16):
                    for xx in range(8):
                        if px[yy, xx]:
                            sheet[y + yy, x0 + dx - lo + xx] = grey[px[yy, xx]]
            x0 += hi - lo + 4
        Image.fromarray(sheet[:, :x0]).resize((x0 * 3, 210), Image.NEAREST).save(args[1])


if __name__ == "__main__":
    main()
