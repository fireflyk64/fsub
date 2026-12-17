"""Run a battery-free release ROM in Mesen with controller input only."""
import argparse
from collections import Counter
from pathlib import Path

from check_split import car, steer
from nesrun import Nes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom', type=Path, nargs='?', default=Path('build/solo/fsub.nes'))
    parser.add_argument('--track', type=int, choices=range(5), default=0)
    parser.add_argument('--frames', type=int, default=1200)
    parser.add_argument('--expert', action='store_true')
    args = parser.parse_args()
    rom = args.rom.read_bytes()
    assert len(rom) == 16 + 320 * 1024
    assert rom[:16] == b'NES\x1a\x10\x08\x41\x08\0\0\x07' + bytes(5)
    nes = Nes(str(args.rom))
    nes.labels(str(args.rom.with_suffix('.lbl')))
    nes.run(24)
    assert nes.peek('inMenu')

    def tap(button):
        nes.pad = button
        nes.run(4)
        nes.pad = 0
        nes.run(4)

    for _ in range(args.track):
        tap(128)
    if args.expert:
        tap(32)
        tap(32)
        tap(64)
        tap(64)
    nes.pad = 8
    nes.run(3)
    nes.pad = 1
    nes.run(150)
    assert not nes.peek('inMenu') and nes.peek('topBank') == 18 + 2 * args.track
    start = car(nes, 0)[0]
    intervals = Counter()
    last = None
    for f in range(args.frames):
        nes.pad = steer(nes, 0)
        nes.run()
        if nes.peek('since') == 0:
            if last is not None:
                assert f - last == nes.peek('steps')
            intervals[nes.peek('steps')] += 1
            last = f
    print('Track', args.track, 'video frames per picture', dict(intervals))
    assert intervals and car(nes, 0)[0] != start
    assert intervals.keys() == {2} and abs(2 * intervals[2] - args.frames) <= 1
    nes.pad = 12
    nes.run(18)
    assert nes.peek('inMenu')


if __name__ == '__main__':
    main()
