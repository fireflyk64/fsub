#!/usr/bin/env python3
"""The road pictures of one track for the NES (after fsub2/tools/gen_road.py).

usage: gen_road.py TRACK [OUTDIR]   -> OUTDIR/road{T}.bin (whole 8 KB banks), road{T}_dir.bin
                                       (for each position: bank, address low, high), road{T}.pkl
A position's block is CELLS pointers, then its pictures; a block never straddles a bank, a
picture in a bank is stored once, and a block the same as an earlier one is that block.
"""
import hashlib
import os
import pickle
import sys
import warnings
from multiprocessing import Pool

import nesroad as R
import nesroadgen as G

warnings.filterwarnings("ignore")
BANK = 8192
BASE = 0x8000
_course = None


def _init(t):
    global _course
    _course = R.gb.Course(R.gb.load_tracks()[t])


def cell_angle(c):
    return (c * R.CELL_STEPS + R.CELL_STEPS / 2 - R.CELL_BIAS) * R.STEP_RAD


def _one(si):
    out = []
    for c in range(R.CELLS):
        l, r = G.picture_spans(_course, si * R.S_STEP, cell_angle(c))
        out.append(G.encode_picture(l, r))
    return out


def pictures(t, out):
    cache = os.path.join(out, f"road{t}.pkl")
    here = os.path.dirname(os.path.abspath(__file__))
    stamp = hashlib.sha1(b"".join(open(os.path.join(here, n), "rb").read()
                                  for n in ("nesroad.py", "nesroadgen.py"))).hexdigest()
    stamp += f"/{G.PIC_MAX}/{G.TOL}/" + repr(R.gb.load_tracks()[t]["bend_per_chunk"])
    if os.path.exists(cache):
        with open(cache, "rb") as f:
            old, pics = pickle.load(f)
        if old == stamp:
            return pics
    with Pool(initializer=_init, initargs=(t,)) as pool:
        pics = pool.map(_one, range(R.N_S), chunksize=8)
    with open(cache, "wb") as f:
        pickle.dump((stamp, pics), f)
    return pics


def pack(pics):
    banks, cur, seen, directory, placed = [], bytearray(), {}, [], {}
    for block in pics:
        key = tuple(block)
        if key in placed:
            directory.append(placed[key])
            continue
        while True:
            base = len(cur)
            ptrs, extra, local = [], bytearray(), {}
            for p in block:
                if p in seen:
                    ptrs.append(seen[p])
                elif p in local:
                    ptrs.append(local[p])
                else:
                    local[p] = BASE + base + 2 * R.CELLS + len(extra)
                    ptrs.append(local[p])
                    extra += p
            if base + 2 * R.CELLS + len(extra) <= BANK:
                break
            banks.append(bytes(cur).ljust(BANK, b"\xff"))
            cur, seen = bytearray(), {}
        for a in ptrs:
            cur += bytes((a & 255, a >> 8))
        cur += extra
        seen.update(local)
        entry = (len(banks), BASE + base)
        directory.append(entry)
        placed[key] = entry
    banks.append(bytes(cur).ljust(BANK, b"\xff"))
    return banks, directory


def main():
    t = int(sys.argv[1])
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build")
    os.makedirs(out, exist_ok=True)
    pics = pictures(t, out)
    banks, directory = pack(pics)
    with open(os.path.join(out, f"road{t}.bin"), "wb") as f:
        f.write(b"".join(banks))
    with open(os.path.join(out, f"road{t}_dir.bin"), "wb") as f:
        for bank, addr in directory:
            f.write(bytes((bank, addr & 255, addr >> 8)))
    n = R.N_S * R.CELLS
    raw = sum(len(p) for b in pics for p in b)
    longest = max(len(p) for b in pics for p in b)
    print(f"gen_road: track {t}: {n} pictures, {raw / n:.1f} bytes each, longest {longest}, "
          f"{len(banks)} banks ({len(banks) * BANK // 1024} KB)")


if __name__ == "__main__":
    main()
