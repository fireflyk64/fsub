#!/usr/bin/env python3
"""What is on the screen beside the ground: the course map, the sky, the status bar, and the
ground with no road for a gap in it.  They are in the third nametable (the MMC5's own RAM),
32 x 30 cells:

    rows 0, 1    blank: above and below the course map (scanlines 0..15, 40..55)
    rows 2..4    the course map: the Game Boy's 20 x 3 cells, one pixel for one     16..39
    row 5        the status bar                                                     216..223
    rows 6, 7    the sky's picture, its lines 16..31 (stars, the skyline)           56..71
    row 8        ... lines 32..39 (the glow at the skyline's feet)                  72..79
    row 10       ... lines 40..47 (the far city band)                               80..87
    rows 12..29  the ground's tile rows 0..17 over again with no road (a gap in it): in each
                 half of a row the city's tiles of that side, moved in to the middle and
                 repeated outward (the Game Boy's GapRows); its tiles are the ground's own
                 (the line's tile page has them)

The sky's three parts have a palette each, and a palette goes by 16 x 16 pixels here: so the
far band is two rows further down the nametable, and the line interrupt steps over the row
between.  A palette is the backdrop and three colours, the backdrop the same for all four:
it is the darkest colour (the streets', the silhouettes'), and each part's pixels are numbered
to suit (the Game Boy's sky palettes have their dark colour at different numbers).

The tiles: a 4 KB page for each track (blank, map, sky), one for the status bar and the
menu's letters.  For each track 1024 bytes: the third nametable as a race starts.
(tools/gen_nes.py puts what build() returns into the cartridge.)
"""
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nesfin as F  # noqa: E402
import nesground as NG  # noqa: E402

GD = F.GD
ART = os.path.join(GD.DESIGN, "art")
MAP_ROW, MAP_COL = 2, 6             # where the course map's 20 x 3 cells are
SKY_ROWS = (6, 7, 8, 10)            # the nametable row of the sky's tile rows 2..5
HUD_ROW, HUD_COL = 5, 6             # the status bar: the Game Boy's 20 cells in the middle
GAP_ROW = 12                        # the ground's tile rows with no road, from here
GAP_TILE_ROWS = 18

# the 2C02's colours (as Mesen has them)
NES_RGB = [0x666666, 0x002A88, 0x1412A7, 0x3B00A4, 0x5C007E, 0x6E0040, 0x6C0600, 0x561D00,
           0x333500, 0x0B4800, 0x005200, 0x004F08, 0x00404D, 0x000000, 0x000000, 0x000000,
           0xADADAD, 0x155FD9, 0x4240FF, 0x7527FE, 0xA01ACC, 0xB71E7B, 0xB53120, 0x994E00,
           0x6B6D00, 0x388700, 0x0C9300, 0x008F32, 0x007C8D, 0x000000, 0x000000, 0x000000,
           0xFFFEFF, 0x64B0FF, 0x9290FF, 0xC676FF, 0xF36AFF, 0xFE6ECC, 0xFE8170, 0xEA9E22,
           0xBCBE00, 0x88D800, 0x5CE430, 0x45E082, 0x48CDDE, 0x4F4F4F, 0x000000, 0x000000,
           0xFFFEFF, 0xC0DFFF, 0xD3D2FF, 0xE8C8FF, 0xFBC2FF, 0xFEC4EA, 0xFECCC5, 0xF7D8A5,
           0xE4E594, 0xCFEF96, 0xBDF4AB, 0xB3F3CC, 0xB5EBF2, 0xB8B8B8, 0x000000, 0x000000]
GREYS = (0x0F, 0x2D, 0x00, 0x10, 0x3D, 0x30)
USABLE = [i for i in range(64) if i not in (0x0D, 0x0E, 0x1D, 0x1E, 0x1F, 0x20, 0x2E, 0x2F, 0x3E, 0x3F)]


