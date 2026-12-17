#!/usr/bin/env python3
"""Exercise both controller ports and verify the shared grid in Mesen."""
import argparse
from pathlib import Path

from check_split import car, steer
from nesrun import Nes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--first", type=int, choices=(1, 2), default=1)
    parser.add_argument("--track", type=int, choices=range(5), default=0)
    parser.add_argument("--level", type=int, choices=range(6), default=2)
    args = parser.parse_args()
    nes = Nes(str(args.rom), inspect_split=True)
    nes.labels(args.rom.with_suffix(".lbl"))
    nes.start(wMode=2, wTrack=args.track, wLevel=args.level)
    nes.poke("preOff", 1)  # sample both banks after sync, before the next drive step

    def read(p, name, offset=0):
        return nes.wram[nes.sym[name] - 0x6000 + 0x8000 * p + offset]

    def rival(p, i, field):
        return read(p, "wRivals", 16 * i + field)

    def ahead(p, i):
        return (rival(p, i, 1) + 256 * rival(p, i, 2) + 16384 * rival(p, i, 11)) & 65535

    def position(p):
        lap = read(p, "wLap") - read(p, "wLapDebt")
        return (car(nes, p)[0] >> 8) + 16384 * lap

    first = args.first - 1
    samples = 0
    on_ice = set()
    for frame in range(850):
        pads = [steer(nes, p) for p in range(2)]
        if frame < 240:
            pads[1 - first] = 0
        nes.pad, nes.pad2 = pads
        nes.run()
        if frame == 230:
            assert car(nes, first)[0] > 0 and car(nes, 1 - first)[0] == 0
        if not nes.peek("ready") or frame < 20:
            continue
        samples += 1
        for p in range(2):
            q = 1 - p
            chunk = car(nes, p)[0] >> 16
            assert read(p, "wIce") == read(p, "wScenery", chunk) >> 7
            if read(p, "wIce"):
                on_ice.add(p)
            assert read(p, "wLinked") == p + 1
            if frame < 90:
                assert car(nes, p)[1] == (-11 if not p else 11) * 256
            delta = position(q) - position(p)
            assert rival(p, 2, 15) == 128
            assert ahead(p, 2) == delta & 65535, (frame, p)
            assert rival(p, 2, 5) == (car(nes, q)[1] >> 8) & 255
            if args.level:
                assert rival(p, 0, 15) == 0 and rival(p, 1, 15) == 128
                if frame < 90:
                    assert all(rival(p, i, 9) for i in range(3))
                assert rival(p, 1, 7) == rival(q, 0, 7)
                assert ahead(p, 1) == (delta + ahead(q, 0)) & 65535
                assert rival(p, 1, 5) == rival(q, 0, 5)
            else:
                assert all(rival(p, i, 15) & 64 for i in (0, 1))
    if args.track == 1:
        assert on_ice == {0, 1}, "Both cars must reach the first ice section"
    assert samples > 20 and car(nes, 1 - first)[0] > 0
    print(f"Port {args.first} first, level {args.level}, {samples} synchronized pictures OK")


if __name__ == "__main__":
    main()
