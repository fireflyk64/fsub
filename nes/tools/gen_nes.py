#!/usr/bin/env python3
"""Everything the cartridge holds that is not code: build/data.prg (whole 8 KB banks),
build/chr.bin (4 KB pages), build/gen.inc (where each thing is), build/layout.json (the same
for the tools).

usage: gen_nes.py [OUTDIR]          (run gen_road.py for each track first)
"""
import json
import os
import sys

import numpy as np

import gen_grass
import gen_screen
import nesfin as F
import nesground as NG
import nesroad as R

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "build")
BANK = 8192
TRACKS = R.gb.load_tracks()

FWD_ROW = 5 * R.FWD_N               # a row: YL, YH, LINE, G, Q (min(y / 4, 255): the slide's)
FWD_PER_BANK = BANK // FWD_ROW
ROT_PER_BANK = 5                    # pairs of sub-steps a bank: two ROTD and a ROTC each; then ADJM
ADJM_AT = 0xC000 + ROT_PER_BANK * 768


class Rom:
    def __init__(self):
        self.banks = []
        self.inc = []
        self.layout = {}

    def add(self, name, data):
        """A run of whole banks; -> the first one's number."""
        assert len(data) % BANK == 0, (name, len(data))
        n = len(self.banks)
        for i in range(0, len(data), BANK):
            self.banks.append(bytes(data[i:i + BANK]))
        self.const(f"BANK_{name}", n)
        return n

    def const(self, name, value):
        self.inc.append(f"{name} = {value}")
        self.layout[name] = value


class Bank:
    """One bank being filled; things in it get an address from base."""

    def __init__(self, rom, base):
        self.rom, self.base, self.data = rom, base, bytearray()

    def put(self, name, data, align=1):
        while len(self.data) % align:
            self.data.append(0xFF)
        addr = self.base + len(self.data)
        if name:
            self.rom.const(name, f"${addr:04X}")
            self.rom.layout[name] = addr
        self.data += bytes(data)
        assert len(self.data) <= BANK, (name, len(self.data))
        return addr

    def done(self):
        return bytes(self.data).ljust(BANK, b"\xff")


def lo(v):
    return bytes(x & 255 for x in v)


def hi(v):
    return bytes((x >> 8) & 255 for x in v)


def roads(rom):
    first, dirs = [], []
    for t in range(len(TRACKS)):
        data = open(os.path.join(OUT, f"road{t}.bin"), "rb").read()
        first.append(rom.add(f"ROAD{t}", data))
        dirs.append(open(os.path.join(OUT, f"road{t}_dir.bin"), "rb").read())
    return first, dirs


