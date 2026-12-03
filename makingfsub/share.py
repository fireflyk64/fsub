"""The page's share image (og:image): the Miyoo Mini photo's game screen, cropped to just show the
top of the blue button, with FSUB and F-ZERO ON GAMEBOY in the game's own menu font (plus a Z,
which the font lacks).  usage: python3 share.py  ->  img/share.jpg (1280 x 720)
"""
import os
import sys
import numpy as np
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'img', 'splash.jpg')
OUT = os.path.join(HERE, 'img', 'share.jpg')
FONT = os.path.join(HERE, '..', 'fsub2', 'design', 'art', 'menu_font.png')
f = np.array(Image.open(FONT).convert('L'))[::4, ::4] < 128
ROWS = [' ABCDEFGHIKLM', 'NOPRSTUVWXY>-']
Z = ['.#####..', '.....#..', '....#...', '...#....', '..#.....', '.#......', '.#####..', '........']


def glyph(c):
    if c == 'Z':
        return np.array([[ch == '#' for ch in r] for r in Z])
    for r, row in enumerate(ROWS):
        if c in row:
            k = row.index(c)
            return f[r * 8:(r + 1) * 8, k * 8:(k + 1) * 8]
    raise KeyError(c)


def text(im, s, x, y, scale, col, shadow=None):
    dr = ImageDraw.Draw(im)
    for n, c in enumerate(s):
        g = glyph(c)
        for gy, gx in zip(*np.nonzero(g)):
            for (dx, dy, cc) in ([(scale // 2, scale // 2, shadow)] if shadow else []) + [(0, 0, col)]:
                px, py = x + (n * 8 + gx) * scale + dx, y + gy * scale + dy
                dr.rectangle((px, py, px + scale - 1, py + scale - 1), fill=cc)
    return 8 * scale * len(s) - scale       # (the last column of a glyph is blank)


W, H = 1280, 720
BG = (20, 22, 26)
YEL = (255, 204, 34)
src = Image.open(SRC).convert('RGB')
x0, y0, x1, y1 = [int(v) for v in sys.argv[1:5]] if len(sys.argv) > 4 else (18, 34, 622, 582)
photo = src.crop((x0, y0, x1, y1))
k = H / photo.height
photo = photo.resize((round(photo.width * k), H), Image.LANCZOS)
im = Image.new('RGB', (W, H), BG)
px = W - photo.width
im.paste(photo, (px, 0))
col_w = px                                     # the text column
s1 = 13
w1 = 8 * s1 * 4 - s1
text(im, 'FSUB', (col_w - w1) // 2, 222, s1, YEL)
s2 = 5
for n, line in enumerate(('F-ZERO', 'ON GAMEBOY')):
    w = 8 * s2 * len(line) - s2
    text(im, line, (col_w - w) // 2, 392 + n * 70, s2, YEL)
im.save(OUT, quality=88, optimize=True, progressive=True)
print('photo', photo.size, 'text column', col_w)
