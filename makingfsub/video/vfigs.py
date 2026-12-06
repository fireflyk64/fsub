#!/usr/bin/env python3
"""Figures drawn for the video at its own size (1800 x 940, the figure area of a 1920 x 1080 frame), from one
frame of the video's race taken apart by `node race.cjs dump` (~/.cache/fsubvideo/dump/c0 .. c4: the same frame
with COLOUR OFF and each hour).

    python3 vfigs.py            -> figs/v-tiles.png (where each pixel comes from: VRAM banks, maps, sprites)
                                   figs/v-liveries.png (one car, the sprite palettes, the hours)
"""
import json
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FSUB2 = HERE.parent.parent / "fsub2"
DUMP = Path(os.environ.get("FSUBVID_CACHE", Path.home() / ".cache/fsubvideo")) / "dump"
OUT = HERE / "figs"
FW, FH = 1800, 940

BG = (20, 22, 26)
PANEL = (30, 33, 39)
INK = (230, 232, 236)
QUIET = (150, 158, 170)
FAINT = (70, 76, 86)
ORANGE = (255, 166, 48)
CYAN = (64, 208, 255)
PINK = (255, 95, 162)
GREEN = (125, 220, 111)
YELLOW = (255, 204, 34)
FALSE = np.array([[27, 42, 65], [141, 153, 174], [46, 196, 182], [255, 159, 28]], dtype=np.uint8)
HOURS = ("COLOUR OFF", "MORNING", "AFTERNOON", "SUNSET", "EVENING")


def font(size, kind="body"):
    f = {"body": "/usr/share/fonts/opentype/inter/Inter-Regular.otf",
         "semi": "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf",
         "mono": "/usr/share/fonts/truetype/noto/NotoSansMono-Regular.ttf"}[kind]
    return ImageFont.truetype(f, size)


def up(rgb, s):
    im = Image.fromarray(np.ascontiguousarray(rgb).astype(np.uint8), "RGB")
    return im.resize((im.width * s, im.height * s), Image.NEAREST)


class Dump:
    def __init__(self, d):
        self.d = Path(d)
        self.state = json.load(open(self.d / "state.json"))

    def rgba(self, name):
        return np.fromfile(self.d / (name + ".rgba"), np.uint8).reshape(144, 160, 4)[:, :, :3].astype(np.int16)

    def screen(self):
        return self.rgba("screen").astype(np.uint8)

    def source(self):
        """Per pixel: 0 bank-0 background tile, 1 bank-1 background tile, 2 sprite."""
        s = self.rgba("screen")
        moved = lambda *names: np.any([np.abs(self.rgba(n) - s).sum(2) > 0 for n in names], axis=0)
        src = np.full((144, 160), -1)
        src[moved("b0", "b0z")] = 0
        src[moved("b1", "b1z")] = 1
        src[moved("sprz")] = 2          # (a sprite's tiles cleared: it is see-through there, so only its own pixels change)
        return src

    def bin(self, name):
        return np.fromfile(self.d / (name + ".bin"), np.uint8)

    def palettes(self, name):
        raw = self.bin(name)
        c = raw[0::2].astype(int) | (raw[1::2].astype(int) << 8)
        rgb = np.stack([(c & 31), (c >> 5) & 31, (c >> 10) & 31], 1) * 255 // 31
        return rgb.reshape(8, 4, 3)


