"""The web page's emulator against the native Mesen the port is tested on: the same ROM and
the same presses (a start, the gas, both ways of steering, a boost, the second controller's
gas) through native Mesen (tools/nesrun.py) and through web/mesen.wasm (same.mjs, in node);
the pictures must be the same bytes every 50th frame.

    python3 tools/mesenweb/same.py [rom ...]     (default: build/fsub.nes build/solo/fsub.nes)
"""
import hashlib, json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
NES = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(NES, "tools"))
from nesrun import Nes

FRAMES = 1500

def pads(f):
    """controller 1, controller 2 (RETRO_DEVICE_ID_JOYPAD bits: B 0, Start 3, Up 4, Left 6, Right 7)"""
    p1 = p2 = 0
    if 200 <= f < 206: p1 |= 1 << 3
    if f >= 260: p1 |= 1
    if 400 <= f < 460: p1 |= 1 << 6
    if 700 <= f < 760: p1 |= 1 << 7
    if 900 <= f < 905: p1 |= 1 << 4
    if f >= 300: p2 |= 1
    return p1, p2

def native(rom):
    """(in a process of its own: one Mesen core per process, tools/nesrun.py)"""
    r = subprocess.run([sys.executable, os.path.abspath(__file__), "--native", rom], capture_output=True, text=True, check=True)
    return r.stdout.split()

def native_here(rom):
    n = Nes(rom)
    out = []
    for f in range(FRAMES):
        n.pad, n.pad2 = pads(f)
        n.run()
        if f % 50 == 49:
            out.append(hashlib.md5(n.frame.tobytes()).hexdigest())
    return out

def web(rom):
    script = json.dumps([pads(f) for f in range(FRAMES)])
    r = subprocess.run(["node", os.path.join(HERE, "same.mjs"), os.path.join(NES, "web"), rom],
                       input=script, capture_output=True, text=True, check=True)
    return r.stdout.split()

if sys.argv[1:2] == ["--native"]:
    print("\n".join(native_here(sys.argv[2])))
    sys.exit(0)
bad = 0
for rom in sys.argv[1:] or [os.path.join(NES, "build/fsub.nes"), os.path.join(NES, "build/solo/fsub.nes")]:
    a, b = native(rom), web(rom)
    same = sum(x == y for x, y in zip(a, b))
    ok = same == len(a) == len(b)
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {os.path.relpath(rom, NES)}: {same} of {len(a)} pictures the same")
sys.exit(1 if bad else 0)
