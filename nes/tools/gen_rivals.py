#!/usr/bin/env python3
"""The rivals' tables and numbers for the NES (src/rivals.s) -> build/rival_tabs.inc.

Two kinds.  The game's own (the grid, the levels' pace, a flight's arc, every DEF of the
logic) are read out of fsub2/src/rivals.asm, the original Game Boy's side of each IF DEF(DMG),
so they cannot drift.  The picture's (fsub2/tools/gen_data.py rival_tables) are made again
for the NES picture: a ground line is a pair of scanlines, line d shows depth 13312 / d (the
Game Boy: 16640 / d, its line 1.25 of this one), x = 128 + u d / 52 (80 + u d / 104).

usage: gen_rivals.py [OUT.inc]
"""
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nesroad  # noqa: E402  (the NES picture's numbers; the Game Boy's as nesroad.gb)

GB_SRC = os.path.join(HERE, "..", "..", "fsub2", "src", "rivals.asm")
GB_GEN = os.path.join(HERE, "..", "..", "fsub2", "tools", "gen_data.py")

H = nesroad.H                           # 13312
GB_H = nesroad.gb.H                     # 16640
LINE = H / GB_H                         # a Game Boy ground line is this much of ours: 0.8
XS = 256 / 160.0                        # a Game Boy pixel across, and down: 1.6
D_TOP, D_END, CAR_D = nesroad.D_TOP, nesroad.D_END, nesroad.CAR_D
GROUND_Y = 88                           # (src/defs.inc)
XO = nesroad.XO_OFF                     # an edge in spanL/spanR is x + 768


def gb_source():
    """rivals.asm with the other side of every IF DEF(DMG) taken out."""
    out, stack = [], []
    for line in open(GB_SRC):
        s = line.split(";")[0].strip()
        if re.match(r"IF\b", s):
            m = re.match(r"IF\s+(!?)DEF\(DMG\)", s)
            stack.append([bool(m), (m.group(1) == "") if m else True])
            continue
        if s == "ELSE" and stack:
            if stack[-1][0]:
                stack[-1][1] = not stack[-1][1]
            continue
        if s == "ENDC" and stack:
            stack.pop()
            continue
        if all(keep for _, keep in stack):
            out.append(line)
    return "".join(out)


SRC = gb_source()


def gen_const(name):
    m = re.search(rf"^{name} = (\d+)", open(GB_GEN).read(), re.M)
    return int(m.group(1))


RIV_HALF = gen_const("RIV_HALF")        # the road's half width in wA's units: 52
RIV_NEAR_Z = gen_const("RIV_NEAR_Z")    # the nearest depth a rival is drawn at: 180
GAP_FROM = gen_const("GAP_FROM")
GAP_LEN = gen_const("GAP_LEN")


def defs():
    """Every DEF name EQU value of rivals.asm (the original Game Boy's), worked out in order."""
    env = {"GAP_FROM": GAP_FROM, "GAP_LEN": GAP_LEN, "OAMF_PAL1": 0x10}
    for m in re.finditer(r"^DEF\s+(\w+)\s+EQU\s+([^;\n]+)", SRC, re.M):
        expr = m.group(2).strip().replace("$", "0x")
        try:
            env[m.group(1)] = eval(expr, {}, env)       # (our own source: plain sums)
        except Exception:
            pass
    return env


def db_after(label):
    m = re.search(rf"^{label}:[^\n]*\n\s*db ([^;\n]+)", SRC, re.M)
    return [int(v) & 255 for v in m.group(1).split(",")]


def grid(env):
    """RivalStart: the RIVAL macro's records (units ahead, skill, across, palette, backmarker)."""
    body = SRC[SRC.index("RivalStart:"):SRC.index("LinkRival:")]
    out = []
    for m in re.finditer(r"RIVAL\s+(-?\d+),\s*(-?\d+),\s*(-?\d+),\s*(-?\d+),\s*(-?\d+)", body):
        ahead, skill, across, pal, slow = (int(v) for v in m.groups())
        rec = [0, ahead & 255, ahead >> 8, skill & 255, 0, across & 255, across & 255,
               pal | env["RIVAL_OBP"], 0, 0, 0, 0, slow, 0, 0, 0]
        assert len(rec) == env["R_SIZE"]
        out += rec
    assert len(out) == env["R_SIZE"] * env["NUM_RIVALS"]
    return out


def gb_line(d):
    """A threshold in Game Boy ground lines as ours: a line is the rounded H / z on both, so
    "line d or nearer" there is a depth (16640 / (d - 1/2) or less), and ours is the line
    whose depth is nearest that."""
    z = GB_H / (d - 0.5)
    return min(range(2, D_END), key=lambda t: abs(H / (t - 0.5) - z))


