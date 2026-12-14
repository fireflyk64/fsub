"""Read a trace of the Game Boy game (gbtrace.cjs): any of its variables at any frame, and
the trace cut into pictures (the game's steps come two, sometimes three, to a picture).

    t = Trace("build/auto.trace")
    t.get(f, "wSpeed", 2)        -> the two bytes of wSpeed after frame f, as an int (little endian)
    t.bytes(f, "wRivals", 112)   -> bytes
    for p in t.pictures(): p.f (the frame it was finished in), p.steps (the game's steps made
        for it: hStepsN), p.keys / p.new (hKeys, hNewKeys as its first step saw them)
"""
import json
import os
import re

REC = 1 + 128 + 8192


class Picture:
    def __init__(self, f, steps, keys, new):
        self.f, self.steps, self.keys, self.new = f, steps, keys, new

    def __repr__(self):
        return f"Picture(f={self.f}, steps={self.steps}, keys={self.keys:#04x}, new={self.new:#04x})"


class Trace:
    def __init__(self, path, gbdir=None):
        with open(path, "rb") as f:
            self.info = json.loads(f.readline())
            self.data = f.read()
        self.frames = len(self.data) // REC
        symfile = os.path.join(os.path.dirname(self.info["rom"]), "fsub2.sym") if gbdir is None \
            else os.path.join(gbdir, "build", "dmg", "fsub2.sym")
        self.sym = {}
        for line in open(symfile):
            m = re.match(r"^([0-9a-f]+):([0-9a-f]+) (\S+)", line, re.I)
            if m:
                self.sym[m.group(3)] = int(m.group(2), 16)

    def keys(self, f):
        """The keys held during frame f (bits as the Game Boy's hKeys)."""
        return self.data[f * REC]

    def bytes(self, f, name, n=1, off=0):
        a = (self.sym[name] if isinstance(name, str) else name) + off
        base = f * REC + (1 + a - 0xFF80 if a >= 0xFF80 else 129 + a - 0xC000)
        return self.data[base:base + n]

    def get(self, f, name, n=1, off=0):
        return int.from_bytes(self.bytes(f, name, n, off), "little")

    def pictures(self):
        """The pictures finished during the trace (hFrame counts them)."""
        out = []
        last = self.get(0, "hFrame")
        prev_keys = self.get(0, "hKeys")
        for f in range(1, self.frames):
            n = self.get(f, "hFrame")
            if n != last:
                last = n
                keys = self.get(f, "hKeys")
                out.append(Picture(f, self.get(f, "hStepsN"), keys, keys & ~prev_keys & 255))
                prev_keys = keys
        return out
