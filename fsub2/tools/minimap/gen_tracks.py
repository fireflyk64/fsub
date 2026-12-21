#!/usr/bin/env python3
"""The tracks.  Each becomes a 512-byte block that fzero.asm copies into RAM when it is chosen:

    0    bend of each chunk (0 hard left .. 32 straight .. 64 hard right: level L turns the
         road L * 90 / 16 degrees in the chunk; +128 = "special tight": drawn tighter)
    64   the same for the tunnel short cut
    128  pace of the field through each chunk (1/16 unit per frame; each rival adds its skill)
    192  what appears LEAD chunks ahead on entering each chunk (see the codes below)
    256  scenery of each chunk (an index into the track's palette set)
    320  crosswind in each chunk (signed, 1/16 pixel per frame; positive blows to the right)
    384  skyline, palette set, chunk where the tunnel comes back up, chunks it cuts off
    388  things painted across the road: (first chunk it shows from, chunks it stays
         relevant, start, end, kind), ended by $FF

One lap is 64 chunks of 256 units.  usage: gen_tracks.py OUT.bin
"""
import math
import os
import re
import sys

MOUTH, B0, B1, B2, B3, DIRT_L, DIRT_R, PAD_L, PAD_R, HEAL_L, HEAL_R, JUMP_L, JUMP_R = range(1, 14)
# (the 60 Hz game's own, tools/gen_data.py thing_table: a jump pad in the middle of the road,
# the pad before a gap in the road)
JUMP_M, GAP_PAD = 14, 15
PLAIN, DASH, JUMP, DARK = 0, 1, 2, 4            # painted bands (3 is unused)
TIGHT = 128
FUTURE, OLDTOWN, OCEAN, PLAINS = range(4)       # skylines, in gen_gfx.py's order
RINGS = 4                                       # (the 60 Hz game's: RING ROAD's)
# sceneries are indexes into a palette set; 1 is always the roofed underpass
SET_CITY = 0                                    # 0 city, 1 underpass, 2 water
SET_FIELD = 1                                   # 0 wheat fields, 1 underpass, 2 city
SET_MOON = 2                                    # 0 the moon's crust, 1 underpass, 2 lava
START_LINE = [(0, 24, PLAIN), (24, 48, DARK), (48, 72, PLAIN)]
RECHARGE = {1: HEAL_L, 2: HEAL_L}               # the pit: two recharge patches on the left, after the line
# Things appear this many chunks before they sit (SPAWN_DIST in gen_gfx.py is LEAD * 256):
# about 1.2 s at top speed between showing up and reaching the car, time enough for a person
# to see one and get out of its way (two chunks, 0.7 s, was not: a person needs about 0.45 s to
# take in what it is and which way to go, and 0.3 to steer a lane over).
LEAD = 3


def chunk(n, extra=0):
    return n * 256 + extra


# A course is straights and corners, in chunks:
#   ("S", n)              n chunks of straight
#   ("R", level, n)       a right-hand corner n chunks long; ("L", ...) a left-hand one
#   ("RT", level, n)      the same, "special tight": it looks tighter than it is
# No corner is tighter than level 16 (90 degrees in a chunk, a radius of 163 units): F-Zero's
# own courses are never tighter than that (tools/FZERO_DYNAMICS.md), and its driving is fsub's.
# A sharper turn is spread over more chunks.
# A corner turns level * n / 16 quarter-turns: level 16 for one chunk is 90 degrees, 32 for
# one chunk is a 180-degree hairpin, 8 for two chunks a 90-degree sweeper.  A lap must turn
# exactly once round (so three rights and a left come out even), and corners in opposite
# directions need a straight between them.  At racing speed a chunk takes about half a second.
QUARTER = 16                                    # level-chunks in a 90-degree turn


def course(sections):
    out, heading, last = [], 0, None
    for s in sections:
        if s[0] == "S":
            out += [32] * s[1]
            last = None
            continue
        kind, level, n = s
        assert level in (8, 16), f"{s}: no tighter than level 16 (F-Zero's tightest)"
        right = kind[0] == "R"
        assert last in (None, right), f"{s}: opposite corners need a straight between them"
        out += [(32 + level if right else 32 - level) | (TIGHT if kind.endswith("T") else 0)] * n
        heading += level * n if right else -level * n
        last = right
    assert len(out) == 64, f"lap is {len(out)} chunks, not 64"
    assert abs(heading) == 4 * QUARTER, f"lap turns {heading * 90 / QUARTER} degrees, not 360"
    return out


