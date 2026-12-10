#!/usr/bin/env python3
"""design/data/tracks.json's tracks, written again from tools/minimap/gen_tracks.py (where the
courses are laid out, and which the course map is drawn from), so that the two stay in step.
The first four tracks' names are the design's; a later one has its own (name=).

usage: sync_tracks.py           (rewrites design/data/tracks.json)
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "minimap"))
import gen_tracks as g  # noqa: E402

PATH = os.path.join(HERE, "..", "design", "data", "tracks.json")
NAMES = ["NEO CITY", "BLUE DEEP", "GOLD WIND", "OLD PORT"]
SKYLINES = {g.FUTURE: "future", g.OLDTOWN: "oldtown", g.OCEAN: "ocean", g.PLAINS: "plains", g.RINGS: "rings"}


def entry(i, t):
    blob = g.block(t)
    bends = g.course(t["course"])
    return {
        "name": t.get("name") or NAMES[i],
        "skyline": SKYLINES[t["skyline"]],
        "palette_set": t["palset"],
        "course_sections": [list(s) for s in t["course"]],
        "bend_per_chunk": bends,
        "pace_per_chunk": g.paces(bends),
        "thing_announced_per_chunk": list(blob[192:256]),
        "scenery_per_chunk": g.spread(t["scenes"], "scenes"),
        "wind_per_chunk": g.spread(t["wind"], "wind"),
        "tunnel_exit_chunk": t["exit"],
        "tunnel_skips_chunks": t["skip"],
        "things": {str(k): v for k, v in t["things"].items()},
        "painted_bands": [list(b) for b in t["bands"]],
        **({"ice_per_chunk": [int(any(a <= c < a + n for a, n in t["ice"])) for c in range(64)]} if t.get("ice") else {}),
    }


def main():
    with open(PATH) as f:
        doc = json.load(f)
    doc["tracks"] = [entry(i, t) for i, t in enumerate(g.TRACKS)]
    codes = doc["notes"]["thing_codes"]
    for name in ("JUMP_M", "GAP_PAD"):
        codes[name] = getattr(g, name)
    for name in ("ICE_L", "ICE_R", "ICE_M"):
        codes.pop(name, None)
    doc["notes"]["thing_codes"] = dict(sorted(codes.items()))
    with open(PATH, "w") as f:
        json.dump(doc, f, indent=1)
    print(f"sync_tracks: {len(doc['tracks'])} tracks")


if __name__ == "__main__":
    main()
