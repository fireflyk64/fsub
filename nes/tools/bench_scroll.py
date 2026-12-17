#!/usr/bin/env python3
"""Count presented pictures and missed two-frame deadlines during a steered race."""
import argparse
from collections import Counter
from pathlib import Path

from check_split import steer
from nesrun import Nes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--track", type=int, choices=range(5), default=0)
    parser.add_argument("--split", action="store_true")
    parser.add_argument("--frames", type=int, default=1200)
    parser.add_argument("--level", type=int, choices=range(6), default=2)
    parser.add_argument("--driver", choices=("steer", "gas", "stagger"), default="steer")
    args = parser.parse_args()
    nes = Nes(str(args.rom), inspect_split=args.split and args.driver != "gas")
    nes.labels(args.rom.with_suffix(".lbl"))
    nes.start(wTrack=args.track, wMode=2 if args.split else 0, wLevel=args.level)
    intervals = Counter()
    for f in range(150 + args.frames):
        nes.pad = 1 if args.driver == "gas" else steer(nes, 0)
        if args.split:
            nes.pad2 = 1 if args.driver == "gas" else steer(nes, 1)
            if args.driver == "stagger" and f < 250:
                nes.pad2 = 0
        nes.run()
        if f >= 150 and nes.peek("since") == 0:
            intervals[nes.peek("steps")] += 1
    count = sum(intervals.values())
    if not count:
        raise RuntimeError("No pictures presented")
    print(f"{args.driver}, level {args.level}, track {args.track}, {'split' if args.split else 'solo'}, "
          f"{count} pictures in {args.frames} frames ({60 * count / args.frames:.2f} Hz), "
          f"frames per picture {dict(sorted(intervals.items()))}")


if __name__ == "__main__":
    main()