TRACKS = [
    dict(  # 0  NEO CITY: a bit of everything
        skyline=FUTURE, palset=SET_CITY, exit=28, skip=3,
        course=[("S", 6), ("R", 8, 2), ("S", 3), ("L", 16, 1), ("S", 6), ("R", 16, 2), ("S", 2),
                ("R", 16, 1), ("S", 3), ("L", 16, 1), ("S", 7), ("R", 8, 2),     # (sweepers to carve:
                ("S", 2), ("L", 8, 2), ("S", 6), ("R", 16, 1), ("S", 3), ("L", 16, 1), ("S", 4),   # the inside
                ("R", 16, 1), ("S", 2), ("R", 8, 2), ("S", 4)],                  # is the short way)
        scenes=[(40, 0), (6, 2), (4, 0), (5, 1), (9, 0)],
        wind=[(64, 0)],
        things={4: PAD_R,                               # launch pad
                9: B0,                                  # brake marker before the first left
                13: MOUTH,                              # the Fork, a chunk past the corner: the
                                                        # tunnel skips straight road to the hairpin
                14: PAD_R,                              # or a boost on the right
                18: DIRT_R,                             # Dirt Hairpin: no inside line (it turns right)
                20: PAD_L, 24: B1,
                31: B0, 33: B3,                         # Barrier Straight
                41: DIRT_L, 43: DIRT_R, 45: DIRT_L,     # Causeway Slalom
                36: JUMP_L,                             # a ramp out of the sweeper (cross for it)
                40: PAD_R,
                48: PAD_R,
                52: B1, 53: B2,                         # the Underpass: hug a wall
                60: PAD_L, 61: PAD_R},                  # a pad on either side: pick one
        bands=START_LINE),
    dict(  # 1  BLUE DEEP: long sweepers over the sea, boost pads on the outside of the waves
        skyline=OCEAN, palset=SET_CITY, exit=0, skip=0,
        course=[("S", 6), ("R", 8, 2), ("S", 3), ("L", 8, 2), ("S", 3), ("R", 16, 2), ("S", 4),
                ("L", 8, 2), ("S", 3), ("R", 8, 2), ("S", 2), ("L", 8, 2), ("S", 2), ("R", 8, 2),
                ("S", 2), ("L", 8, 2), ("S", 4), ("R", 16, 2), ("S", 9), ("R", 8, 2), ("S", 6)],
        scenes=[(4, 0), (56, 2), (4, 0)],               # harbour at the line, open water beyond
        wind=[(64, 0)],
        things={4: PAD_R, 9: PAD_L,
                19: DIRT_L, 21: DIRT_R, 23: DIRT_L,     # the Sandbars
                25: PAD_R,
                29: PAD_L, 33: PAD_R, 37: PAD_L, 41: PAD_R,   # the Waves: a pad outside each one
                18: PAD_R,
                48: B1, 49: B2,                         # pick a side
                52: JUMP_L,                             # a ramp over the sea
                55: DIRT_R, 59: PAD_R, 61: PAD_L},
        # (the 60 Hz game: the track's own thing) the road is ice, from edge to edge, for a few
        # seconds at a time: (first chunk, chunks).  Through the first left, through two of
        # the Waves, and through the last sweeper.  (Not the hairpins: no speed gets a car
        # round one on ice without the rail.)
        ice=[(9, 6), (26, 8), (53, 6)],
        bands=START_LINE),
    dict(  # 2  GOLD WIND: long straights, a few big corners, and a crosswind to lean into
        skyline=PLAINS, palset=SET_FIELD, exit=0, skip=0,
        course=[("S", 10), ("R", 16, 2), ("S", 10), ("L", 8, 2), ("S", 4), ("R", 8, 2), ("S", 10),
                ("R", 16, 2), ("S", 10), ("L", 16, 1), ("S", 4), ("R", 16, 1), ("S", 6)],
        scenes=[(64, 0)],
        wind=[(10, 10), (2, 0), (10, -12), (8, 0), (10, 12), (2, 0), (10, -10), (12, 8)],
        things={4: PAD_L, 5: DIRT_R, 7: DIRT_R,         # the wind carries you into the dirt
                14: DIRT_L, 16: PAD_R, 18: DIRT_L, 20: DIRT_L,
                27: B0, 31: B3,
                34: DIRT_R, 36: PAD_L, 38: DIRT_R,
                45: B2, 47: DIRT_L, 49: PAD_R,
                24: PAD_R, 42: PAD_L,                   # (the wind blows you off a pad's middle)
                55: B1, 60: DIRT_L, 62: PAD_R},
        bands=START_LINE),
    dict(  # 3  OLD PORT: corners close together, and two hairpins
        skyline=OLDTOWN, palset=SET_CITY, exit=0, skip=0,
        course=[("S", 4), ("R", 16, 1), ("R", 8, 1), ("S", 1), ("L", 16, 1), ("L", 8, 1), ("S", 2),
                ("RT", 16, 2), ("S", 3),
                ("L", 16, 1), ("S", 2), ("R", 16, 1), ("S", 2), ("L", 16, 1), ("S", 2),
                ("R", 16, 1), ("S", 4), ("R", 16, 2), ("S", 2), ("L", 16, 1), ("L", 8, 1), ("S", 2),
                ("R", 16, 1), ("R", 8, 1), ("S", 3), ("L", 16, 1), ("S", 3), ("R", 16, 1), ("S", 16)],
        scenes=[(16, 0), (10, 1), (38, 0)],             # the dock chicane runs under the docks
        wind=[(64, 0)],
        things={9: B0,                                  # last marker before the Tight One (11)
                13: PAD_L,                              # and the reward for getting round it
                                                        # (spent before the left at 16)
                18: B3, 21: B0, 24: B3,                 # the Dock Chicane: a chunk past each exit
                28: DIRT_R,                             # inside of the hairpin at 30
                41: B2, 45: DIRT_L, 49: PAD_R, 50: B1, 52: PAD_R,   # (pads on the home straight,
                54: JUMP_L, 56: PAD_L, 59: PAD_L},                    #  a ramp onto one of them)
        bands=START_LINE),
    dict(  # 4  RING ROAD (the 60 Hz game's own): a moon's crust under a ringed giant.  The
           # Serpent: twenty chunks of esses, a boost pad inside five of the bends and dirt
           # outside the other five.  The hairpin, then the Leap: a hop, a chasm of lava
           # and a hop, one after another down one straight.  The Steps: three square corners
           # with a barrier between each.  A second hairpin and a second chasm on the way home.
        name="RING ROAD", skyline=RINGS, palset=SET_MOON, exit=0, skip=0,
        course=[("S", 5), ("R", 8, 2), ("S", 3),
                ("L", 8, 1), ("S", 1), ("R", 8, 1), ("S", 1), ("L", 8, 1), ("S", 1), ("R", 8, 1), ("S", 1),
                ("R", 8, 1), ("S", 1), ("L", 8, 1), ("S", 1), ("R", 8, 1), ("S", 1), ("L", 8, 1), ("S", 1),
                ("R", 8, 1), ("S", 1), ("L", 8, 1), ("S", 3),
                ("R", 16, 2), ("S", 10),
                ("L", 16, 1), ("S", 1), ("R", 16, 1), ("S", 1), ("L", 16, 1), ("S", 3),
                ("R", 16, 2), ("S", 10)],
        scenes=[(28, 0), (16, 2), (6, 0), (11, 2), (3, 0)],   # lava under the Leap and the last chasm
        wind=[(64, 0)],
        things={4: PAD_R,
                # The Serpent: every bend's inside is the way, a pad there or dirt across from
                # it.  Along one side: two or three pads and as many patches of dirt.
                10: PAD_L, 12: PAD_R, 14: DIRT_R, 16: DIRT_L, 18: PAD_R,
                20: PAD_L, 22: DIRT_L, 24: DIRT_R, 26: PAD_R, 28: DIRT_R,
                35: JUMP_M, 38: GAP_PAD, 41: JUMP_M,              # the Leap
                45: B0, 47: B3,                                   # the Steps
                50: PAD_L,
                58: GAP_PAD,                                      # the last chasm
                61: PAD_R, 63: PAD_L},
        bands=START_LINE),
]