def tiles(vram, first, count, cols):
    """Tile pixels (colour numbers) from VRAM bytes (the bank from $8000), `count` tiles from tile `first`."""
    rows = (count + cols - 1) // cols
    out = np.zeros((rows * 8, cols * 8), int)
    for k in range(count):
        t = vram[(first + k) * 16:(first + k) * 16 + 16]
        lo, hi = t[0::2], t[1::2]
        for y in range(8):
            for x in range(8):
                out[(k // cols) * 8 + y, (k % cols) * 8 + x] = ((lo[y] >> (7 - x)) & 1) | (((hi[y] >> (7 - x)) & 1) << 1)
    return out


def label(dr, xy, s, size=26, fill=INK, kind="body", anchor="la"):
    dr.text(xy, s, font=font(size, kind), fill=fill, anchor=anchor)


def fig_tiles(dmp):
    im = Image.new("RGB", (FW, FH), BG)
    dr = ImageDraw.Draw(im)
    label(dr, (0, 0), "Where each pixel of one frame comes from", 40, INK, "semi")
    label(dr, (0, 52), "the frame drawn again with each part of video memory blanked: what changes came from it", 24, QUIET)
    S, Y0 = 4, 96
    scr = dmp.screen()
    src = dmp.source()
    im.paste(up(scr, S), (0, Y0))
    col = np.zeros((144, 160, 3), np.uint8)
    col[:] = (46, 50, 58)
    col[src == 0] = CYAN
    col[src == 1] = ORANGE
    col[src == 2] = PINK
    # (keep a little of the picture in it, so the shapes read)
    lum = scr.astype(np.float32).mean(2, keepdims=True) / 255.0
    col = (col.astype(np.float32) * (0.55 + 0.45 * lum)).astype(np.uint8)
    PX = 640 + 40
    im.paste(up(col, S), (PX, Y0))
    # the screen's bands
    bands = [(0, 23, "lines 0-22", "course map", "map $9C00, one scroll"),
             (23, 56, "lines 23-55", "sky and skyline", "map $9C00, one scroll from the heading"),
             (56, 136, "lines 56-135", "ground, 80 lines", "map $9800: SCY, SCX and\na palette on every line"),
             (136, 144, "lines 136-143", "status bar", "the window")]
    LX = PX + 640 + 36
    for a, b, lines, what, how in bands:
        y0, y1 = Y0 + a * S, Y0 + b * S
        dr.line((LX - 20, y0 + 2, LX - 20, y1 - 3), fill=FAINT, width=3)
        if b - a >= 20:
            label(dr, (LX, y0 + 4), what, 28, INK, "semi")
            label(dr, (LX, y0 + 40), lines, 22, QUIET, "mono")
            for n, part in enumerate(how.split("\n")):
                label(dr, (LX, y0 + 70 + n * 28), part, 22, QUIET)
        else:
            label(dr, (LX, y0 - 2), what + "  ·  " + how, 22, QUIET)
    yflip = Y0 + 56 * S
    for x0 in (0, PX):
        dr.line((x0, yflip, x0 + 640, yflip), fill=YELLOW, width=3)
    label(dr, (LX, yflip - 30), "LCDC flips to the ground's map here", 22, YELLOW)
    # legend
    ly = Y0 + 144 * S + 14
    for k, (c, t) in enumerate(((CYAN, "VRAM bank 0 tiles"), (ORANGE, "VRAM bank 1 tiles"), (PINK, "sprites"))):
        x = PX + k * 260
        dr.rectangle((x, ly + 4, x + 22, ly + 26), fill=c)
        label(dr, (x + 32, ly), t, 24, INK)
    label(dr, (0, ly), "the screen: 160 x 144", 24, QUIET)
    # the tiles themselves, as colour numbers
    v0, v1 = dmp.bin("vram0"), dmp.bin("vram1")
    TY = ly + 46
    sheets = [("bank 0: 256 background tiles", tiles(v0, 128, 256, 32)),
              ("bank 1: 256 more, by the attribute byte", tiles(v1, 128, 256, 32)),
              ("$8000: sprite tiles", tiles(v0, 0, 128, 16))]
    x = 0
    for name, px in sheets:
        img = up(FALSE[px], 2)
        im.paste(img, (x, TY + 32))
        label(dr, (x, TY), name, 22, QUIET)
        x += img.width + 40
    OUT.mkdir(exist_ok=True)
    im.save(OUT / "v-tiles.png")
    print("v-tiles.png", im.size)


def fig_liveries(dumps):
    im = Image.new("RGB", (FW, FH), BG)
    dr = ImageDraw.Draw(im)
    label(dr, (0, 0), "One car, its sprite palettes, and the hours", 40, INK, "semi")
    main = dumps[3] if 3 in dumps else dumps[max(dumps)]
    S, Y0 = 3, 80
    im.paste(up(main.screen(), S), (0, Y0))
    label(dr, (0, Y0 + 144 * S + 10), "on screen (SUNSET)", 22, QUIET)
    # the car's art, as stored (the design's PNGs are drawn 8 times over): 16 px car, 12, 8 and 4 px
    art = Path(FSUB2 / "design/art")
    pal = main.palettes("obpal")

    def numbers(f, w):
        g = np.array(Image.open(art / f).convert("L")).astype(int)[::8, ::8]
        return ((255 - g + 42) // 85)[:16, :w]

    def paint(num, p, sc):
        rgb = pal[p][np.clip(num, 0, 3)].astype(np.uint8)
        rgb[num == 0] = BG
        return up(rgb, sc)

    half12 = numbers("rival_12px.png", 8)
    cols12 = np.nonzero(half12.any(0))[0]
    half12 = half12[:, :cols12.max() + 1]
    cars = [("16 px", numbers("car_arrow.png", 16)), ("12 px", np.concatenate([half12, half12[:, ::-1]], 1)),
            ("8 px", numbers("rival_8px.png", 8)), ("4 px", numbers("rival_4px.png", 8))]
    x = 520
    label(dr, (x, Y0 - 4), "one car at four sizes (colour numbers)", 24, QUIET)
    for name, num in cars:
        rgb = FALSE[np.clip(num, 0, 3)]
        rgb[num == 0] = BG
        cols = np.nonzero(num.any(0))[0]
        rows = np.nonzero(num.any(1))[0]
        num_c = num[rows.min():rows.max() + 1, cols.min():cols.max() + 1]
        rgb = rgb[rows.min():rows.max() + 1, cols.min():cols.max() + 1]
        im.paste(up(rgb, 6), (x, Y0 + 36 + (16 - num_c.shape[0]) * 6))
        label(dr, (x, Y0 + 36 + 96 + 8), name, 22, QUIET)
        x += max(num_c.shape[1] * 6, 60) + 40
    # the eight sprite palettes, each with the car in it
    PX, PY = 520, Y0 + 190
    label(dr, (PX, PY), "eight sprite palettes: the player, six liveries, the patches (colour 0 is see-through)", 24, QUIET)
    big = cars[0][1]
    for p in range(8):
        cx, cy = PX + (p % 4) * 300, PY + 44 + (p // 4) * 150
        im.paste(paint(big if p < 7 else numbers("patch_16.png", 16), p, 6), (cx, cy))
        label(dr, (cx + 112, cy + 6), "OBJ palette %d" % p, 22, INK, "mono")
        for c in range(1, 4):
            dr.rectangle((cx + 112 + (c - 1) * 46, cy + 40, cx + 112 + (c - 1) * 46 + 38, cy + 72),
                         fill=tuple(int(v) for v in pal[p, c]))
        label(dr, (cx + 112, cy + 80), "the player" if p == 0 else "rival livery %d" % p if p < 7 else "dirt and pads", 20, QUIET)
    # the hours: the same frame, five paints
    HY = 600
    label(dr, (0, HY - 36), "the same frame, the menu's COLOUR: only the palettes differ", 24, QUIET)
    x = 0
    for c in range(5):
        if c in dumps:
            img = up(dumps[c].screen(), 2)
            im.paste(img, (x, HY))
            label(dr, (x, HY + 288 + 6), HOURS[c], 22, YELLOW if c else INK, "semi")
        x += 320 + 47
    im.save(OUT / "v-liveries.png")
    print("v-liveries.png", im.size)


if __name__ == "__main__":
    dumps = {c: Dump(DUMP / ("c%d" % c)) for c in range(5) if (DUMP / ("c%d" % c) / "state.json").exists()}
    OUT.mkdir(exist_ok=True)
    fig_tiles(dumps[3] if 3 in dumps else dumps[min(dumps)])
    fig_liveries(dumps)
