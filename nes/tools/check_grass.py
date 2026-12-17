#!/usr/bin/env python3
"""The wind in GOLD WIND's grass, checked in a race (src/grass.s, tools/gen_grass.py).

Every frame of a race on GOLD WIND (COLOUR OFF; the gas held, a simple pilot steering):
  * the two nametables, read back from the console (Mesen's save state holds its nametable
    RAM), against the script's model after the steps GrassStep has made (wGrassAt, the bank
    it picked), whenever the queue is empty; and that the steps come one at a time, in order;
  * the ground's scanlines (88..215) against a picture made from those nametables as the
    line interrupt's records say (the records of the buffer on the screen), pixel for pixel,
    with the sprites kept off the screen: the line interrupt's picture is as it was while
    the wind runs (the vertical blank's longer work does not move it).

usage: check_grass.py [ROM] [FRAMES]          (a lap is about 3,000 frames)
"""
import ctypes as C
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_grass as G  # noqa: E402
import gen_screen as S  # noqa: E402
import nesfin as F  # noqa: E402
from nesrun import Nes  # noqa: E402

GROUND_Y = 88
PAD_GAS, PAD_LEFT, PAD_RIGHT = 1 << 0, 1 << 6, 1 << 7     # (libretro's B: the console's B, the gas)


def signed(b):
    v = int.from_bytes(b, "little")
    return v - (1 << 8 * len(b)) if v >> (8 * len(b) - 1) else v


def pilot(nes):
    """The gas, and a steer back towards the road's middle and along it (wA, wTheta)."""
    e = signed(nes.peek("wA", 2)) / 256 + signed(nes.peek("wTheta", 3)) / 256 / 64
    return PAD_GAS | (PAD_LEFT if e > 2 else PAD_RIGHT if e < -2 else 0)


class Vram:
    """The console's 2 KB of nametable RAM, out of Mesen's save state."""

    def __init__(self, nes):
        self.nes = nes
        lib = nes.lib
        lib.retro_serialize_size.restype = C.c_size_t
        lib.retro_serialize.argtypes = [C.c_void_p, C.c_size_t]
        self.n = lib.retro_serialize_size()
        self.buf = (C.c_uint8 * self.n)()
        self.at = None

    def state(self):
        self.nes.lib.retro_serialize(self.buf, self.n)
        return bytes(self.buf)

    def find(self, nt):
        """The offset of the nametables (as they are now, given): None if not there."""
        st = self.state()
        a = st.find(nt[:960])
        if a >= 0 and st[a + 1024:a + 1024 + 960] == nt[1024:1024 + 960]:
            self.at = a
            self.row0, self.row1 = nt[:32], nt[1024:1056]
        return self.at

    def read(self):
        """(the state's parts before it are not always as long: the place moves a little; the
        first row of tiles, which the wind never writes, says where it is)"""
        st = self.state()
        lo = max(0, self.at - 256)
        a = st.find(self.row0, lo, self.at + 256 + 32)
        assert a >= 0 and st[a + 1024:a + 1024 + 32] == self.row1, "nametables lost"
        self.at = a
        return st[a:a + 2048]


