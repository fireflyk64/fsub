"""Shared numbers and track geometry for fsub2 (cleanroom rewrite).

Units: 1 world unit; a lap is 64 chunks of 256 units.  Angles: 192 "steps" to a turn.
Screen: 160 wide; ground line d (1..) is d lines below the horizon and shows depth z = H/d.
A point u across / z ahead of the camera projects to x = 80 + 160*u/z = 80 + u*d/104.
"""
import json
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# the design assets: beside this directory, or in the repository's fsub2/
DESIGN = next((p for p in (os.path.join(os.path.dirname(ROOT), "design"),
                           os.path.join(os.path.dirname(ROOT), "fsub2", "design"))
               if os.path.isdir(p)), None)
BUILD = os.path.join(ROOT, "build")

H = 16640.0             # d = H / z
ROAD_HALF = 84.0
CAR_D = 80              # the car sits on ground line 80 ...
CAR_Z = H / CAR_D       # ... 208 units ahead of the camera
D_TOP = 8               # first ground line on screen (d below 8 is behind the far city band)
D_END = 88              # one past the last ground line (lines 8..87, 80 of them)
HORIZON_Y = 48          # screen line of d = 0
LAP = 16384
CHUNK = 256

S_STEP = 16             # a road picture every S_STEP units along the lap
N_S = LAP // S_STEP
CELLS = 29              # heading cells, 2 steps (3.75 degrees) apart, centred on 0
                        # (the cone is 26 steps; a bend adds up to 3 inside one picture step)
CELL_STEPS = 2
SUBS = 16               # sub-rotations inside a cell
THETA_MAX = 26          # steps: the cone, 48.75 degrees
STEP_RAD = 2 * math.pi / 192

X9_OFF = 160            # stored vertex x9 = x + 160, 0..511
XO_OFF = 560            # run-time 16-bit x: xo = x + 560; x in -48..207 <=> high byte 2
XB_OFF = 48             # span bytes: xb = clamp(x + 48, 0, 255)
A_SCALE = 64.0 / 104.0  # lateral offset is kept in units of 104/64 world units: shift = a*d/64 px


def load_tracks():
    with open(os.path.join(DESIGN, "data", "tracks.json")) as f:
        return json.load(f)["tracks"]


def chunk_levels(track):
    """Signed bend level per chunk: +16 turns the road 90 degrees right over the chunk."""
    out = []
    for b in track["bend_per_chunk"]:
        b &= 127                      # +128 'special tight' is the same geometry here
        out.append(b - 32)
    return out


class Course:
    """The centre line, unrolled over three laps so any window is locally exact."""

    FINE = 4                          # units between samples

    def __init__(self, track):
        self.levels = chunk_levels(track)
        n1 = LAP // self.FINE
        n = 3 * n1 + 1
        self.n1 = n1
        x = np.zeros(n)
        y = np.zeros(n)
        h = np.zeros(n)
        cx = cy = ch = 0.0
        for i in range(n):
            x[i], y[i], h[i] = cx, cy, ch
            s = i * self.FINE
            lv = self.levels[(s // CHUNK) % 64]
            dh = lv * (math.pi / 32) * self.FINE / CHUNK
            if dh == 0:
                cx += math.sin(ch) * self.FINE
                cy += math.cos(ch) * self.FINE
            else:                      # exact arc
                r = self.FINE / dh
                cx += r * (math.cos(ch) - math.cos(ch + dh))
                cy += r * (math.sin(ch + dh) - math.sin(ch))
                ch += dh
        self.x, self.y, self.h = x, y, h
        self.lx = x - ROAD_HALF * np.cos(h)
        self.ly = y + ROAD_HALF * np.sin(h)
        self.rx = x + ROAD_HALF * np.cos(h)
        self.ry = y - ROAD_HALF * np.sin(h)

    def index(self, s):
        """Sample index at or just before lap distance s, in the middle lap."""
        return self.n1 + int(math.floor(s)) // self.FINE

    def pose(self, s):
        """(x, y, heading) of the centre line at any lap distance s."""
        i = self.index(s)
        ds = s - (i - self.n1) * self.FINE
        lv = self.levels[(int(math.floor(s)) // CHUNK) % 64]
        h = self.h[i] + lv * (math.pi / 32) * ds / CHUNK
        hm = 0.5 * (self.h[i] + h)
        return self.x[i] + ds * math.sin(hm), self.y[i] + ds * math.cos(hm), h
