# Does sliding a finished picture's lines stand in for redrawing it after a small turn / sideways move?
import sys, random
sys.path.insert(0, '/home/sandbox/dev/fsub/tools/fsub_bot'); sys.path.insert(0, '/home/sandbox/dev/fsub2/tools')
from run import load_symbols
import render_ref as R
from pyboy import PyBoy
syms = load_symbols('/home/sandbox/dev/fsub2/fzero.sym')
pb = PyBoy('/home/sandbox/dev/fsub2/fzero.gb', window='null', sound_emulated=False); pb.set_emulation_speed(0); m = pb.memory
pb.tick(120)
for n, v in (('hTrackNo', int(sys.argv[1])), ('wCar', 0), ('hLevel', 0), ('hMode', 0)): m[syms[n]] = v
m[syms['wMenuDirty']] = 1
pb.tick(4); pb.button_press('start'); pb.tick(4); pb.button_release('start'); pb.tick(30)
bends = [m[syms['wTrackBend'] + i] for i in range(64)]
random.seed(1)
def edges(s, x, f):
    sp, _ = R.spans(bends, s, x & 0xFFFF, f & 0xFFFF)
    return sp
def shift(y, df, dx, sf, sx):
    d = y - 39
    A = sf * df * 5.236 / 256
    return A * (1 - d / 95.0) + sx * (dx / 256.0) * d / 104.0
res = {}
for trial in range(400):
    s = random.randrange(0, 60 * 256 * 256) + 175 * 256
    x = random.randrange(-40 * 256, 40 * 256); f = random.randrange(-12 * 256, 12 * 256)
    df = random.choice([-512, -256, 256, 512]) if trial % 2 == 0 else 0
    dx = random.choice([-768, -384, 384, 768]) if trial % 2 == 1 else 0
    a, b = edges(s, x, f), edges(s, x + dx, f + df)
    for key, (sf, sx) in {'none': (0, 0), '++': (1, 1), '+-': (1, -1), '-+': (-1, 1), '--': (-1, -1)}.items():
        tot = n = 0
        for y in range(48, 136):
            for A_, B_ in ((a.L[y], b.L[y]), (a.R[y], b.R[y])):
                if 0 < A_ < 160 and 0 < B_ < 160:
                    tot += abs(B_ - (A_ - shift(y, df, dx, sf, sx))); n += 1
        if n:
            k = (key, 'turn' if df else 'side'); r = res.setdefault(k, [0, 0]); r[0] += tot; r[1] += n
for k, (t, n) in sorted(res.items()): print(k, 'mean edge error, pixels: %.2f' % (t / n))