def nes_colour(r, g, b):
    """A Game Boy Color colour (0..31 each) -> the nearest of the NES's."""
    want = np.array([r, g, b]) * 255.0 / 31.0
    best = None
    for i in (GREYS if r == g == b else USABLE):
        c = np.array([(NES_RGB[i] >> 16) & 255, (NES_RGB[i] >> 8) & 255, NES_RGB[i] & 255], dtype=float)
        d = c - want
        # (a grey stays a grey: what is off in hue counts for more than what is off in light)
        lum = d.mean()
        dist = 2 * lum * lum + ((d - lum) ** 2).sum() * 1.5
        if best is None or dist < best[0]:
            best = (dist, i)
    return best[1]


def gb_colours(data):
    """Palette bytes (15-bit colours, two bytes each) -> list of (r, g, b)."""
    out = []
    for i in range(0, len(data), 2):
        c = data[i] | (data[i + 1] << 8)
        out.append((c & 31, (c >> 5) & 31, (c >> 10) & 31))
    return out


def minimap(build):
    path = os.path.join(build, "minimap.bin")
    if not os.path.exists(path):
        env = dict(os.environ, BORDER="2")
        env.pop("DMG", None)
        subprocess.check_call([sys.executable, os.path.join(F.NG.FSUB2, "tools", "minimap", "gen_minimap.py"),
                               path], env=env)
    return open(path, "rb").read()


def gb_tile(raw):
    """16 bytes of a Game Boy tile -> 8 x 8 colour numbers."""
    px = np.zeros((8, 8), dtype=int)
    for y in range(8):
        lo, hi = raw[2 * y], raw[2 * y + 1]
        for x in range(8):
            px[y, x] = ((lo >> (7 - x)) & 1) | (((hi >> (7 - x)) & 1) << 1)
    return px


class Page:
    """A 4 KB page of 8 x 8 tiles being filled."""

    def __init__(self):
        self.tiles = [np.zeros((8, 8), dtype=int)]
        self.index = {self.tiles[0].tobytes(): 0}

    def add(self, px, own=False):
        k = px.tobytes()
        if own or k not in self.index:
            self.tiles.append(px.copy())
            if k not in self.index:
                self.index[k] = len(self.tiles) - 1
            return len(self.tiles) - 1
        return self.index[k]

    def data(self):
        assert len(self.tiles) <= 256, len(self.tiles)
        return b"".join(F.tile_bytes(t) for t in self.tiles).ljust(4096, b"\0")