def spread(sections, what):
    out = []
    for n, v in sections:
        out += [v] * n
    assert len(out) == 64, (what, len(out))
    return out


sys.path.insert(0, os.path.dirname(__file__))
import gen_physics                              # noqa: E402  (F-Zero's driving, in fsub's units)

ACE_STRAIGHT = 8.3                              # the best rival's speed on the straight: just
                                                # under the top speed (8), which the car only
                                                # creeps up to (F-Zero's acceleration)
STEP = 2 * math.pi / 192                        # radians in an angle step


ACE_BEND = 0.7                                  # ...and how much better it does through a bend, on a
                                                # good line (the driver's: a bend does not slow the
                                                # car, its inside and outside pay: fzero.asm wBank)


def corner_speed(b, n):
    """(F-Zero's driving: the fastest a car follows n chunks of bend level b, where its most
    turning at that speed is what the road turns under it.  Not the game's any more: the bend
    does not turn the car, so it does not slow it.)"""
    curvature = b * 3 / 256 * STEP
    v = 12.0
    while v > 2 and 14 * gen_physics.turn_factor(v / gen_physics.S) * 4 / 8 / 256 * STEP < curvature * v:
        v -= 0.05
    return v


def paces(bends):
    """What the best rival does through each chunk (1/16 unit a frame), less the 25 its
    skill adds back: flat out on the straight, and each corner as a good driver takes it."""
    out = []
    for i, bend in enumerate(bends):
        b = abs((bend & 127) - 32)
        start, end = i, i + 1                     # the whole of the corner this chunk is in
        while bends[(start - 1) % 64] == bend and end - start < 8:
            start -= 1
        while bends[end % 64] == bend and end - start < 8:
            end += 1
        n = end - start
        ace = ACE_STRAIGHT if b < 2 else ACE_STRAIGHT + ACE_BEND
        out.append(int(round(ace * 16)) - 25)
    return out


