#!/usr/bin/env python3
"""Put the cartridge together: iNES header (mapper 5, MMC5), the demo's banks, the program's
8 KB (last, where the MMC5 starts), the tiles.   usage: pack.py OUT.nes CODE.bin DEMO.bin CHR"""
import sys

out, code, demo, chr_ = sys.argv[1:5]
code, demo, chr_ = (open(p, "rb").read() for p in (code, demo, chr_))
assert len(code) == 8192 and len(demo) % 8192 == 0 and len(chr_) % 8192 == 0
banks = 1
while banks * 16384 < len(demo) + len(code):
    banks *= 2
prg = demo + bytes(banks * 16384 - len(demo) - len(code)) + code
head = b"NES\x1a" + bytes((banks, len(chr_) // 8192, 0x50, 0x00)) + bytes(8)
open(out, "wb").write(head + prg + chr_)
print(f"{out}: {len(prg) // 1024} KB program, {len(chr_) // 1024} KB tiles")
