#!/usr/bin/env python3
"""Check a run (tools/run.cjs) against the reference renderer, bit for bit.

usage: ref.py OUTDIR [TRACK]        (DMG=1 for a run of the original Game Boy's ROM)
For every frame whose line buffer was finished, recompute from the car's state alone:
heading cell and sub-rotation, the slide K, both span arrays, and SCY/SCX of all 80 lines.
"""
import json
import os
import pickle
import sys

from common import BUILD, D_END, D_TOP, chunk_levels, load_tracks
import road
import roadgen
import gen_data


def s16(v):
    return v - 65536 if v & 0x8000 else v


def expect(st, pics):
    p = road.frame_params(st["s"], s16(st["a"]), s16(st["theta"] >> 8), 3 * LEVELS[(st["s"] >> 16) & 63])
    left, right = road.render_spans(pics[p["si"]][p["cell"]], p["sub"], p["k"], p["ti"])
    lines = gen_data.finalize(left, right)
    return p, left, right, gen_data.gap_scroll(lines, left, right, gen_data.gap_lines(st["s"], st["theta"], gen_data.gap_pick(GAP, st["s"])))


def main():
    out = sys.argv[1]
    t = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    global LEVELS
    global GAP
    LEVELS = chunk_levels(load_tracks()[t])
    GAP = gen_data.gap_chunks(load_tracks()[t])
    with open(os.path.join(BUILD, f"road{t}_{roadgen.PIC_MAX}.pkl"), "rb") as f:
        _stamp, pics = pickle.load(f)
    with open(os.path.join(out, "states.json")) as f:
        states = json.load(f)
    checked = bad = 0
    for st in states:
        if not st["ready"] or st["f"] < 4:
            continue
        p, left, right, lines = expect(st, pics)
        checked += 1
        errs = []
        if (p["cell"], p["sub"], p["k"] & 0xFFFF, p["ti"]) != (st["cell"], st["sub"], st["k"], st["ti"]):
            errs.append(f"cell/sub/k/ti {st['cell']},{st['sub']},{s16(st['k'])},{st['ti']} want {p['cell']},{p['sub']},{p['k']},{p['ti']}")
        gl, gr = st["spanL"], st["spanR"]
        # (the original Game Boy's build with every line in a pair works out the even lines only)
        half = gen_data.DMG and gen_data.DMG_SPLIT == D_TOP
        for d in range(D_TOP, D_END, 2 if half else 1):
            i = d - D_TOP
            if gl[i] != left[d] or gr[i] != right[d]:
                errs.append(f"span line {d}: got {gl[i]},{gr[i]} want {left[d]},{right[d]}")
                break
        if gen_data.DMG:                              # (records of SCY, SCX, BGP: tools/run.cjs)
            for i, want in enumerate(lines):
                got = (st["buf"][3 * i], st["buf"][3 * i + 1])
                if got != want:
                    errs.append(f"scroll record {i}: got {got} want {want}")
                    break
        else:
            for d in range(D_TOP, D_END):
                i = d - D_TOP
                got = (st["buf"][1 + 3 * i + 1], st["buf"][1 + 3 * i + 2])
                if got != lines[i]:
                    errs.append(f"scroll line {d}: got {got} want {lines[i]}")
                    break
        if errs:
            bad += 1
            if bad <= 8:
                print(f"frame {st['f']}: s={st['s'] / 256:.1f} a={s16(st['a']) / 256:.2f} theta={s16(st['theta'] >> 8) / 256:.2f}: " + "; ".join(errs))
    print(f"ref: {checked} frames checked, {bad} differ")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