def fwd_banks(rom):
    data = bytearray()
    for ti in range(R.FWD_LEVELS):
        if ti % FWD_PER_BANK == 0 and ti:
            data = bytearray(bytes(data).ljust(-(-len(data) // BANK) * BANK, b"\xff"))
        y, g = R.FWDY[ti], R.FWDG[ti]
        data += lo(y) + hi(y) + bytes(min(v >> 3, 127) for v in y) + bytes(g) + bytes(min(v >> 2, 255) for v in y)
    data = bytes(data).ljust(-(-len(data) // BANK) * BANK, b"\xff")
    rom.add("FWD", data)
    rom.const("FWD_N", R.FWD_N)
    rom.const("FWD_LEVELS", R.FWD_LEVELS)
    # by ti: the row's bank (from BANK_FWD) and address at $A000
    return (bytes(ti // FWD_PER_BANK for ti in range(R.FWD_LEVELS)),
            [0xA000 + (ti % FWD_PER_BANK) * FWD_ROW for ti in range(R.FWD_LEVELS)])


def rot_banks(rom):
    """The turn's tables (at $C000): 5 pairs of sub-steps a bank, and ADJM in every one."""
    adjm = b"".join(bytes(r) for r in R.ADJM)
    assert len(adjm) == 4096
    data = bytearray()
    for first in range(0, R.SUBS // 2, ROT_PER_BANK):
        bank = bytearray()
        for pi in range(first, min(first + ROT_PER_BANK, R.SUBS // 2)):
            bank += bytes(R.ROTD[2 * pi]) + bytes(R.ROTD[2 * pi + 1]) + bytes(R.ROTC[pi])
        data += bytes(bank).ljust(ROT_PER_BANK * 768, b"\xff") + adjm
        data = bytearray(bytes(data).ljust(-(-len(data) // BANK) * BANK, b"\xff"))
    rom.add("ROT", bytes(data))
    rom.const("SUBS", R.SUBS)
    rom.const("Adjm", f"${ADJM_AT:04X}")
    # by sub-step: its bank (from BANK_ROT), the high byte of its ROTD and of its ROTC
    pair = lambda j: (j >> 1) % ROT_PER_BANK
    return (bytes((j >> 1) // ROT_PER_BANK for j in range(R.SUBS)),
            bytes(0xC0 + 3 * pair(j) + (j & 1) for j in range(R.SUBS)),
            bytes(0xC0 + 3 * pair(j) + 2 for j in range(R.SUBS)))


def style_banks(rom):
    """For each style of ground: a bank of its far stripes and its Finalize tables (at $A000),
    two of its near stripes (at $8000: distances 0..127, 128..255; a row is 64 bytes)."""
    for si, style in enumerate(F.STYLES):
        g = F.ground(style)
        roww, xb, roww4, xb4, none = g.fin
        b = Bank(rom, 0xA000)

        def put(name, data, align=1):
            a = b.put(name if si == 0 else None, data, align)
            if si:
                assert a == rom.layout[name], name
            return a
        put("FarRows", b"".join(bytes(r).ljust(16, b"\0") for r in g.far), 256)
        put("RowW", bytes(roww), 256)
        put("RowXB", bytes(v & 255 for v in xb), 256)
        put("RowW4", bytes(roww4), 256)               # (the same for a line of four scanlines)
        put("RowXB4", bytes(v & 255 for v in xb4), 256)
        base = lambda m: g.page0 + len(g.pairs) * g.band_of[m // 8]
        put("RowBase", bytes(base(m) for m in range(240)), 256)
        put("RowLo", bytes((m & 0x38) << 2 for m in range(240)))
        for side in "lr":
            recs = [F.record(g, m, x, 0) for m, x in none[side]]
            for k, field in enumerate(("NT", "Row", "X", "Lo", "Base")):
                put(f"None{side.upper()}{field}", bytes(r[k] for r in recs))
        rows, base, half = g.gaps
        put("GapRowT", bytes(rows))
        put("GapLoT", bytes((r & 0x38) << 2 for r in rows))
        put("GapBaseT", bytes(base))
        put("GapHalfT", bytes(half))
        full = F.record(g, F.FULL_ROW, 0, 0)
        put("FullRec", bytes(full))
        rom.add(f"STYLE{si}", b.done())
        near = b"".join(bytes(r).ljust(64, b"\0") for r in g.near)
        rom.add(f"NEAR{si}", near)
    rom.const("FAR_N", F.FAR_N)
    rom.const("NEAR_N", F.NEAR_N)


def split_banks(rom):
    """For each style of ground, a split screen's tables (at $8000 while FinalizeSplit runs):
    the road's width -> its row and x for a line of three scanlines, the no-road records."""
    for si, style in enumerate(F.STYLES):
        g = F.ground(style)
        roww3, xb3, roww6, xb6, none = g.split
        b = Bank(rom, 0x8000)

        def put(name, data, align=1):
            a = b.put(name if si == 0 else None, data, align)
            if si:
                assert a == rom.layout[name], name
        put("RowW3", bytes(roww3), 256)
        put("RowXB3", bytes(v & 255 for v in xb3), 256)
        put("RowW6", bytes(roww6), 256)
        put("RowXB6", bytes(v & 255 for v in xb6), 256)
        for side in "lr":
            recs = [F.record(g, m, x, 0) for m, x in none[side]]
            for k, field in enumerate(("NT", "Row", "X", "Lo", "Base")):
                put(f"None{side.upper()}{field}3", bytes(r[k] for r in recs))
        rows, base, _half = g.gaps_split
        put("GapRowT3", bytes(rows))
        put("GapLoT3", bytes((r & 0x38) << 2 for r in rows))
        put("GapBaseT3", bytes(base))
        rom.add(f"SPLIT{si}", b.done())


def rtab_bank(rom, fwd_bank, fwd_addr, rot):
    b = Bank(rom, 0xC000)
    b.put("CosTab", bytes(R.COS), 256)
    b.put("SinATab", bytes(R.SINA), 256)
    b.put("RotBank", rot[0])
    b.put("RotDHi", rot[1])
    b.put("RotCHi", rot[2])
    b.put("RecipLoRom", lo(R.RECIP), 256)
    b.put("RecipHiRom", hi(R.RECIP), 256)
    n = R.CELLS * R.CELL_STEPS
    b.put("DivCell", bytes(i // R.CELL_STEPS for i in range(n)))
    b.put("ModCell", bytes(i % R.CELL_STEPS for i in range(n)))
    b.put("FwdBank", fwd_bank)
    b.put("FwdLo", lo(fwd_addr))
    b.put("FwdHi", hi(fwd_addr))
    rom.add("RTAB", b.done())
    rom.const("CELLS", R.CELLS)
    rom.const("CELL_STEPS", R.CELL_STEPS)
    rom.const("CELL_BIAS", R.CELL_BIAS)
    rom.const("T_MAX", R.T_MAX)
    rom.const("FWD_BIAS2", 2 * R.FWD_BIAS)
    rom.const("XH_START", R.XH_BASE + 1024 - 128)


def track_banks(rom, road_first, dirs):
    """A bank for each track (at $A000): where its road pictures are, its bends."""
    for t, track in enumerate(TRACKS):
        b = Bank(rom, 0xA000)
        name = lambda s: s if t == 0 else None
        b.put(name("TrkRoadBank"), bytes(road_first[t] + dirs[t][i] for i in range(0, 768, 3)), 256)
        b.put(name("TrkRoadLo"), dirs[t][1::3], 256)
        b.put(name("TrkRoadHi"), dirs[t][2::3], 256)
        levels = R.gb.chunk_levels(track)
        b.put(name("TrkCurve3"), bytes((3 * lv) & 255 for lv in levels), 256)
        # the tables the game keeps in RAM, by chunk: the field's pace, what lies on the road,
        # the crosswind, the scenery (bit 7: ice)
        b.put(name("TrkPace"), bytes(track["pace_per_chunk"]))
        b.put(name("TrkThings"), bytes(F.GD.thing_table(track)))
        b.put(name("TrkWind"), bytes(v & 255 for v in track["wind_per_chunk"]))
        b.put(name("TrkScenery"), bytes(v | (128 if i else 0) for v, i in
                                        zip(track["scenery_per_chunk"], track.get("ice_per_chunk") or [0] * 64)))
        b.put(name("TrkStyle"), bytes([F.STYLES.index(F.style_of(track))]))
        rom.add(f"TRK{t}", b.done())
    rom.const("TRACKS", len(TRACKS))


def chr_pages(rom):
    pages = []
    for style in F.STYLES:
        g = F.ground(style)
        assert g.page0 == len(pages)
        pages += g.pages()
    rom.const("CHR_GROUND_PAGES", len(pages))
    rom.const("CHR_BLANK", len(pages))
    pages.append(bytes(4096))
    # the sprites (tools/gen_sprites.py): a page for each car the player can have
    spr = open(os.path.join(OUT, "sprites.chr"), "rb").read()
    rom.const("CHR_SPRITES", len(pages))
    pages += [spr[i:i + 4096] for i in range(0, len(spr), 4096)]
    # the course map and the sky of each track, then the status bar's page (tools/gen_screen.py)
    top, screens, mapxy, consts, pals = gen_screen.build(OUT)
    rom.const("CHR_TOP0", len(pages))
    rom.const("CHR_BAR", len(pages) + len(top) - 1)
    pages += top
    for k, v in consts.items():
        rom.const(k, v)
    b = Bank(rom, 0x8000)
    b.put("ScreenImg", b"".join(screens))             # 1024 bytes a track: the third nametable
    b.put("MapXY", b"".join(mapxy), 256)              # 512 a track: the course map's x, y by step
    rom.add("SCREEN", b.done())
    b = Bank(rom, 0x8000)
    b.put("PalSets", pals[:-8])                       # 32 bytes for each track, COLOUR, scenery
    rom.add("PALS", b.done())
    return pages


def ground_maps(rom):
    """The ground's two nametables for each style, in banks at $8000 (2 KB a style)."""
    b = Bank(rom, 0x8000)
    for si, style in enumerate(F.STYLES):
        a, c = F.ground(style).nametables()
        b.put(f"GroundMap{si}", a + c)
    rom.add("MAPS", b.done())


def grass_banks(rom):
    """GOLD WIND's wind in the grass (tools/gen_grass.py): its two scripts, the wind to the
    right and to the left, a bank each (at $8000: src/grass.s)."""
    (pos, neg), st = gen_grass.scripts()
    data = b""
    for s in (pos, neg):
        assert len(s) <= BANK, len(s)
        data += s.ljust(BANK, b"\xff")
    rom.add("GRASS", data)
    rom.const("GRASS_TRACK", gen_grass.grass_track())
    rom.const("GRASS_STEPS", gen_grass.STEPS)
    rom.const("GRASS_MOST", gen_grass.GRASS_MOST)
    rom.const("GRASS_NMI", gen_grass.GRASS_NMI)
    print(f"gen_nes: grass: {st['cells']} cells, scripts {st['sizes'][0]} + {st['sizes'][1]} bytes, "
          f"at most {st['most']} cells a step, {st['dropped']} heads left out (outer columns)")


def main():
    os.makedirs(OUT, exist_ok=True)
    rom = Rom()
    road_first, dirs = roads(rom)
    fwd_bank, fwd_addr = fwd_banks(rom)
    rot = rot_banks(rom)
    style_banks(rom)
    split_banks(rom)
    rtab_bank(rom, fwd_bank, fwd_addr, rot)
    track_banks(rom, road_first, dirs)
    ground_maps(rom)
    grass_banks(rom)
    pages = chr_pages(rom)
    rom.const("DATA_BANKS", len(rom.banks))
    for k, v in (("D_TOP", R.D_TOP), ("D_END", R.D_END), ("D_STORE", R.D_STORE), ("S_STEP", R.S_STEP),
                 ("LINES", F.LINES), ("FULL_ROW", F.FULL_ROW), ("QUAD_FROM", F.QUAD_FROM), ("SPLIT_SIX", F.SPLIT_SIX)):
        rom.const(k, v)
    with open(os.path.join(OUT, "data.prg"), "wb") as f:
        f.write(b"".join(rom.banks))
    with open(os.path.join(OUT, "chr.bin"), "wb") as f:
        f.write(b"".join(pages))
    with open(os.path.join(OUT, "gen.inc"), "w") as f:
        f.write("; generated by tools/gen_nes.py\n" + "\n".join(rom.inc) + "\n")
    with open(os.path.join(OUT, "layout.json"), "w") as f:
        json.dump(rom.layout, f, indent=1)
    print(f"gen_nes: {len(rom.banks)} data banks ({len(rom.banks) * 8} KB), {len(pages)} CHR pages ({len(pages) * 4} KB)")


if __name__ == "__main__":
    main()
