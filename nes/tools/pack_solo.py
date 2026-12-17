"""Pack 32 8 KiB PRG banks for a battery-free MMC3 cartridge."""
from pathlib import Path
import sys

out = Path(sys.argv[1])
base = out.parent
parts = []
for name, banks in [('data.prg', 24), ('music.bin', 2), ('fixed.bin', 4), ('chr.bin', 8)]:
    data = (base / name).read_bytes()
    assert len(data) == banks * 8192, name
    parts.append(data)
# PRG 0..23 plus two unused banks, music 26..27, game 28..31.
# NES 2.0, mapper 4, vertical mirroring, byte 10 = 8 KiB volatile RAM.
header = b'NES\x1a' + bytes((16, 8, 0x41, 8, 0, 0, 7)) + bytes(5)
prg = parts[0] + b'\xff' * 16384 + parts[1] + parts[2]
(base / 'prg.bin').write_bytes(prg)
out.write_bytes(header + prg + parts[3])
print(f"{out}: MMC3, 256 KiB PRG, 64 KiB CHR, 8 KiB RAM, no battery")
