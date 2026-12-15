#!/usr/bin/env python3
"""The wind in GOLD WIND's grass for the NES: the two scripts (the wind to the right, to the
left) that src/grass.s's GrassStep plays, a step a picture.  After fsub2/tools/gen_data.py's
grass_script, its original Game Boy's side (64 steps, the band's speed and lag, no tail, no
lit cells there), made for this map: 64 columns, the rows of tiles 1..28 (all that have a
cell of grass and nothing else: nesground.grass_cells).

A cell's blades lean right (0), left (1: the Game Boy mirrors the cell, here it is another
tile), right and lit (2), left and lit (3) (nesground.grass_variant; nesfin.Ground.wind has
the tile numbers).  Left alone a cell is as grass_calm says, which is how LoadTrack puts it.
A gust is a band that crosses the map with the wind, the far rows first: in its head the
blades lean with the wind and are lit, behind it they are as they were.  Between gusts a cell
here and there stirs (leans the other way for a few steps).

The map is twice the Game Boy's across (the same world, a pixel for a pixel: nesground), so
the band goes twice as fast (1.5 cells a step for 0.75) and its rows lag half as much (half a
step a row for one): the same slant on the map, and the whole map in the time the Game Boy's
takes for its own.  The NES lights every cell the head passes (the Game Boy writes only the
ones whose lean changes), so a round is about 2,000 writes for its 64 steps: GRASS_MOST a step
at most (the vertical blank writes GRASS_NMI of them a frame, a picture has two), the cells
nearest the map's middle first (the screen shows the middle; the outer columns only with the
car at the road's edge or across it).  A head that is too late for a cell is left out there;
a cell put back as it was is never left out, only late.

    script = for each of the 64 steps: n, then n x (address high, low, tile)
    (step t of a round leaves every cell as it is at t + 1: as the Game Boy's)

usage: gen_grass.py            (prints what the scripts are)
"""
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nesfin as F  # noqa: E402
import nesground as NG  # noqa: E402

STEPS = 64                          # a round: one of the car's gusts (128 of the game's steps)
SPEED = (3, 2)                      # the band's head: cells a step
LAG = (1, 2)                        # ... a row nearer starts this many steps later
HEAD = 3                            # cells wide (the Game Boy's original: 2 at its speed)
GRASS_MOST = 40                     # cells written in a step at most
GRASS_NMI = 20                      # ... in a vertical blank (src/grass.s)
STIRS = 2                           # cells that begin to stir a step
FIRST_ROW = 1


def grass_track():
    return [i for i, t in enumerate(F.GD.load_tracks()) if F.style_of(t) == "grass"][0]


def address(ty, tx):
    return 0x2000 + (0x400 if tx >= 32 else 0) + ty * 32 + (tx & 31)


def scripts(ground=None, verbose=False):
    """-> (script for the wind to the right, to the left), each bytes; and a dict of numbers."""
    g = ground or F.ground("grass")
    cells = sorted(g.wind)
    calm = {c: NG.grass_calm(*c) for c in cells}
    last = max(ty for ty, _ in cells)
    life = math.ceil((64 + HEAD) * SPEED[1] / SPEED[0])
    t0 = STEPS - life - (last - FIRST_ROW) * LAG[0] // LAG[1] - 4
    assert t0 > 0, t0
    rnd = random.Random(7)
    stir = {}
    for t in range(2, STEPS - 14):
        for _ in range(STIRS):
            c = rnd.choice(cells)
            for k in range(rnd.randint(4, 6)):
                stir[c, t + k] = 1

    def state(c, t, wind):
        ty, tx = c
        u = t - t0 - (ty - FIRST_ROW) * LAG[0] // LAG[1]
        if 0 <= u < life:
            back = u * SPEED[0] // SPEED[1] - (tx if wind > 0 else 63 - tx)
            if 0 <= back < HEAD:
                return 2 if wind > 0 else 3
        return calm[c] ^ stir.get((c, t), 0)

    def middle(c):                  # how far from the map's middle (0 the nearest)
        return int(abs(c[1] - 31.5)) // 4

    out, stats = [], {"most": 0, "writes": [], "dropped": [], "late": [], "late_mid": []}
    for wind in (1, -1):
        script = bytearray()
        now = dict(calm)
        due = {}                    # cell -> the step its change has waited since
        lit = set()                 # ... a change to the head's
        dropped = late = late_mid = writes = 0
        for t in range(1, STEPS + 1):
            want = {c: state(c, t % STEPS, wind) for c in cells}
            for c in cells:         # a head gone by before it was drawn: left out
                if c in due and now[c] == want[c]:
                    dropped += c in lit
                    del due[c]
                    lit.discard(c)
            todo = [c for c in cells if want[c] != now[c]]
            for c in todo:
                due.setdefault(c, t)
                if want[c] & 2:
                    lit.add(c)
            # first what is late, put back as it was; then by the middle's nearness, the
            # oldest first
            todo.sort(key=lambda c: (0 if now[c] & 2 and t > due[c] else 1, middle(c), due[c], c))
            put = []
            for c in todo[:GRASS_MOST]:
                if t - due[c]:
                    late = max(late, t - due[c])
                    if middle(c) < 4:
                        late_mid = max(late_mid, t - due[c])
                now[c] = want[c]
                del due[c]
                lit.discard(c)
                a = address(*c)
                put += [a >> 8, a & 255, g.wind[c][want[c]]]
            writes += len(put) // 3
            stats["most"] = max(stats["most"], len(put) // 3)
            script += bytes([len(put) // 3]) + bytes(put)
        assert all(now[c] == calm[c] for c in cells), "a round must end as it began"
        out.append(bytes(script))
        stats["writes"].append(writes)
        stats["dropped"].append(dropped)
        stats["late"].append(late)
        stats["late_mid"].append(late_mid)
    stats.update(cells=len(cells), t0=t0, life=life, sizes=[len(s) for s in out])
    return out, stats


def model(script, steps, nt=None):
    """The two nametables (2048 bytes) after `steps` steps of a script from the start of a
    round (nt: as they were; by default as LoadTrack puts them)."""
    nt = bytearray(nt if nt is not None else b"".join(F.ground("grass").nametables()))
    p = 0
    for _ in range(steps):
        n = script[p]
        for i in range(n):
            hi, lo, v = script[p + 1 + 3 * i:p + 4 + 3 * i]
            nt[(hi << 8 | lo) - 0x2000] = v
        p += 1 + 3 * n
    return nt


def step_offsets(script):
    """The offset of each step's data in a script."""
    out, p = [], 0
    for _ in range(STEPS):
        out.append(p)
        p += 1 + 3 * script[p]
    assert p == len(script)
    return out


if __name__ == "__main__":
    s, st = scripts()
    print(f"gen_grass: {st['cells']} cells; scripts {st['sizes'][0]} + {st['sizes'][1]} bytes; "
          f"{st['writes']} writes a round, at most {st['most']} a step; heads left out {st['dropped']}; "
          f"latest {st['late']} steps ({st['late_mid']} in the middle 32 columns); band from step {st['t0']}, "
          f"{st['life']} steps a row")