def picture(env):
    """The numbers and tables of where a rival shows."""
    c = {}
    c["CAR_D"] = CAR_D
    c["CAR_Z"] = env["CAR_Z"]
    assert H / CAR_D == env["CAR_Z"]
    c["RIV_NEAR_Z"] = RIV_NEAR_Z
    c["RIV_D_MIN"] = gb_line(env["RIV_D_MIN"])          # 10 -> 8
    c["RIV_D_MAX"] = D_END - 1                          # (as there: it would hang over the bar)
    c["RIV_D24"] = gb_line(env["RIV_D16"])              # 68 -> 54: SH_RIV24 from this line down
    c["RIV_D18"] = gb_line(env["RIV_D12"])              # 48 -> 38
    c["RIV_D12"] = gb_line(env["RIV_D8"])               # 28 -> 22
    # A shape's bottom row of pixels against its ground line's first scanline.  The Game Boy's
    # cars (16, 12, 8, 4 px) reach 7, 6, 4 and 3 rows below their line's row (the sprite's y
    # and its art: tools/gen_data.py car.bin); the shapes are that art 1.5 times the size.
    for name, below in (("24", 7), ("18", 6), ("12", 4), ("6", 3)):
        c["RIV_Y" + name] = GROUND_Y - 2 * D_TOP + int(below * 1.5 + 0.5) - 1
    c["HERO_Y"] = c["RIV_Y24"] + 2 * CAR_D              # the player's car: on CAR_D
    # x: the Game Boy shows a car whose middle is at -7 .. 167 of its 160; here, times 1.6
    # about the middle of the screen.  As an edge is kept (x + 768):
    c["RIV_X_MIN"] = XO + int(math.ceil(128 + XS * (41 - 48 - 80)))     # -11
    c["RIV_X_END"] = XO + int(math.ceil(128 + XS * (216 - 48 - 80)))    # 269
    c["RIV_X_BASE"] = c["RIV_X_MIN"] - 1                # R_X = (x + 768 - this) / 2
    assert c["RIV_X_BASE"] % 2 == 0 and (c["RIV_X_END"] - 1 - c["RIV_X_BASE"]) // 2 < 256
    # An edge the Game Boy has is on its screen or within 47 px of it (x + 48 in a byte);
    # ours are 16 bits, and one as far off the screen as that is still used as it is:
    c["RIV_EDGE_M"] = int(os.environ.get("RIV_EDGE_M", str(int(47 * XS))))
    assert 1 <= c["RIV_EDGE_M"] <= 127
    t = {}
    t["DNear"] = [min(int(round(H / (RIV_NEAR_Z + i))), 255) for i in range(256)]
    t["DFar"] = [min(int(round(H / max(8 * i + 4, 1))), 255) for i in range(256)]
    t["RFrac"] = [min(max(int(round((i - 64 + RIV_HALF) * 256 / (2 * RIV_HALF))), 0), 255)
                  for i in range(128)] + [0] * 128
    t["RWidth"] = [min(int(round(2 * nesroad.ROAD_HALF * d / nesroad.PX)), 255) for d in range(D_END)]
    assert max(t["RWidth"]) < 255
    # (the view's own, not the screen's: as the Game Boy's cos.bin and rsin.bin)
    step, a_scale = nesroad.STEP_RAD, nesroad.A_SCALE
    t["RCos"] = [min(int(round(math.cos((i / 4.0 - 32) * step) * 256)), 255) for i in range(256)]
    t["RSin"] = [min(int(round(abs(math.sin((i / 4.0 - 32) * step)) * 128 / a_scale)), 255)
                 for i in range(256)]
    return c, t


LOGIC = ("NUM_RIVALS R_FRAC R_LO R_HI R_SKILL R_STUN R_A R_AIM R_PAL R_PACE R_D R_X R_LAPS R_SLOW "
         "R_HOP R_TURN R_FLAG RF_REMOTE RF_PARKED PARK_HI R_SIZE LEVELS LEAN_AT LEAN_SHOWN "
         "HERO_LEAN HOP_TIME GAP_UP GAP_OVER MAX_SHOWN NSEG CATCH_UP CATCH_UP_FAR STUN_TIME "
         "HIT_LEN HIT_W SHOVE LANE_GAP LANE_MAX KNOCK_COST RAIL_COST RIVAL_OBP").split()


def table(name, values, note=""):
    out = [f"{name}:" + (f"    ; {note}" if note else "")]
    for i in range(0, len(values), 16):
        out.append("    .byte " + ", ".join(str(v) for v in values[i:i + 16]))
    return out


def main():
    env = defs()
    consts, tabs = picture(env)
    out = ["; generated by tools/gen_rivals.py: do not edit",
           "; --- the game's own numbers (fsub2/src/rivals.asm, the original Game Boy's build)"]
    for k in LOGIC:
        out.append(f"{k} = {env[k]}")
    assert env["GAP_UP"] < 0 and env["HOP_TIME"] + 1 == len(db_after("HopArc"))
    out.append("; --- the picture's (see tools/gen_rivals.py)")
    for k, v in consts.items():
        out.append(f"{k} = {v}")
    out += table("RivalStart", grid(env), "the grid: R_SIZE bytes a rival")
    out += table("LevelPace", db_after("LevelPace"), "added to every rival's pace, by wLevel")
    assert len(db_after("LevelPace")) == env["LEVELS"]
    out += table("HopArc", db_after("HopArc"), "a flight's height by frames left")
    out += table("DNear", tabs["DNear"], "the ground line of depth RIV_NEAR_Z + i")
    out += table("DFar", tabs["DFar"], "... of depth 8 i + 4")
    out += table("RFrac", tabs["RFrac"], "how far across the road, of 256, by wA's units + 64")
    out += table("RWidth", tabs["RWidth"], "a straight road's width on line d")
    out += table("RCos", tabs["RCos"], "cos * 256 of a heading, index (steps + 32) * 4")
    out += table("RSin", tabs["RSin"], "|sin| * 208 of it")
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "build", "rival_tabs.inc")
    with open(path, "w") as f:
        f.write("\n".join(out) + "\n")
    print(f"gen_rivals: {path}: lines {consts['RIV_D_MIN']}..{consts['RIV_D_MAX'] - 1}, "
          f"sizes from {consts['RIV_D24']}/{consts['RIV_D18']}/{consts['RIV_D12']}")


if __name__ == "__main__":
    main()
