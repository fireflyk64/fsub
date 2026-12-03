"""Shared helpers for the fsub2 figures: load captures, and a small software PPU for the ground."""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, '..', '..', 'fsub2fresh', 'tools')
sys.path.insert(0, TOOLS)
import common            # noqa: E402
import gen_data          # noqa: E402
import road              # noqa: E402

GROUND = gen_data.ground_pixels()          # 112 x 256 colour numbers: map rows 0..111
FIRST = common.HORIZON_Y + common.D_TOP    # 56: first ground line on screen
LAST = common.HORIZON_Y + common.D_END     # 136: the status bar


class Run:
    def __init__(self, d):
        self.dir = d
        with open(os.path.join(d, 'states.json')) as f:
            self.st = json.load(f)
        self.n = len(self.st)
        self._fr = np.memmap(os.path.join(d, 'frames.rgba'), dtype=np.uint8, mode='r',
                             shape=(self.n, 144, 160, 4))

    def frame(self, f):
        return np.array(self._fr[f, :, :, :3])

    def lines(self, f, which='shown'):
        """[(flag, SCY, SCX)] for screen lines 56..135 of the buffer."""
        b = self.st[f][which]
        return [(b[1 + 3 * i], b[2 + 3 * i], b[3 + 3 * i]) for i in range(common.D_END - common.D_TOP)]


def rgb555(lo, hi):
    c = lo | (hi << 8)
    return np.array([(c & 31) * 255 // 31, ((c >> 5) & 31) * 255 // 31, ((c >> 10) & 31) * 255 // 31])


def line_palettes(st, which='shown'):
    """The four colours of BG palette 0 on each ground line, as the interrupt leaves them."""
    pal = st['pal']
    b = st[which]
    out = []
    cur = None
    base = [rgb555(pal[8 * 1 + 0], pal[8 * 1 + 1]), rgb555(pal[8 * 1 + 2], pal[8 * 1 + 3])]
    for i in range(common.D_END - common.D_TOP):
        flag = b[1 + 3 * i]
        if flag:
            cur = [rgb555(pal[flag], pal[flag + 1]), rgb555(pal[flag + 2], pal[flag + 3])]
        out.append(np.array(base + cur))
    return out


def ground_numbers(lines):
    """Colour numbers of the ground lines (80 x 160) from (flag, SCY, SCX) records."""
    out = np.zeros((len(lines), 160), dtype=np.int32)
    rows = np.zeros(len(lines), dtype=np.int32)
    for i, (_f, scy, scx) in enumerate(lines):
        row = (FIRST + i + scy) & 255
        rows[i] = row
        src = GROUND[row] if row < len(GROUND) else np.zeros(256, dtype=np.int32)
        out[i] = src[(np.arange(160) + scx) & 255]
    return out, rows
