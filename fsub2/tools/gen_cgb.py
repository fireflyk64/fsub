#!/usr/bin/env python3
"""What fsub2 needs to run as a Game Boy Color game (CGB mode, double speed).

On a Game Boy Color in its own mode there is no BGP, OBP0 or OBP1: colours come from palette
RAM.  fsub's picture is built on BGP being rewritten every line, so:

  palpages.bin  8 pages of 256: for each BGP value v, the 4 colours it stands for, as the 8
                bytes palette RAM wants, in the order the line interrupt writes them: colours
                2 and 3 first (the ones that change from line to line), then 0 and 1.  Page k
                holds byte k for every v, so the interrupt steps from one to the next with
                `inc h`.
  objvar.bin    the road objects recoloured.  Dirt, pads, recharge strips and ramps were one
                set of tiles painted by the OBP1 value on their lines; here each paint is its
                own copy of the tiles, in VRAM bank 1, drawn with the player's palette
                (OBJ palette 0: 1 white, 2 dark grey, 3 black).  Light grey becomes clear: the
                road under it is light grey.

usage: gen_cgb.py BUILDDIR   (after gen_gfx.py: it reads BUILDDIR/car.bin and consts.inc)
"""
import os
import re
import sys

# The four shades as RGB555, white to black.
GREYS = [(31, 31, 31), (21, 21, 21), (10, 10, 10), (0, 0, 0)]
WRITE_ORDER = (2, 3, 0, 1)

# (fzero.asm's OBP1 values for each paint)
DIRT_OBP = 0b11101000
PAD_OBP_A = 0b01010000
PAD_OBP_B = 0b01011100
HEAL_OBP_A = 0b10100000
HEAL_OBP_B = 0b00001000
RAMP_OBP = 0b01101100
DIRT_PAINTS = [DIRT_OBP, PAD_OBP_A, PAD_OBP_B, HEAL_OBP_A, HEAL_OBP_B]   # variants 0..4
RAMP_VAR = 40                   # the ramp's copy of the tunnel mouth's 12 tiles starts here
SHADE_TO_OBJ0 = {0: 1, 1: 0, 2: 2, 3: 3}   # shade -> colour number in OBJ palette 0


def rgb555(c):
    r, g, b = c
    return r | g << 5 | b << 10


def palpages():
    pages = bytearray(8 * 256)
    for v in range(256):
        out = []
        for c in WRITE_ORDER:
            w = rgb555(GREYS[(v >> (2 * c)) & 3])
            out += [w & 255, w >> 8]
        for k, b in enumerate(out):
            pages[k * 256 + v] = b
    return pages


def recolour(tile, obp):
    """A 16-byte tile with colour n drawn as OBJ palette 0's colour for shade (obp >> 2n) & 3."""
    remap = [0] + [SHADE_TO_OBJ0[(obp >> (2 * n)) & 3] for n in (1, 2, 3)]
    out = bytearray(16)
    for row in range(8):
        lo, hi = tile[row * 2], tile[row * 2 + 1]
        nlo = nhi = 0
        for bit in range(8):
            n = (lo >> bit) & 1 | ((hi >> bit) & 1) << 1
            m = remap[n]
            nlo |= (m & 1) << bit
            nhi |= (m >> 1) << bit
        out[row * 2], out[row * 2 + 1] = nlo, nhi
    return bytes(out)


def main():
    out = sys.argv[1]
    consts = open(os.path.join(out, "consts.inc")).read()
    car_tile = int(re.search(r"DEF CAR_TILE EQU (\d+)", consts).group(1))
    car = open(os.path.join(out, "car.bin"), "rb").read()
    tile = lambda n: car[(n - car_tile) * 16:(n - car_tile) * 16 + 16]
    dirt_tile, mouth_tile = car_tile + 24, car_tile + 6     # (fzero.asm DIRT_TILE, MOUTH_TILE)
    var = bytearray(16 * (RAMP_VAR + 12))
    for v, obp in enumerate(DIRT_PAINTS):
        for k in range(6):
            var[(8 * v + k) * 16:(8 * v + k) * 16 + 16] = recolour(tile(dirt_tile + k), obp)
    for k in range(12):
        var[(RAMP_VAR + k) * 16:(RAMP_VAR + k) * 16 + 16] = recolour(tile(mouth_tile + k), RAMP_OBP)
    with open(os.path.join(out, "objvar.bin"), "wb") as f:
        f.write(var)
    with open(os.path.join(out, "palpages.bin"), "wb") as f:
        f.write(palpages())
    with open(os.path.join(out, "cgb.inc"), "w") as f:
        for n, g in enumerate(GREYS):
            f.write(f"DEF GREY{n} EQU ${rgb555(g):04X}\n")
        f.write(f"DEF OBJ_VAR_RAMP EQU {RAMP_VAR}\n")


if __name__ == "__main__":
    main()
