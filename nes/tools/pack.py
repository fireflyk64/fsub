#!/usr/bin/env python3
"""Put the cartridge together: iNES header (mapper 5, MMC5, 8 KB of battery RAM so that the
tools can read it), the data's banks, the code's, the fixed bank last (where the MMC5
starts), the tiles.   usage: pack.py OUT.nes DATA.prg CHR.bin FIXED.bin [CODE.bin ...]"""
import sys

out, data, chr_, fixed = sys.argv[1:5]
data, chr_, fixed = (open(p, "rb").read() for p in (data, chr_, fixed))
code = b"".join(open(p, "rb").read() for p in sys.argv[5:])
assert len(fixed) == 8192 and len(data) % 8192 == 0 and len(code) % 8192 == 0
banks = 1
while banks * 16384 < len(data) + len(code) + len(fixed):
    banks *= 2
free = banks * 16384 - len(data) - len(code) - len(fixed)
prg = data + code + bytes([0xFF]) * free + fixed
chr_ = chr_.ljust(-(-len(chr_) // 8192) * 8192, b"\0")
pages = 1
while pages * 8192 < len(chr_):
    pages *= 2
chr_ = chr_.ljust(pages * 8192, b"\0")
head = b"NES\x1a" + bytes((banks, len(chr_) // 8192, 0x52, 0x00)) + bytes(8)
open(out, "wb").write(head + prg + chr_)
print(f"{out}: {len(prg) // 1024} KB program ({free // 1024} KB free), {len(chr_) // 1024} KB tiles")
