#!/usr/bin/env python3
"""NES data from the Game Boy game's own (fsub2/tools): the ground's tiles, recoloured once
for each pair of stripe shades, its nametable, and a recorded drive as per-line records.

usage: gen_nes.py [RUN_DIR [FIRST [COUNT [STEP]]]]
  RUN_DIR  a run of the Game Boy Color ROM (fsub2: node tools/run.cjs 2400 "wall:0-2400" DIR):
           its states.json holds every frame's line buffer.  COUNT pictures from frame FIRST,
           every STEP frames (2: 30 a second), become the demo the ROM plays, and are kept in
           demo/drive.bin (241 bytes a picture), which is what is read when no RUN_DIR is given.
writes build/ground.chr, build/ground.nam, build/demo.bin, build/gen.inc, build/expect.json
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "..", "fsub2", "tools"))
os.environ.pop("DMG", None)
import gen_data                                     # noqa: E402
from common import D_TOP, D_END, HORIZON_Y          # noqa: E402

BUILD = os.path.join(ROOT, "build")
BANDS = 2                   # the picture's 14 tile rows in bands of 7: a band's tiles fit a table
BAND_ROWS = 7
COMBOS = 16                 # shade of buildings A (0..3) * 4 + shade of buildings B
VIEW_X = 48                 # screen x of the Game Boy's column 0 (its 160 columns centred)
PIC_BYTES = 4 * (D_END - D_TOP)
BUF = 1 + 3 * (D_END - D_TOP)        # a Color line buffer: its start byte and 80 records


def tile_planes(px8):
    """8x8 colour numbers -> the NES's 16 bytes (plane 0 rows, plane 1 rows)."""
    p0 = bytes(sum(((px8[y][x] & 1) << (7 - x)) for x in range(8)) for y in range(8))
    p1 = bytes(sum(((px8[y][x] >> 1) << (7 - x)) for x in range(8)) for y in range(8))
    return p0 + p1


def recolour(a, b):
    """Picture colour number -> shade, for a line whose buildings are shades a and b.  The
    NES palette's entry n is shade 3 - n (entry 0, the backdrop, black), so the pixel is 3 - shade."""
    return (0, 2, 3 - a, 3 - b)


def ground(style="city"):
    px = gen_data.ground_pixels(style)              # 112 x 256 colour numbers
    nam = bytearray(960 + 64)                       # tile numbers; attributes all palette 0
    bands = []
    for band in range(BANDS):
        tiles, index = [], {}
        for ty in range(band * BAND_ROWS, (band + 1) * BAND_ROWS):
            for tx in range(32):
                t = tuple(tuple(int(v) for v in px[ty * 8 + y][tx * 8:tx * 8 + 8]) for y in range(8))
                if t not in index:
                    index[t] = len(tiles)
                    tiles.append(t)
                nam[ty * 32 + tx] = index[t]
        assert len(tiles) <= 256, (band, len(tiles))
        bands.append(tiles)
    chr_ = bytearray()
    for band in range(BANDS):
        for combo in range(COMBOS):
            m = recolour(combo >> 2, combo & 3)
            bank = bytearray()
            for t in bands[band]:
                bank += tile_planes([[m[v] for v in row] for row in t])
            chr_ += bank.ljust(4096, b"\0")
    return px, bytes(nam), bytes(chr_), [len(b) for b in bands]


def records(buf, pals):
    """A Color line buffer (flag, SCY, SCX a line) -> the NES's records and what each line shows.
    A record: the row for $2005, the x for $2005, the low byte for $2006, the 4 KB tile bank."""
    out, lines = bytearray(), []
    pal = pals[0]
    for i in range(D_END - D_TOP):
        flag, scy, scx = buf[1 + 3 * i:4 + 3 * i]
        if flag:
            pal = pals[(flag & 0xF8) // 8 - 1]
        m = (scy + HORIZON_Y + D_TOP + i) & 255     # the picture's row: SCY is relative to LY
        assert m < 112, m
        x = (scx - VIEW_X) & 255
        combo = pal[2] * 4 + pal[3]
        assert pal[0] == 3 and pal[1] == 1, pal
        out += bytes((m, x, ((m & 0x38) << 2) | (x >> 3), (m >> 3) // BAND_ROWS * COMBOS + combo))
        lines.append((m, scx, combo))
    # (stored a plane at a time: every line's row, then every x, low byte, bank)
    return b"".join(bytes(out[k::4]) for k in range(4)), lines


def main():
    run = sys.argv[1] if len(sys.argv) > 1 else None
    first = int(sys.argv[2]) if len(sys.argv) > 2 else 240
    count = int(sys.argv[3]) if len(sys.argv) > 3 else 400
    step = int(sys.argv[4]) if len(sys.argv) > 4 else 2
    os.makedirs(BUILD, exist_ok=True)
    px, nam, chr_, counts = ground()
    with open(os.path.join(BUILD, "ground.chr"), "wb") as f:
        f.write(chr_)
    with open(os.path.join(BUILD, "ground.nam"), "wb") as f:
        f.write(nam)
    tables, paldata = gen_data.palette_tables()
    shade_of = {v: i for i, v in enumerate(gen_data.SHADE)}
    pals = [tuple(shade_of[paldata[8 + 8 * n + 2 * c] & 31] for c in range(4)) for n in range((len(paldata.rstrip(b"\0")) + 7) // 8 - 1)]
    keep = os.path.join(ROOT, "demo", "drive.bin")
    if run:
        with open(os.path.join(run, "states.json")) as f:
            states = json.load(f)
        bufs = [bytes(st["buf"][:BUF]) for st in states[first:first + count * step:step]]
        with open(keep, "wb") as f:
            f.write(b"".join(bufs))
    else:
        data = open(keep, "rb").read()
        bufs = [data[i:i + BUF] for i in range(0, len(data), BUF)]
    demo, expect = bytearray(), []
    for buf in bufs:
        rec, lines = records(buf, pals)
        demo += rec
        if len(demo) % 8192 + PIC_BYTES > 8192:     # (a picture never straddles two 8 KB banks)
            demo += bytes(8192 - len(demo) % 8192)
        expect.append(lines)
    with open(os.path.join(BUILD, "expect.json"), "w") as f:
        json.dump({"px": [[int(v) for v in row] for row in px], "pictures": expect, "view_x": VIEW_X}, f)
    per_bank = 8192 // PIC_BYTES
    demo += bytes(-len(demo) % 8192)
    with open(os.path.join(BUILD, "demo.bin"), "wb") as f:
        f.write(demo)
    with open(os.path.join(BUILD, "gen.inc"), "w") as f:
        f.write(f"; made by tools/gen_nes.py\nGROUND_LINES = {D_END - D_TOP}\nPIC_BYTES = {PIC_BYTES}\n"
                f"DEMO_PICS = {len(expect)}\nPICS_PER_BANK = {per_bank}\nDEMO_BANKS = {len(demo) // 8192}\nCHR_BANKS_4K = {len(chr_) // 4096}\n")
    print(f"ground: {counts} tiles a band, {len(chr_) // 1024} KB of tiles; demo: {len(expect)} pictures, {len(demo)} bytes")


if __name__ == "__main__":
    main()