def bar_page():
    """The status bar's tiles (fsub2's, in its order: HUD_ORDER) and the menu's letters."""
    page = Page()
    ids = {}
    hud = np.array([0, 1, 3, 2])[GD.colour_numbers(os.path.join(ART, "hud_tiles.png"))[::4, ::4]]
    for i, name in enumerate(GD.HUD_ORDER):
        ids[name] = page.add(hud[(i // 16) * 8:(i // 16) * 8 + 8, (i % 16) * 8:(i % 16) * 8 + 8],
                             own=name != "BLANK")
    assert all(ids[str(n + 1)] == ids["1"] + n for n in range(8))
    assert all(ids[f"BAR{n}"] == ids["BAR0"] + n for n in range(5))
    assert ids["HALF"] == ids["FULL"] + 1 and ids["EMPTY"] == ids["FULL"] + 2
    font = np.array([0, 1, 3, 2])[GD.colour_numbers(os.path.join(ART, "menu_font.png"))[::4, ::4]]
    letters = " ABCDEFGHIKLMNOPRSTUVWXY>-"
    font0 = len(page.tiles)
    for i in range(len(letters)):
        page.tiles.append(font[(i // 13) * 8:(i // 13) * 8 + 8, (i % 13) * 8:(i % 13) * 8 + 8])
    return page, ids, font0, letters


def track_screen(t, track, mm, ids):
    """-> (the track's page, its 1024 bytes of nametable, the course map's x and y by step)."""
    page = Page()
    nt = np.zeros((30, 32), dtype=int)
    attr = np.zeros((15, 16), dtype=int)                  # a palette for each 16 x 16
    attr[:, :] = 1
    attr[4, :] = 2                                        # rows 8, 9: the glow
    attr[5, :] = 3                                        # rows 10, 11: the far band
    attr[6:, :] = 0                                       # rows 12..: the ground's
    # --- the ground with no road (a gap in it)
    g = F.ground(F.style_of(track))
    for ty in range(GAP_TILE_ROWS):
        lo = min(NG.void_left(m) for m in range(ty * 8, ty * 8 + 8))
        n = max(1, lo // 8)                               # tiles from each edge clear of the road
        for k in range(16):
            nt[GAP_ROW + ty, 15 - k] = g.map[ty, n - 1 - k % n]
            nt[GAP_ROW + ty, 16 + k] = g.map[ty, 64 - n + k % n]
    # --- the course map: the Game Boy's tiles (course 1, marks 2, a car 3: here grey 2, white 3)
    m = mm[t * 2048:(t + 1) * 2048]
    lut = np.array([0, 2, 3, 3])
    for i in range(60):
        nt[MAP_ROW + i // 20, MAP_COL + i % 20] = page.add(lut[gb_tile(m[768 + 16 * i:784 + 16 * i])])
    xs, ys = bytearray(256), bytearray(256)
    for i in range(256):
        a = m[i] | (m[256 + i] << 8)
        tile, row = (a - 0x8000) // 16 - 196, (a & 15) // 2
        bit = m[512 + i]
        xs[i] = MAP_COL * 8 + (tile % 20) * 8 + (7 - bit.bit_length() + 1)
        ys[i] = MAP_ROW * 8 + (tile // 20) * 8 + row
    # --- the sky: its tile rows 2..5, each numbered for its palette (the dark colour is 0)
    sky = GD.sky_picture(os.path.join(ART, f"sky_{track['skyline']}.png"), track["skyline"] == "oldtown")
    luts = {2: np.array([1, 0, 2, 3]), 3: np.array([1, 0, 2, 3]),       # sky, dark, buildings, lights
            4: np.array([1, 0, 2, 3]),                                  # glow, dark, buildings, the band
            5: np.array([3, 2, 1, 0])}                                  # the far band: light .. dark
    for ty, row in zip((2, 3, 4, 5), SKY_ROWS):
        for tx in range(32):
            nt[row, tx] = page.add(luts[ty][sky[ty * 8:ty * 8 + 8, tx * 8:tx * 8 + 8]])
    # --- the status bar: as the Game Boy's HudRow (its tiles are in the bar's own page)
    row = ["P", "8", "BLANK", "L", "1", "SLASH", "3", "BLANK", "BARL", "BAR0", "BAR0", "BAR0", "BAR0",
           "BARR", "BLANK", "BLANK", "BLANK", "BLANK", "BLANK", "BLANK"]   # (the cells: sprites)
    for i, name in enumerate(row):
        nt[HUD_ROW, HUD_COL + i] = ids[name]
    out = bytearray(nt.flatten().tolist())
    for by in range(8):
        for bx in range(8):
            v = 0
            for k, (dy, dx) in enumerate(((0, 0), (0, 1), (1, 0), (1, 1))):
                y, x = 2 * by + dy, 2 * bx + dx
                v |= (attr[y, x] if y < 15 else 0) << (2 * k)
            out.append(v)
    assert len(out) == 1024
    return page, bytes(out), bytes(xs), bytes(ys)


def sprite_palettes(colour):
    """The sprites' four palettes: the player's car (white, grey, black), then two liveries
    each (body, body, black: a rival's shade is black), the Color's red and blue, green and
    purple, orange and white (in yellow's place); the energy cells' bright colour is each
    one's first (red, green, amber), the recharge patch the green, and the third is the
    patches' too (the dirt orange, the light white).  In grey with COLOUR OFF."""
    n = lambda c: nes_colour(*c)
    if not colour:
        return [0x0F, 0x30, 0x2D, 0x0F, 0x0F, 0x10, 0x00, 0x0F, 0x0F, 0x3D, 0x2D, 0x0F, 0x0F, 0x00, 0x30, 0x0F]
    return [0x0F, 0x30, 0x2D, 0x0F,
            0x0F, n((31, 12, 8)), n((8, 20, 31)), 0x0F,
            0x0F, n((10, 28, 10)), n((28, 12, 30)), 0x0F,
            0x0F, n((31, 20, 6)), 0x30, 0x0F]


def palette_sets():
    """For each track, each COLOUR (off, then the four hours) and each of the track's three
    sceneries: the background's 16 colours and the sprites' 16.

    The ground's palette is four shades, entry n being shade 3 - n: the streets (the
    backdrop: every palette's first colour), the walls, the ROAD, the lit roofs.  On the Color
    the road has a colour of its own beside the buildings' four; here it shares the entry of
    their second shade, which therefore stays the road's grey whatever the hour or scenery."""
    tracks = GD.load_tracks()
    base = bytearray(GD.grey(0, 21, 10, 0) + GD.grey(0, 0, 0, 0) + GD.rgb(4, 4, 7) + GD.grey(0, 16)
                     + GD.rgb(31, 31, 31) + GD.rgb(24, 26, 31) + GD.grey(0, 12, 31) + GD.grey(26, 16, 8, 0)
                     + bytes(24))
    base[16:40] = GD.sky_joined(base[16:40])
    n = lambda c: nes_colour(*[min(31, max(0, int(round(v)))) for v in c])
    out = bytearray()
    shades = GD.grey(31, 21, 10, 0)                       # shades 0..3 as a palette's four colours
    for t, track in enumerate(tracks):
        tint = GD.TINTS[track["skyline"]]
        ground = GD.ground_of(track)
        for mode in range(5):
            if mode == 0:
                look, sky = None, gb_colours(bytes(base[16:40]))
            else:
                hour, scheme = GD.TIMES[mode - 1], GD.SCHEMES[t][mode - 1]
                look = dict(scheme, light=GD.LIGHT[hour], sky=scheme.get("sky") or GD.SKIES[hour], hour=hour)
                sky = gb_colours(GD.scheme_sky(base, tint, look))
            for kind in GD.SCENERY_SETS[track["palette_set"]]:
                c = gb_colours(GD.scenery_colours(shades, kind, tint if mode else None, look, ground))
                if mode == 0:
                    street, road = 0x0F, 0x10
                    night = 0x2D                          # (the night sky a dark grey: black would hide the skyline)
                else:
                    street = n(GD.city_rgb(0, look, tint))
                    road, night = 0x10, n(sky[0])
                    if street == night:
                        street = 0x0F
                bg = [street, n(c[2]), road, n(c[0]),
                      street, night, n(sky[2]), n(sky[3]),
                      street, n(sky[4]), n(sky[6]), n(sky[7]),
                      street, n(sky[10]), n(sky[9]), n(sky[8])]
                if bg[1] == bg[3]:                        # (two shades must not fall on one colour)
                    bg[1] = {0x30: 0x10, 0x10: 0x00, 0x00: 0x2D, 0x3D: 0x00}.get(bg[3], bg[1])
                out += bytes(bg + sprite_palettes(mode != 0))
    return bytes(out)


# the road turning to ice and back, in steps (BLUE DEEP): with COLOUR OFF, and in colour
ICE_STEPS = bytes((0x10, 0x3D, 0x30, 0x30)) + bytes((0x10, 0x3D, 0x3C, 0x31))


def build(out):
    tracks = GD.load_tracks()
    mm = minimap(out)
    bar, ids, font0, letters = bar_page()
    pages, screens, mapx, mapy = [], [], [], []
    for t, track in enumerate(tracks):
        page, nt, xs, ys = track_screen(t, track, mm, ids)
        pages.append(page.data())
        screens.append(nt)
        mapx.append(xs)
        mapy.append(ys)
        print(f"gen_screen: track {t}: {len(page.tiles)} tiles for the map and the sky")
    pages.append(bar.data())
    consts = {f"HUDT_{name}": i for name, i in ids.items()}
    consts["FONT0"] = font0
    consts["HUD_AT"] = HUD_ROW * 32 + HUD_COL
    consts["MAP_X0"] = MAP_COL * 8
    consts["MAP_Y0"] = MAP_ROW * 8
    consts["GAP_ROW"] = GAP_ROW * 8
    return pages, screens, [x + y for x, y in zip(mapx, mapy)], consts, palette_sets() + ICE_STEPS


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "build"))