def block(t):
    bends = course(t["course"])
    if t["skip"]:                                 # the tunnel's short cut must jump straight road
        mouth = next(c for c, w in t["things"].items() if w == MOUTH)
        assert all(b == 32 for b in bends[mouth:mouth + t["skip"] + 2]), "the short cut skips a corner"
    out = bytearray(bends)
    out += bytes(bends)                           # underground the course is the same shape
    out += bytes(paces(bends))
    things = [0] * 64
    for where, what in {**RECHARGE, **t["things"]}.items():
        assert things[(where - LEAD) % 64] == 0
        things[(where - LEAD) % 64] = what        # it shows up LEAD chunks before it sits
    # A ramp's flight takes the car on about two chunks with no steering: a bend there that
    # throws it toward the ramp's side (outward: a right-hand bend throws it left) would put
    # it over the rail whatever the player did.
    for where, what in t["things"].items():
        if what in (JUMP_L, JUMP_R):
            for c in range(where, where + 3):
                b = bends[c % 64] & 127
                assert not (what == JUMP_L and b > 32 or what == JUMP_R and b < 32), f"ramp at {where}: a bend at {c} throws the car over its side"
    # The game has two slots for things on the road: none may come third in three chunks.
    at = [any(things[(c - LEAD) % 64] for _ in [0]) for c in range(64)]
    for c in range(64):
        assert sum(at[(c + k) % 64] for k in range(3)) <= 2, f"three things in a row from chunk {c}"
    out += bytes(things)
    out += bytes(spread(t["scenes"], "scenes"))
    out += bytes(w & 255 for w in spread(t["wind"], "wind"))
    out += bytes((t["skyline"], t["palset"], t["exit"], t["skip"]))
    for start, end, kind in t["bands"]:
        out += bytes((((start // 256) - 8) & 63, (end - 1) // 256 - start // 256 + 9,
                      start & 255, start >> 8, end & 255, end >> 8, kind))
    out.append(0xFF)
    assert len(out) <= 512
    return bytes(out) + bytes(512 - len(out))


if __name__ == "__main__":
    with open(sys.argv[1], "wb") as f:
        for t in TRACKS:
            f.write(block(t))
    print(f"gen_tracks: {len(TRACKS)} tracks")
