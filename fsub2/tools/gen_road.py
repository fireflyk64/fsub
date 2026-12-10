#!/usr/bin/env python3
"""Build the road-picture ROM data for one track.

usage: gen_road.py TRACK_INDEX        -> build/road{T}.bin (whole 16 KB banks), build/road{T}_dir.bin,
                                         build/road{T}.inc, build/road{T}.pkl (the raw pictures, cached)
"""
import os
import pickle
import sys
import warnings
from multiprocessing import Pool

from common import BUILD, CELLS, CELL_STEPS, N_S, S_STEP, STEP_RAD, Course, load_tracks
import hashlib
import roadgen

warnings.filterwarnings("ignore")
BANK = 16384
_course = None


def _init(t):
    global _course
    _course = Course(load_tracks()[t])


def _one(si):
    out = []
    for c in range(CELLS):
        th = (c - CELLS // 2) * CELL_STEPS * STEP_RAD
        l, r = roadgen.exact_spans(_course, si * S_STEP, th)
        out.append(roadgen.encode_picture(l, r))
    return out


def pictures(t):
    cache = os.path.join(BUILD, f"road{t}_{roadgen.PIC_MAX}.pkl")
    here = os.path.dirname(os.path.abspath(__file__))
    stamp = hashlib.sha1(b"".join(open(os.path.join(here, n), "rb").read()
                                  for n in ("roadgen.py", "common.py"))).hexdigest() + f"/{roadgen.PIC_MAX}"
    # (the course the cache was made for, beside it: a track laid out again is drawn again)
    course_file = os.path.join(BUILD, f"road{t}.course")
    course = repr(load_tracks()[t]["bend_per_chunk"])
    if os.path.exists(cache) and (not os.path.exists(course_file) or open(course_file).read() == course):
        with open(cache, "rb") as f:
            old_stamp, pics = pickle.load(f)
        if old_stamp == stamp:
            with open(course_file, "w") as f:
                f.write(course)
            return pics
    with Pool(initializer=_init, initargs=(t,)) as pool:
        pics = pool.map(_one, range(N_S), chunksize=16)
    with open(cache, "wb") as f:
        pickle.dump((stamp, pics), f)
    with open(course_file, "w") as f:
        f.write(course)
    return pics


def pack(pics):
    """Blocks of 29 pointers + pictures, never straddling a bank; identical pictures in a
    bank are stored once, and a block the same as one anywhere before it on the lap (a
    straight, or a run of bends that comes round again: RING ROAD's Serpent) is that block.
    Directory: per s, bank index (0..) and address ($4000..)."""
    banks = []
    cur = bytearray()
    seen = {}
    directory = []
    placed = {}
    for si, block in enumerate(pics):
        key = tuple(block)
        if key in placed:
            directory.append(placed[key])
            continue
        while True:
            base = len(cur)
            ptrs = []
            extra = bytearray()
            local = {}
            for p in block:
                rec = bytes([len(p)]) + p
                if rec in seen:
                    ptrs.append(seen[rec])
                elif rec in local:
                    ptrs.append(local[rec])
                else:
                    local[rec] = 0x4000 + base + 2 * CELLS + len(extra)
                    ptrs.append(local[rec])
                    extra += rec
            if base + 2 * CELLS + len(extra) <= BANK:
                break
            banks.append(bytes(cur).ljust(BANK, b"\xff"))
            cur = bytearray()
            seen = {}
        for a in ptrs:
            cur += bytes((a & 255, a >> 8))
        cur += extra
        seen.update(local)
        entry = (len(banks), 0x4000 + base)
        directory.append(entry)
        placed[key] = entry
    banks.append(bytes(cur).ljust(BANK, b"\xff"))
    return banks, directory


def main():
    t = int(sys.argv[1])
    os.makedirs(BUILD, exist_ok=True)
    pics = pictures(t)
    banks, directory = pack(pics)
    with open(os.path.join(BUILD, f"road{t}.bin"), "wb") as f:
        f.write(b"".join(banks))
    with open(os.path.join(BUILD, f"road{t}_dir.bin"), "wb") as f:
        for bank, addr in directory:
            f.write(bytes((bank & 255, bank >> 8, addr & 255, addr >> 8)))
    with open(os.path.join(BUILD, f"road{t}.inc"), "w") as f:
        f.write(f"DEF ROAD{t}_BANKS EQU {len(banks)}\n")
    n = sum(len(b) for b in pics)
    raw = sum(len(p) + 1 for b in pics for p in b)
    longest = max(len(p) for b in pics for p in b)
    print(f"gen_road: track {t}: {N_S * CELLS} pictures, {raw / (N_S * CELLS):.1f} bytes each, "
          f"longest {longest}, {len(banks)} banks ({len(banks) * BANK / 1048576:.2f} MB)")


if __name__ == "__main__":
    main()
