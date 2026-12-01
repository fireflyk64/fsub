"""Race fsub2 in PyBoy and check every frame's road (spans, SCX, SCY) against render_ref.py.
Hooks: at Finalize the spans are done (and the car's state is this frame's); after Render,
the SCX and SCY pages."""
import os, sys, pathlib
import numpy as np
from PIL import Image
HERE = pathlib.Path(__file__).resolve().parent.parent      # tools/
sys.path.insert(0, str(HERE / 'fsub_bot')); sys.path.insert(0, str(HERE))
from run import load_symbols
import render_ref as R
from pyboy import PyBoy
ROOT = pathlib.Path(os.environ.get('ROOT', str(HERE.parent)))   # (and BORDER, VANISH as it was built)
syms = load_symbols(ROOT / 'fzero.sym')
banks = {}
for line in open(ROOT / 'fzero.sym'):
    p = line.split()
    if len(p) == 2 and ':' in p[0]:
        banks[p[1]] = int(p[0].split(':')[0], 16)
track = int(sys.argv[1]) if len(sys.argv) > 1 else 0
frames = int(sys.argv[2]) if len(sys.argv) > 2 else 600
out = sys.argv[3] if len(sys.argv) > 3 else None
steer = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0
pb = PyBoy(str(ROOT / 'fzero.gb'), window='null', sound_emulated=False)
pb.set_emulation_speed(0)
m = pb.memory
rd = lambda n, o=0: m[syms[n] + o]
tables = R.load_tables(str(ROOT / 'build'))
st = dict(n=0, bad=0, ref=None, state=None)

def at_setup(_):
    if 'bends' not in st:
        return
    M = lambda o: m[syms['wRMom'] + o]
    st['setup'] = ((M(0) | M(1) << 8 | M(2) << 16) + R.PLAYER_Z * 256, M(4) | M(5) << 8, M(6) | M(7) << 8)

def at_finalize(_):
    if 'bends' not in st:
        return
    if 'setup' not in st:
        return
    s_car, x, fac = st['setup']
    sp, verts = R.spans(st['bends'], s_car, x, fac, rd('wRNV') - rd('wRRunOn'))
    st['ref'] = (sp, verts); st['state'] = (s_car, x, fac)
    st.setdefault('dump', []).append((s_car, x, fac, rd('wRNV'), rd('wRRunOn'), rd('wRCap'), rd('wRFar'), rd('wRPre')))
    got = [(m[0xCC00 + y], m[0xCD00 + y]) for y in range(R.TOP, R.BOTTOM + 1)]
    want = [(sp.L[y], sp.R[y]) for y in range(R.TOP, R.BOTTOM + 1)]
    st['spans_ok'] = got == want
    if got != want and st['bad'] < 3:
        print('spans differ: s', s_car / 256, 'x', x, 'facing', fac, 'asm nv', rd('wRNV'), 'py', len(verts), 'pre asm', rd('wRPre'), 'py', getattr(sp, 'pre', None))
        for y in range(R.TOP, R.BOTTOM + 1):
            if got[y - R.TOP] != want[y - R.TOP]:
                print('   line', y, 'asm L/R', got[y - R.TOP], 'py', want[y - R.TOP])

def at_rendered(_):
    if 'bends' not in st:
        return
    if st['ref'] is None:
        return
    st['n'] += 1
    regs = R.finalize(st['ref'][0], tables)
    built = rd('wRFinPage') if 'wRFinPage' in syms else rd('hBuiltScx')
    got = [(m[built * 256 + y], m[(built + 1) * 256 + y]) for y in range(R.TOP, R.BOTTOM + 1)]
    want = [regs[y] for y in range(R.TOP, R.BOTTOM + 1)]
    if got != want or not st['spans_ok']:
        st['bad'] += 1
        if st['bad'] <= 3 and got != want:
            print('regs differ at', st['state'])
            for y in range(R.TOP, R.BOTTOM + 1):
                if got[y - R.TOP] != want[y - R.TOP]:
                    print('   line', y, 'asm', got[y - R.TOP], 'py', want[y - R.TOP])
    st['ref'] = None

pb.hook_register(banks['Setup'], syms['Setup'], at_setup, None)
pb.hook_register(banks['RoadInit'], syms['RoadInit'], lambda _: None, None)
pb.hook_register(banks['Render.lines'], syms['Render.lines'], lambda _: at_finalize(_) if rd("wRLine") == R.TOP else None, None)
pb.hook_register(banks['Render.done'], syms['Render.done'], at_rendered, None)
pb.tick(120)
for name, value in (('hTrackNo', track), ('wCar', 0), ('hLevel', 0), ('hMode', 0)):
    m[syms[name]] = value
m[syms['wMenuDirty']] = 1
pb.tick(4); pb.button_press('start'); pb.tick(4); pb.button_release('start'); pb.tick(30)
st['bends'] = [rd('wTrackBend', i) for i in range(64)]
shots = []
for f in range(frames):
    keys = {'b'} if f > 60 else set()
    ph = f % 240
    if steer and 100 < ph < 100 + 30 * steer: keys.add('left')
    if steer and 180 < ph < 180 + 30 * steer: keys.add('right')
    for k in ('b', 'left', 'right'):
        (pb.button_press if k in keys else pb.button_release)(k)
    pb.tick()
    if out and f % 40 == 0:
        shots.append(np.array(pb.screen.ndarray)[:, :, :3].copy())
if os.environ.get('DUMP'):
    import json; json.dump({'bends': st['bends'], 'states': st.get('dump', [])}, open(os.environ['DUMP'], 'w'))
print('track', track, 'frames checked', st['n'], 'mismatched', st['bad'])
if out and shots:
    sheet = np.vstack([np.hstack(shots[i:i + 6]) for i in range(0, len(shots) - len(shots) % 6, 6)])
    Image.fromarray(sheet).save(out)
