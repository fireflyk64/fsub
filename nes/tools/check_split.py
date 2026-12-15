#!/usr/bin/env python3
"""A split screen against the reference: races of two players (both controllers driven), and
at pictures along them, each view's records (tools/nesfin.py finalize_split, for the car each
player's game has) and the picture itself, scanline for scanline.

usage: check_split.py [ROM] [FRAMES] [TRACK]
"""
import os
import pickle
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nesfin as F  # noqa: E402
import nesroad as R  # noqa: E402
from check import GREYS  # noqa: E402
from nesrun import Nes  # noqa: E402

VIEW_TOP = (16, 128)
RECS = 69


def car(nes, p):
    """Player p's wS, wA, wTheta: in zero page if theirs is in, else in their bank's zpSave."""
    if nes.peek("player") == p:
        raw = nes.peek("wS", 8)
    else:
        a = nes.sym["zpSave"] - 0x6000 + (0x8000 if p else 0)
        raw = bytes(nes.wram[a:a + 8])
    S = raw[0] | raw[1] << 8 | raw[2] << 16
    A = int.from_bytes(raw[3:5], "little", signed=True)
    T = int.from_bytes(raw[6:8], "little", signed=True)
    return S, A, T


def steer(nes, p):
    S, A, T = car(nes, p)
    want = max(-12, min(12, -(A / 256 - (20 if p else -20)) * 0.35))
    k = 1
    if T / 256 < want - 0.6:
        k |= 1 << 7
    if T / 256 > want + 0.6:
        k |= 1 << 6
    return k


def main():
    rom = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "build", "fsub.nes")
    frames = int(sys.argv[2]) if len(sys.argv) > 2 else 900
    t = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    track = R.gb.load_tracks()[t]
    levels = R.gb.chunk_levels(track)
    g = F.ground(F.style_of(track))
    gpx = F.gap_picture(g)
    pics = pickle.load(open(os.path.join(HERE, "..", "build", f"road{t}.pkl"), "rb"))[1]
    nes = Nes(rom)
    nes.labels(os.path.join(os.path.dirname(os.path.abspath(rom)), "fsub.lbl"))
    nes.start(wTrack=t, wLevel=2, wMode=2, wColour=0)
    checked = bad = badpix = 0
    pending = None
    chunk = int(os.environ.get("CHUNK", "-1"))            # CHUNK=n: both cars put there at frame 200
    gaps = 0
    past = 0
    for f in range(frames):
        nes.pad, nes.pad2 = steer(nes, 0), steer(nes, 1)
        nes.run()
        if f == 200 and chunk >= 0:
            for p in (0, 1):
                if nes.peek("player") == p:
                    nes.poke("wS", 0, 0, chunk)
                else:
                    a = nes.sym["zpSave"] - 0x6000 + (0x8000 if p else 0)
                    nes.wram[a], nes.wram[a + 1], nes.wram[a + 2] = 0, 0, chunk
        if pending is not None and (F.style_of(track) == "grass" or nes.wram[nes.sym["wSceneNow"] - 0x6000]
                                    or nes.wram[nes.sym["wFadeLeft"] - 0x6000]):
            pending = None                          # (the wind moves the grass's cells: tools/check_grass.py;
                                                    # another scenery recolours the ground)
        if pending is not None and nes.peek("since") == 0 and nes.peek("back") != pending[0]:
            # the picture went up in this frame's blank: the next frame shows it
            nes.run()
            frame = nes.frame
            wrong = 0
            for p, recs in enumerate(pending[1]):
                k = 0
                for i, (nt, m, x8, lo, bank) in zip(F.SPLIT_LINES, recs):
                    x = x8 | (256 if nt & 4 else 0)
                    pic, m0 = (gpx, F.GAP_ROW) if nt & 8 else (g.px, 0)
                    m -= m0
                    combo = bank - g.page0 - len(g.pairs) * g.band_of[m // 8]
                    sa, sb = g.pairs[combo]
                    lut = np.array([3 - g.c0, 2, 3 - sa, 3 - sb])
                    y0 = VIEW_TOP[p] + 3 * i // 2
                    for k2 in range(F.split_rows(i)):
                        if m + k2 >= pic.shape[0]:      # (the road across the line, FULL_ROW, six
                            past += 1                   # scanlines: two past the picture's foot)
                            continue
                        row = lut[pic[m + k2, (np.arange(256) + x) % pic.shape[1]]]
                        got = GREYS[frame[y0 + k2, :, 0]]
                        # (sprites drawn over the ground are not the ground's)
                        diff = (got != row)
                        if diff.mean() > 0.2:
                            wrong += 1
                            if os.environ.get("SHOWBAD"):
                                print(f"frame {f}: view {p + 1} line {i} row {k2}: nt {nt} x {x8} lo {lo:02X} bank {bank}: {diff.mean():.2f} wrong; lastFull {pend_full} M {pend_m}")
            badpix += wrong > 0
            pending = None
        if nes.peek("ready") and pending is None and f > 30 and not 195 <= f <= 215:
            back = nes.peek("back")
            buf = nes.sym["bufA" if back == 0 else "bufB"]
            raw = nes.peek(buf, 5 * RECS)
            views = []
            errs = []
            full = nes.peek("lastFull")              # (the view drawn in full, if any; the rest moved on)
            for p in (0, 1):
                got = [tuple(raw[fld * RECS + 1 + p + i] for fld in range(5)) for i in F.SPLIT_LINES]
                if p != full:
                    views.append(got)
                    continue
                S, A, T = car(nes, p)
                pp = R.frame_params(S, A, T, 3 * levels[(S >> 16) & 63])
                left, right = R.render_spans(pics[pp["si"]][pp["cell"]], pp)
                combos = F.combos(g, (S >> 12) & 255, (S >> 8) & 255)
                want = F.finalize_split(g, left, right, combos)
                gb = 0x8000 if p and nes.peek("player") != p else 0      # (their bank's copy)
                ga = lambda nm: nes.wram[nes.sym[nm] - 0x6000 + (0x8000 if p else 0)]
                gap = (ga("hGapD"), ga("hGapN"))
                want = F.gap_scroll(g, want, left, right, combos, gap, split=True)
                gaps += gap[1] > 0
                for i, a, b in zip(F.SPLIT_LINES, got, want):
                    if a != b:
                        errs.append(f"player {p + 1} line {i}: got {a} want {b}")
                        break
                views.append(want)
            checked += 1
            if errs:
                bad += 1
                if bad <= 5:
                    print(f"frame {f}: " + "; ".join(errs))
            pending = (back, views)
            pend_full, pend_m = full, (nes.peek("splitM"), nes.peek("splitM", off=1))
    print(f"check_split: track {t}: {checked} pictures, {bad} with records not the reference's, "
          f"{badpix} whose ground on the screen is not its records' (lines over a fifth wrong); a gap in sight {gaps} times; {past} scanlines of the road across a line past the picture")
    return 1 if bad or badpix else 0


if __name__ == "__main__":
    sys.exit(main())