def main():
    rom = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "build", "fsub.nes")
    frames = int(sys.argv[2]) if len(sys.argv) > 2 else 3000
    g = F.ground("grass")
    scripts, _st = G.scripts(g)
    offsets = [G.step_offsets(s) for s in scripts]
    calm = b"".join(g.nametables())
    layout = __import__("json").load(open(os.path.join(HERE, "..", "build", "layout.json")))
    bank_grass = layout["BANK_GRASS"]

    nes = Nes(rom)
    sym = nes.labels(os.path.join(os.path.dirname(os.path.abspath(rom)), "fsub.lbl"))
    vram = Vram(nes)
    # through the menu, then frame by frame until the race's ground is up
    nes.run(20)
    nes.poke("wTrack", G.grass_track())
    nes.poke("wColour", 0)
    nes.pad = 1 << 3
    nes.run(3)
    nes.pad = 0
    for _ in range(60):
        nes.run()
        if vram.find(calm) is not None:
            break
    else:
        print("check_grass: the calm nametables never came up")
        return 1

    model = bytearray(calm)
    at = nes.peek("wGrassAt")
    assert at == 0, at
    script = None
    compared = bad = badpic = pics = 0
    winds, most_queued, steps_seen = [], 0, 0
    lut8 = {}
    for p in g.pairs:
        sa, sb = p
        lut8[p] = np.array([3 - g.c0, 2, 3 - sa, 3 - sb, 0, 1, 2, 3])
    rgb = np.array([[(c >> 16) & 255, (c >> 8) & 255, c & 255] for c in S.NES_RGB])
    tiles = [np.array(t) for t in g.tiles]
    for f in range(frames):
        nes.pad = pilot(nes)
        # (the sprites off the screen: both copies of their memory, before the blank copies one)
        for name in ("oamA", "oamB"):
            a = sym[name]
            for i in range(0, 256, 4):
                nes.ram[a + i] = 0xF0
        nes.run()
        most_queued = max(most_queued, nes.peek("gqN"))
        now = nes.peek("wGrassAt")
        while at != now:                            # the steps made since: one at a time
            if at == 0:
                bank = nes.peek("wGrassBank") & 0x7F
                script = bank - bank_grass
                assert script in (0, 1), bank
                winds.append("right" if script == 0 else "left")
            s = scripts[script]
            p = offsets[script][at]
            for i in range(s[p]):
                hi, lo, v = s[p + 1 + 3 * i:p + 4 + 3 * i]
                model[(hi << 8 | lo) - 0x2000] = v
            at = (at + 1) % G.STEPS
            steps_seen += 1
            if at != now:
                print(f"frame {f}: two steps in a picture ({at - 1} and {at})")
                bad += 1
        nt = vram.read()
        if nes.peek("gqN") == 0:
            compared += 1
            if nt != bytes(model):
                diff = [i for i in range(2048) if nt[i] != model[i]]
                bad += 1
                if bad <= 5:
                    print(f"frame {f}: step {at}: {len(diff)} cells differ from the model, first at "
                          f"${0x2000 + diff[0]:04X}: {nt[diff[0]]} for {model[diff[0]]}")
        # the line interrupt's picture, from the nametables as they are
        if nes.peek("palDirty"):
            continue
        pal = [nes.peek("palBG", off=i) for i in range(4)]
        buf = "bufA" if nes.peek("back") else "bufB"
        recs_n, rec0 = F.LINES + 5, 3               # (src/defs.inc RECS, REC0)
        records = F.read_records(nes, buf, range(recs_n))
        lines = [i for i in range(64) if F.has_record(i)]
        frame = nes.frame.astype(int)
        wrong = 0
        for i in lines:
            ntsel, m, x8, _lo, bank = records[rec0 + i]
            if ntsel & 8:                               # (a gap's line: the third nametable)
                continue
            x = x8 | (256 if ntsel & 4 else 0)
            band = g.band_of[m // 8]
            combo = bank - g.page0 - len(g.pairs) * band
            if not 0 <= combo < len(g.pairs):
                wrong += 1
                if os.environ.get("DEBUG"): print("combo", k, i, m, bank, band, combo)
                continue
            lut = lut8[g.pairs[combo]]
            for k2 in range(4 if i >= F.QUAD_FROM else 2):
                if k2 and "Timed" in nes.sym and 40 <= i < 49 and (i - 40) % 3 < 2:
                    delta = (records[rec0 + i + 1][2] - x8 + 128) % 256 - 128
                    if abs(delta) < 16:
                        x += (delta + 1) // 2
                r = m + k2
                cols = (np.arange(256) + x) % 512
                half = cols // 256
                tno = np.array([nt[h * 1024 + (r // 8) * 32 + (c % 256) // 8] for h, c in zip(half, cols)])
                vals = tiles[band][tno, r % 8, cols % 8]
                want = rgb[np.array(pal)[lut[vals]]]
                got = frame[GROUND_Y + 2 * i + k2]
                if (np.abs(got - want).sum(axis=1) > 12).any():
                    wrong += 1
                    if os.environ.get("DEBUG") and wrong == 1:
                        bad_x = np.nonzero(np.abs(got - want).sum(axis=1) > 12)[0]
                        print("line", i, "scanline", k2, "row", r, "x", x, "cols", len(bad_x), bad_x[:8],
                              got[bad_x[0]], want[bad_x[0]], pal)
        pics += 1
        if wrong:
            badpic += 1
            if badpic <= 5:
                print(f"frame {f}: {wrong} ground scanlines differ from the nametables' picture")
    print(f"check_grass: {frames} frames, {steps_seen} steps of the wind ({' '.join(winds)}); "
          f"nametables against the model {compared} times, {bad} wrong; the ground's picture "
          f"{pics} times, {badpic} wrong; at most {most_queued} cells left in the queue after a frame")
    return 1 if bad or badpic else 0


if __name__ == "__main__":
    sys.exit(main())
