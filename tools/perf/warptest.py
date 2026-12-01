"""In the game: is the picture, slid by LateTurn, nearer the true picture of the car as it now is?"""
import sys, pathlib
sys.path.insert(0, '/home/sandbox/dev/fsub/tools/fsub_bot'); sys.path.insert(0, '/home/sandbox/dev/fsub2/tools')
from run import load_symbols
import render_ref as R
from pyboy import PyBoy
ROOT = pathlib.Path('/home/sandbox/dev/fsub2')
syms = load_symbols(ROOT / 'fzero.sym'); banks = {}
for line in open(ROOT / 'fzero.sym'):
    p = line.split()
    if len(p) == 2 and ':' in p[0]: banks[p[1]] = int(p[0].split(':')[0], 16)
track = int(sys.argv[1]); frames = int(sys.argv[2])
pb = PyBoy(str(ROOT / 'fzero.gb'), window='null', sound_emulated=False); pb.set_emulation_speed(0); m = pb.memory
tables = R.load_tables(str(ROOT / 'build'))
w = lambda n, o=0: m[syms[n] + o] | m[syms[n] + o + 1] << 8
st = {'n': 0, 'before': 0.0, 'after': 0.0, 'lines': 0, 'moved': 0}
def page(): return [(m[m[syms['hBuiltScx']] * 256 + y], m[(m[syms['hBuiltScx']] + 1) * 256 + y]) for y in range(48, 136)]
def at_turn(_):
    if 'bends' in st: st['pre'] = page()
def at_rivals(_):
    if 'pre' not in st: return
    post = page(); pre = st.pop('pre')
    s = (m[syms['wRShowPos']] | m[syms['wRShowPos'] + 1] << 8 | m[syms['wRShowPos'] + 2] << 16) + R.PLAYER_Z * 256
    if w('hX') == w('wRShowX') and w('wFacing') == w('wRShowFacing'):
        assert pre == post; return
    sp, _v = R.spans(st['bends'], s, w('hX'), w('wFacing'))
    true = R.finalize(sp, tables)
    d = lambda a, b: abs(((a - b + 128) & 255) - 128)
    for i, y in enumerate(range(48, 136)):
        if true[y][1] == pre[i][1] and 0 < sp.L[y] <= sp.R[y] < 160:      # the same line of the picture, its road all on screen
            st['before'] += d(true[y][0], pre[i][0]); st['after'] += d(true[y][0], post[i][0]); st['lines'] += 1
    st['moved'] += 1
    if st['moved'] % 25 == 0:
        sg = lambda a, b: ((a - b + 128) & 255) - 128
        s16 = lambda v: ((v ^ 0x8000) - 0x8000)
        rows = [(y, sg(true[y][0], pre[i][0]), sg(post[i][0], pre[i][0])) for i, y in enumerate(range(48, 136)) if true[y][1] == pre[i][1] and 0 < sp.L[y] <= sp.R[y] < 160]
        print('dfacing', s16(w('wFacing') - w('wRShowFacing') & 0xFFFF), 'dx', s16(w('hX') - w('wRShowX') & 0xFFFF), 'frame', m[syms['hFrame']], 'line: needed, applied', rows[::12])
pb.hook_register(0, syms['LateTurn'], at_turn, None)
pb.hook_register(banks['DrawRivals'], syms['DrawRivals'], at_rivals, None)
pb.tick(120)
for name, value in (('hTrackNo', track), ('wCar', 0), ('hLevel', 0), ('hMode', 0)): m[syms[name]] = value
m[syms['wMenuDirty']] = 1
pb.tick(4); pb.button_press('start'); pb.tick(4); pb.button_release('start'); pb.tick(30)
st['bends'] = [m[syms['wTrackBend'] + i] for i in range(64)]
for f in range(frames):
    keys = {'b'} if f > 60 else set(); ph = f % 120
    if 40 < ph < 70: keys.add('left')
    if 90 < ph < 118: keys.add('right')
    for k in ('b', 'left', 'right'): (pb.button_press if k in keys else pb.button_release)(k)
    pb.tick()
print('track', track, 'pictures shown while turning or moving across:', st['moved'], '| mean SCX error against the true picture, pixels: as drawn %.2f, slid %.2f' % (st['before'] / max(1, st['lines']), st['after'] / max(1, st['lines'])))
