"""Figures for the F-Sub 2 part of the write-up, drawn from captures of the running ROM.

    ./make.sh             builds the captures (into ../cap2/) and draws everything
    python3 figs.py scan  redraws one figure from the captures already there

The frames each figure uses are named in its function (build P of fsub2fresh, commit 92a0bca);
a different build drives differently, so the picks may need to change.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
import f2lib                                    # noqa: E402
from f2lib import FIRST, LAST, GROUND, common, gen_data, road   # noqa: E402

OUT = os.path.join(HERE, '..', 'img') + '/'
BG = (20, 22, 26)
PANEL = (30, 33, 39)
INK = (230, 232, 236)
QUIET = (150, 158, 170)
FAINT = (70, 76, 86)
ORANGE = (255, 166, 48)
CYAN = (64, 208, 255)
PINK = (255, 95, 162)
GREEN = (125, 220, 111)
FALSE = np.array([[27, 42, 65], [141, 153, 174], [46, 196, 182], [255, 159, 28]], dtype=np.uint8)


def font(size, bold=False, mono=False):
    if mono:
        return ImageFont.truetype('/usr/share/fonts/truetype/noto/NotoSansMono-%s.ttf' % ('Bold' if bold else 'Regular'), size)
    return ImageFont.truetype('/usr/share/fonts/opentype/inter/Inter-%s.otf' % ('SemiBold' if bold else 'Regular'), size)


def label(dr, xy, s, size=20, fill=INK, bold=False, mono=False, anchor='la'):
    dr.text(xy, s, font=font(size, bold, mono), fill=fill, anchor=anchor)


def up(rgb, s):
    im = Image.fromarray(np.ascontiguousarray(rgb).astype(np.uint8), 'RGB')
    return im.resize((im.width * s, im.height * s), Image.NEAREST)


def dim(rgb, k=0.30):
    return (rgb.astype(np.float32) * k + np.array(BG, dtype=np.float32) * (1 - k * 1.2)).clip(0, 255).astype(np.uint8)


RUN = {}


def run(name):
    if name not in RUN:
        RUN[name] = f2lib.Run(os.path.join(HERE, '..', 'cap2', name))
    return RUN[name]


def shown(r, f):
    """The line records and palette state the screen of frame f was drawn from."""
    st = r.st[f - 1]
    return r.lines(f - 1, 'buf'), f2lib.line_palettes(st, 'buf'), st


def save_gif(frames, path, ms):
    """frames: PIL images; ms: one duration or a list."""
    pal = frames[0].convert('P', palette=Image.ADAPTIVE, colors=255)
    seq = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    seq[0].save(path, save_all=True, append_images=seq[1:], duration=ms, loop=0, optimize=True, disposal=1)
    print('%s: %d frames, %d KB' % (os.path.basename(path), len(frames), os.path.getsize(path) // 1024))


# ----------------------------------------------------------------------------------------
# The scan: one frame drawn line by line
SCAN_F = 1166                                   # Neo City: a left-hander runs off across the screen
S = 2


def map_panel(rows, scx, upto, cur, trail=()):
    """The ground picture (112 rows x 256) in false colour: dim, lit where the screen has read it."""
    rgb = FALSE[GROUND]
    lit = np.zeros(GROUND.shape, dtype=bool)
    for i in range(upto):
        if rows[i] < GROUND.shape[0]:
            lit[rows[i], (np.arange(160) + scx[i]) & 255] = True
    out = np.where(lit[:, :, None], rgb, dim(rgb))
    im = up(out, S)
    dr = ImageDraw.Draw(im)
    if cur is not None:
        y, x0 = rows[cur], scx[cur]
        for a, b in ([(x0, x0 + 159)] if x0 + 159 < 256 else [(x0, 255), (0, (x0 + 159) & 255)]):
            dr.rectangle((a * S - 2, y * S - 2, b * S + S + 1, y * S + S + 1), outline=ORANGE, width=2)
    return im


def scan_image(r, f, upto, lines, pals, cap=True):
    """upto: screen lines drawn so far (56..144)."""
    rec = lines
    scy = [v[1] for v in rec]
    scx = [v[2] for v in rec]
    flags = [v[0] for v in rec]
    rows = [(FIRST + i + scy[i]) & 255 for i in range(80)]
    g = max(0, min(upto - FIRST, 80))           # ground lines drawn
    cur = g - 1 if 0 < g and upto <= LAST else None
    W, H = 1124, 60 + 288 + 10
    im = Image.new('RGB', (W, H), BG)
    dr = ImageDraw.Draw(im)
    MX, MY = 0, 60 + 36
    im.paste(map_panel(rows, scx, g, cur), (MX, MY))
    label(dr, (MX, MY + 224 + 8), 'the ground picture in video memory: 112 rows, colour numbers', 16, QUIET)
    label(dr, (MX, MY - 26), 'row 0 (narrowest road)', 14, QUIET)
    label(dr, (MX + 512, MY - 26), 'map x 0 .. 255', 14, QUIET, anchor='ra')
    # the screen so far
    SX, SY = 600, 60
    scr = r.frame(f).copy()
    scr[upto:] = (34, 37, 43)
    im.paste(up(scr, S), (SX, SY))
    if upto < 144:
        dr.rectangle((SX, SY + upto * S, SX + 319, SY + upto * S + 1), fill=ORANGE)
    # where the current line came from
    if cur is not None:
        ly = FIRST + cur
        y0 = MY + rows[cur] * S + 1
        x0 = MX + 512 + 4
        y1 = SY + ly * S + 1
        dr.line((x0, y0, x0 + 30, y0, SX - 34, y1, SX - 4, y1), fill=ORANGE, width=2)
        dr.polygon(((SX - 4, y1), (SX - 11, y1 - 5), (SX - 11, y1 + 5)), fill=ORANGE)
    # per-line plots: the row each line shows, the slide, the palette
    PX = SX + 320 + 14
    cols = [('row', 0, 111, 68), ('SCX', 0, 255, 68)]
    x = PX
    for name, lo, hi, w in cols:
        label(dr, (x + w // 2, SY + FIRST * S - 8), name, 14, QUIET, anchor='md')
        dr.rectangle((x, SY + FIRST * S, x + w, SY + LAST * S - 1), fill=PANEL)
        for i in range(g):
            v = rows[i] if name == 'row' else scx[i]
            px = x + 2 + (v - lo) * (w - 6) / (hi - lo)
            col = ORANGE if i == cur else INK
            dr.rectangle((px, SY + (FIRST + i) * S, px + 2, SY + (FIRST + i) * S + S - 1), fill=col)
        x += w + 8
    label(dr, (x + 14, SY + FIRST * S - 8), 'palette', 14, QUIET, anchor='md')
    for i in range(g):
        y = SY + (FIRST + i) * S
        c2, c3 = pals[i][2], pals[i][3]
        dr.rectangle((x, y, x + 11, y + S - 1), fill=tuple(int(v) for v in c2))
        dr.rectangle((x + 12, y, x + 23, y + S - 1), fill=tuple(int(v) for v in c3))
        if flags[i]:
            dr.rectangle((x + 26, y, x + 29, y + S - 1), fill=GREEN)
    # read-out
    if cur is not None:
        ly = FIRST + cur
        label(dr, (0, 6), 'LY %3d' % ly, 24, INK, True, mono=True)
        label(dr, (120, 6), 'SCY %3d' % scy[cur], 24, CYAN, True, mono=True)
        label(dr, (262, 10), '-> row %3d' % rows[cur], 20, CYAN, mono=True)
        label(dr, (410, 6), 'SCX %3d' % scx[cur], 24, ORANGE, True, mono=True)
        if flags[cur]:
            label(dr, (560, 10), '+ palette', 20, GREEN, mono=True)
        label(dr, (W, 10), 't = %.2f ms' % (ly * 456 / 4194304 * 1000), 20, QUIET, mono=True, anchor='ra')
    elif upto <= FIRST:
        label(dr, (0, 8), 'Lines 0-55: course map and sky, from the other tilemap; one SCX each', 20, QUIET)
    else:
        label(dr, (0, 8), 'Lines 136-143: the status bar is the window; then VBlank', 20, QUIET)
    return im


def fig_scan():
    r = run('t0')
    lines, pals, st = shown(r, SCAN_F)
    seq = [scan_image(r, SCAN_F, FIRST, lines, pals)] * 1
    durs = [1600]
    for u in range(FIRST + 1, LAST + 1):
        seq.append(scan_image(r, SCAN_F, u, lines, pals))
        durs.append(90 if u < 70 else 60)
    seq.append(scan_image(r, SCAN_F, 144, lines, pals))
    durs.append(2600)
    save_gif(seq, OUT + 'f2-scan.gif', durs)
    for u, name in ((FIRST + 12, 'a'), (FIRST + 40, 'b'), (FIRST + 70, 'c')):
        scan_image(r, SCAN_F, u, lines, pals).save('/tmp/claude-1001/s/918499097804/scratchpad/scan_%s.png' % name)


# ----------------------------------------------------------------------------------------
def fig_ground():
    """The ground picture with the width of its road on chosen rows."""
    S3 = 3
    rgb = FALSE[GROUND]
    W = 256 * S3 + 420
    Hh = GROUND.shape[0] * S3
    im = Image.new('RGB', (W, Hh + 100), BG)
    dr = ImageDraw.Draw(im)
    label(dr, (0, 4), 'The ground picture: every row is the road at one depth, a different width', 22, INK, True)
    label(dr, (0, 36), 'colour numbers: 0 street   1 road   2 building set A   3 building set B', 16, QUIET)
    Y0 = 64
    im.paste(up(rgb, S3), (0, Y0))
    picks = [0, 15, 31, 47, 63, 79, 103]
    ys = []
    for m in picks:
        w = gen_data.ROW_W[m]
        z = common.H / (m + 1)
        ys.append((Y0 + m * S3 + 1, 'row %3d   %3d px wide   %5d units away' % (m, w, round(z))))
    ys.append((Y0 + 104 * S3 + 1, 'row 104   road from edge to edge'))
    ys.append((Y0 + 108 * S3 + 1, 'rows 105-111   ground with no road'))
    # spread the labels so they do not collide
    ly = []
    for y, t in ys:
        ly.append(max(y, (ly[-1] + 24) if ly else 0))
    for (y, t), y2 in zip(ys, ly):
        dr.line((256 * S3 + 4, y, 256 * S3 + 20, y, 256 * S3 + 34, y2, 256 * S3 + 40, y2), fill=QUIET, width=1)
        label(dr, (256 * S3 + 46, y2 - 9), t, 15, INK, mono=True)
    for m in picks:
        l = gen_data.row_left(m)
        y = Y0 + m * S3 + 1
        dr.line((l * S3, y, (256 - l) * S3, y), fill=ORANGE, width=2)
    im.save(OUT + 'f2-ground.png')
    print('f2-ground.png', im.size)


def fig_blinds():
    """Every ground line of one frame, with the whole row it borrows: the screen's 160 columns
    lit, the rest of the row dimmed either side."""
    r = run('t0')
    lines, pals, st = shown(r, SCAN_F)
    scy = [v[1] for v in lines]
    scx = [v[2] for v in lines]
    rows = [(FIRST + i + scy[i]) & 255 for i in range(80)]
    Sx, Sy = 2, 3
    BW = 256 * Sx
    W = BW + 24 + 190 + 24 + 160 * Sy
    Hh = 80 * Sy
    im = Image.new('RGB', (W, Hh + 150), BG)
    dr = ImageDraw.Draw(im)
    Y0 = 96
    label(dr, (0, 4), 'Each ground line shows a whole row of the picture, slid by SCX', 22, INK, True)
    label(dr, (0, 36), 'lit: the 160 pixels the screen shows; dim: the rest of that row (the map wraps at 256)', 16, QUIET)
    blind = np.zeros((80, 256, 3), dtype=np.uint8)
    for i in range(80):
        src = FALSE[GROUND[rows[i]]] if rows[i] < GROUND.shape[0] else np.zeros((256, 3), np.uint8)
        xs = (np.arange(-48, 208) + scx[i]) & 255
        rowc = src[xs]
        out = dim(rowc, 0.35)
        out[48:208] = rowc[48:208]
        blind[i] = out
    big = Image.fromarray(blind).resize((BW, Hh), Image.NEAREST)
    im.paste(big, (0, Y0))
    for x in (48 * Sx - 1, 208 * Sx):
        dr.line((x, Y0 - 6, x, Y0 + Hh + 4), fill=INK, width=1)
    label(dr, (48 * Sx, Y0 + Hh + 8), 'screen x 0', 14, QUIET)
    label(dr, (208 * Sx, Y0 + Hh + 8), '159', 14, QUIET, anchor='ra')
    # the row each line borrows
    PX = BW + 24
    PW = 190
    dr.rectangle((PX, Y0, PX + PW, Y0 + Hh - 1), fill=PANEL)
    for m in (0, 26, 52, 78, 104):
        x = PX + 6 + m * (PW - 12) / 111
        dr.line((x, Y0, x, Y0 + Hh - 1), fill=(44, 48, 56))
        label(dr, (x, Y0 + Hh + 8), str(m), 14, QUIET, anchor='ma')
    label(dr, (PX + PW // 2, Y0 - 10), 'row shown (SCY + LY)', 15, CYAN, anchor='md')
    prev = None
    for i in range(80):
        x = PX + 6 + rows[i] * (PW - 12) / 111
        y = Y0 + i * Sy + Sy // 2
        if prev:
            dr.line((prev[0], prev[1], x, y), fill=CYAN, width=2)
        prev = (x, y)
    label(dr, (PX + PW // 2, Y0 + Hh + 30), 'narrow road  <-  row  ->  wide road', 14, QUIET, anchor='ma')
    # the screen, same scale
    SX = PX + PW + 24
    scr = r.frame(SCAN_F)[FIRST:LAST]
    im.paste(up(scr, Sy), (SX, Y0))
    label(dr, (SX + 80 * Sy, Y0 - 10), 'the screen, lines 56-135', 15, QUIET, anchor='md')
    for i in range(0, 80, 8):
        label(dr, (SX + 160 * Sy + 4, Y0 + i * Sy - 6), str(FIRST + i), 12, FAINT)
    im.save(OUT + 'f2-blinds.png')
    print('f2-blinds.png', im.size, 'rows', rows[:12], '...', rows[-6:])


def render_numbers(lines):
    nums, rows = f2lib.ground_numbers(lines)
    return nums


WHATIF = (794, 4)                               # Neo City, a picture 37.5 degrees left of the road:
                                                # the far road runs off across the screen


def ref_picture(track, si, cell, sub=0, k=0, ti=0):
    """Spans and line records of one stored picture, by the reference renderer (bit-exact
    with the ROM), and the road's true edges for the same pose."""
    import pickle
    import roadgen
    pics = pickle.load(open(os.path.join(f2lib.TOOLS, '..', 'build', 'road%d_40.pkl' % track), 'rb'))[1]
    Lf, Rf = road.render_spans(pics[si][cell], sub, k, ti)
    recs = [(0,) + v for v in gen_data.finalize(Lf, Rf)]
    course = common.Course(common.load_tracks()[track])
    th = (cell - common.CELLS // 2) * common.CELL_STEPS * common.STEP_RAD
    el, er = roadgen.exact_bytes(course, si * common.S_STEP, th, 0.0)
    return Lf[common.D_TOP:common.D_END], Rf[common.D_TOP:common.D_END], recs, el, er, pics[si][cell]


def fig_whatif():
    """One picture drawn with SCX alone (each line shows its own depth's row, slid to the road)
    and with SCY and SCX; the true edges of the road drawn over both."""
    L, R, lines, el, er, _pic = ref_picture(0, *WHATIF)
    alt = []
    for i in range(80):
        d = common.D_TOP + i
        m = d - 1                                   # its own depth's row
        l, rr = L[i], R[i]
        rl, rr_ = gen_data.row_left(m), 256 - gen_data.row_left(m)   # the row's road, map x
        if l <= 48 and rr >= 208:                   # road edge to edge: the row is too narrow
            scx = 48
        elif rr <= 48 or l >= 208 or rr <= l:       # no road on this line: slide it off
            scx = lines[i][2] if d < gen_data.NONE_FROM else (rr_ + 4) & 255
        elif l <= 48:                               # off the left: line up the right edges
            scx = rr_ - (rr - 48)
        elif rr >= 208:                             # off the right: line up the left edges
            scx = rl - (l - 48)
        else:                                       # centre the row's road on the span
            scx = int(round(128 - ((l + rr) / 2 - 48)))
        alt.append((0, (m - FIRST - i) & 255, scx & 255))
    panels = [(render_numbers(alt), 'SCX only: each line keeps its own row', 'the far road cannot be wider than its row'),
              (render_numbers(lines), 'SCY and SCX: each line picks its row', 'what F-Sub draws')]
    Sc = 3
    PW = 160 * Sc
    W = 2 * PW + 30
    im = Image.new('RGB', (W, 80 * Sc + 104), BG)
    dr = ImageDraw.Draw(im)
    for k, (nums, title, sub) in enumerate(panels):
        x0 = k * (PW + 30)
        label(dr, (x0, 4), title, 20, INK, True)
        label(dr, (x0, 32), sub, 16, QUIET)
        im.paste(up(FALSE[nums], Sc), (x0, 64))
        for i in range(80):
            y = 64 + i * Sc + 1
            for v in (el[i], er[i]):
                if 48 <= v < 208:
                    x = x0 + (v - 48) * Sc
                    dr.rectangle((x - 1, y - 1, x + 1, y + 1), fill=PINK)
    label(dr, (0, 64 + 80 * Sc + 12), 'pink: the road\'s true edges on each line, from the course geometry', 16, PINK)
    im.save(OUT + 'f2-whatif.png')
    print('f2-whatif.png', im.size)


# ----------------------------------------------------------------------------------------
# From a stored picture to this frame's road
PIPE_F = 2081                                   # state with a long forward move, the turn at
                                                # the edge of its cell and a big slide
LCOL, RCOL = CYAN, ORANGE


def stored_picture(st, track=0):
    import pickle
    pics = pickle.load(open(os.path.join(f2lib.TOOLS, '..', 'build', 'road%d_40.pkl' % track), 'rb'))[1]
    si = (st['s'] >> 8) // common.S_STEP
    return si, pics[si][st['cell']]


def chains(pic):
    """The picture's two chains: lists of runs, each a list of (dm, x9) vertices."""
    items = road.chain_items(pic)
    out, cur, run_ = [], [], []
    for it in items:
        if isinstance(it, tuple):
            run_.append(it[1:])
            continue
        if run_:
            cur.append(run_)
            run_ = []
        if it == road.END:
            out.append(cur)
            cur = []
    return out, items


def stage_points(dm, x9, stage, ti, j, shear, neg):
    """(line, x) of a stored vertex after 0 stored, 1 forward, 2 turn, 3 slide."""
    idx = x9 >> 1
    y = 4 * (dm + common.D_TOP)
    x = x9 - common.X9_OFF
    if stage >= 1:
        y = int(road.FWDY[ti][dm])
        x += int(road.CORR[road.GIDX[ti][dm]][idx]) - road.S_BIAS
    if stage >= 2:
        c = int(road.ROTC[j >> 1][idx])
        y = y - int(road.ADJM[-c][dm]) if c < 0 else y + int(road.ADJM[c][dm])
        x += int(road.ROTD[j][idx]) - road.S_BIAS
    if stage >= 3:
        x = x + shear[y >> 2] if neg else x - shear[y >> 2]
    return y / 4.0, x


XL, XR = -64, 224                               # what the panels show of x


def road_panel(Sc, title, sub, pic, stage, ti, j, k, spans=None, recs=None, ghost=None, numbers=False):
    shear, neg = road.shear_table(k)
    W = (XR - XL) * Sc
    Hh = (common.D_END - common.D_TOP) * Sc
    im = Image.new('RGB', (W, Hh + 66), BG)
    dr = ImageDraw.Draw(im)
    label(dr, (0, 2), title, 18, INK, True)
    label(dr, (0, 28), sub, 14, QUIET)
    Y0 = 60 - common.D_TOP * Sc                 # (line d is drawn at Y0 + d * Sc)
    ox = -XL * Sc
    if recs is not None:
        nums = render_numbers(recs)
        im.paste(up(FALSE[nums], Sc), (ox, Y0 + common.D_TOP * Sc))
    dr.rectangle((ox, Y0 + common.D_TOP * Sc, ox + 160 * Sc - 1, Y0 + common.D_END * Sc - 1), outline=FAINT)
    if spans is not None:
        L, R = spans
        for d in range(common.D_TOP, common.D_END):
            l, r_ = L[d] - 48, R[d] - 48
            if r_ > l:
                dr.rectangle((ox + l * Sc, Y0 + d * Sc, ox + r_ * Sc - 1, Y0 + d * Sc + Sc - 1), fill=(96, 104, 118))
    chs, _items = chains(pic)
    pts_all = []
    for side, runs in enumerate(chs):
        col = LCOL if side == 0 else RCOL
        for run_ in runs:
            pts = [stage_points(dm, x9, stage, ti, j, shear, neg) for dm, x9 in run_]
            if ghost is not None:
                gp = [stage_points(dm, x9, ghost, ti, j, shear, neg) for dm, x9 in run_]
                for (ya, xa), (yb, xb) in zip(gp, pts):
                    dr.line((ox + xa * Sc, Y0 + ya * Sc, ox + xb * Sc, Y0 + yb * Sc), fill=FAINT, width=1)
                for y, x in gp:
                    dr.ellipse((ox + x * Sc - 2, Y0 + y * Sc - 2, ox + x * Sc + 2, Y0 + y * Sc + 2), outline=FAINT)
            xy = [(ox + x * Sc, Y0 + y * Sc) for y, x in pts]
            if recs is not None:
                continue
            if spans is None and len(xy) > 1:
                dr.line(xy, fill=col, width=2)
            for (y, x), p_ in zip(pts, xy):
                dr.ellipse((p_[0] - 3, p_[1] - 3, p_[0] + 3, p_[1] + 3), fill=col)
                pts_all.append((side, p_))
    if numbers:
        n = 0
        for side, p_ in pts_all:
            label(dr, (p_[0] + 5, p_[1] - 14), str(n), 12, INK)
            n += 1
    return im


def fig_pipeline():
    r = run('t0')
    st = r.st[PIPE_F]
    si, pic = stored_picture(st)
    ti, j = st['ti'], st['sub']
    s16 = lambda v: v - 65536 if v & 0x8000 else v
    k = s16(st['k'])
    L, R = road.render_spans(pic, j, k, ti)
    assert L[common.D_TOP:common.D_END] == st['spanL'][common.D_TOP:common.D_END], 'reference differs from the ROM'
    assert R[common.D_TOP:common.D_END] == st['spanR'][common.D_TOP:common.D_END]
    recs = [(0,) + v for v in gen_data.finalize(L, R)]
    assert [v[1:] for v in recs] == [v[1:] for v in r.lines(PIPE_F, 'buf')]
    turn = road.sub_delta(j) * 180 / math.pi
    Sc = 2
    panels = [
        road_panel(Sc, '1  As stored: %d bytes' % len(pic), 'two chains of (line, x) for the picture\'s own pose', pic, 0, ti, j, k),
        road_panel(Sc, '2  Forward %.1f units' % (ti / 2), 'by table: each vertex\'s new line and x', pic, 1, ti, j, k, ghost=0),
        road_panel(Sc, '3  Turn %+.2f degrees' % turn, 'the rest of the heading, inside its 3.75 degree cell', pic, 2, ti, j, k, ghost=1),
        road_panel(Sc, '4  Slide %+.2f px a line' % (k / 256), 'the car\'s offset across the road: a shear', pic, 3, ti, j, k, ghost=2),
        road_panel(Sc, '5  Walk: one span a line', 'left and right edge on all 80 ground lines', pic, 3, ti, j, k, spans=(L, R)),
        road_panel(Sc, '6  Spans to SCY and SCX', 'the line buffer, drawn from the ground picture', pic, 3, ti, j, k, recs=recs),
    ]
    pw, ph = panels[0].size
    G = 24
    im = Image.new('RGB', (2 * pw + G, 3 * ph + 2 * G), BG)
    for n, p_ in enumerate(panels):
        im.paste(p_, ((n % 2) * (pw + G), (n // 2) * (ph + G)))
    im.save(OUT + 'f2-pipeline.png')
    print('f2-pipeline.png', im.size, 'si', si, 'cell', st['cell'], 'ti', ti, 'sub', j, 'k', k, 'bytes', len(pic))


def fig_bytes():
    r = run('t0')
    st = r.st[PIPE_F]
    si, pic = stored_picture(st)
    chs, items = chains(pic)
    names = {road.END: 'END', road.GAP: 'GAP', road.HOLD: 'HOLD', road.HOLDA: 'HOLDA'}
    panel = road_panel(3, 'The same picture, as stored', 'line on the left, x across; the frame is the screen', pic, 0, 0, 0, 0, numbers=True)
    rows = []
    n = 0
    pos = 0
    side = 0
    for it in items:
        b0, b1 = pic[pos], pic[pos + 1]
        pos += 2
        if isinstance(it, tuple):
            dm, x9 = it[1], it[2]
            rows.append(('%02X %02X' % (b0, b1), '#%-2d line %2d  x %4d' % (n, dm + common.D_TOP, x9 - common.X9_OFF), LCOL if side == 0 else RCOL))
            n += 1
        else:
            rows.append(('%02X %02X' % (b0, b1), names[it], QUIET))
            if it == road.END:
                side += 1
    TW = 330
    W = TW + panel.width
    Hh = max(panel.height, 60 + 19 * len(rows))
    im = Image.new('RGB', (W, Hh), BG)
    dr = ImageDraw.Draw(im)
    label(dr, (0, 2), 'Picture %d of track 0' % (si * common.CELLS + st['cell']), 18, INK, True)
    label(dr, (0, 28), 'position %d units, heading %+.2f degrees' % (si * common.S_STEP, (st['cell'] - common.CELLS // 2) * 3.75), 14, QUIET)
    y = 58
    for hexs, text, col in rows:
        label(dr, (0, y), hexs, 15, QUIET, mono=True)
        label(dr, (70, y), text, 15, col, mono=True)
        y += 19
    im.paste(panel, (TW, 0))
    im.save(OUT + 'f2-bytes.png')
    print('f2-bytes.png', im.size, len(pic), 'bytes')


# ----------------------------------------------------------------------------------------
# One frame as time: what the screen shows and what the CPU does, line by line
FT_F = 1048                                      # the heaviest frame sampled (Neo City, 'auto')
CATS = [  # (name, colour, phases)
    ('road: chain walk', (0x33, 0x8c, 0xed), (7,)),
    ('line interrupt', (0xe7, 0x66, 0x24), ('stat',)),
    ('spans to SCY/SCX, palettes', (0x00, 0xa8, 0x88), (9, 10)),
    ('rivals', (0xd2, 0x8e, 0x05), (5, 8)),
    ('driving, rules, patches', (0xe2, 0x4d, 0x8b), (2, 3, 4, 6)),
    ('sound and music', (0x0a, 0xac, 0x23), (11, 12)),
    ('status bar, course map', (0x98, 0x87, 0xef), (1,)),
    ('VBlank', (0xeb, 0x62, 0x63), ('vblank',)),
]


def cat_of(ph):
    for n, (name, col, phs) in enumerate(CATS):
        if ph in phs:
            return n
    return None                                  # idle


def fig_frametime():
    import json
    prof = {p['f']: p['samples'] for p in json.load(open(os.path.join(HERE, '..', 'cap2', 'prof', 'prof.json')))}
    r = run('prof')
    smp = prof[FT_F]
    order = list(range(144, 154)) + list(range(0, 144))
    by_line = {ly: [] for ly in range(154)}
    for ly, ph, _t in smp:
        by_line[ly].append(ph)
    LH = 3
    CW = 2                                       # px per machine cycle (228 a line)
    T0 = 112
    SX = 86                                      # the screen column
    CX = SX + 320 + 30                           # the CPU column
    W = CX + 228 * CW + 240
    Hh = T0 + 154 * LH + 120
    im = Image.new('RGB', (W, Hh), BG)
    dr = ImageDraw.Draw(im)
    label(dr, (0, 4), 'One frame as time: 154 scanlines, 228 machine cycles each', 22, INK, True)
    label(dr, (0, 36), 'Time runs down the page, from the start of VBlank. Left: what the LCD shows on each line. '
          'Right: what the CPU', 16, QUIET)
    label(dr, (0, 58), 'is doing at each moment of that line (sampled every 19 dots in the emulator). '
          'This is the heaviest frame of a 300-frame run.', 16, QUIET)
    label(dr, (SX + 160, T0 - 12), 'the LCD', 15, QUIET, anchor='md')
    label(dr, (CX + 114 * CW, T0 - 12), 'the CPU, left to right across each line', 15, QUIET, anchor='md')
    scr = r.frame(FT_F)
    totals = [0] * (len(CATS) + 1)
    for row, ly in enumerate(order):
        y = T0 + row * LH
        if ly < 144:
            line = np.repeat(scr[ly][None], LH, axis=0)
            im.paste(Image.fromarray(np.repeat(line, 2, axis=1)), (SX, y))
        else:
            dr.rectangle((SX, y, SX + 319, y + LH - 1), fill=(40, 30, 34))
        dr.rectangle((CX, y, CX + 228 * CW - 1, y + LH - 1), fill=PANEL)
        phs = by_line[ly]
        n = len(phs)
        for k, ph in enumerate(phs):
            c = cat_of(ph)
            totals[len(CATS) if c is None else c] += 1
            if c is None:
                continue
            x0 = CX + int(k * 228 * CW / n)
            x1 = CX + int((k + 1) * 228 * CW / n) - 1
            dr.rectangle((x0, y, x1, y + LH - 1), fill=CATS[c][1])
    label(dr, (SX + 160, T0 + 5 * LH - 9), 'VBlank: the new line buffer goes up', 13, INK, anchor='ma')
    # line numbers
    for row, ly in enumerate(order):
        if ly in (144, 0, 23, 56, 96, 136):
            y = T0 + row * LH
            dr.line((SX - 8, y, SX - 2, y), fill=QUIET)
            label(dr, (SX - 12, y - 8), 'line %d' % ly, 13, QUIET, anchor='ra')
    # brackets beside the CPU column: which part of the main loop each stretch of lines is
    dom = []
    for ly in order:
        cnt = {}
        for ph in by_line[ly]:
            c = cat_of(ph)
            if c is not None and CATS[c][0] not in ('line interrupt', 'VBlank'):
                cnt[c] = cnt.get(c, 0) + 1
        dom.append(max(cnt, key=cnt.get) if cnt else None)
    runs, start = [], 0
    for i in range(1, len(dom) + 1):
        if i == len(dom) or dom[i] != dom[start]:
            if dom[start] is not None and i - start >= 3:
                runs.append((start, i, dom[start]))
            start = i
    bx = CX + 228 * CW + 10
    for a, b, c in runs:
        ya, yb = T0 + a * LH + 1, T0 + b * LH - 2
        dr.line((bx, ya, bx + 6, ya, bx + 6, yb, bx, yb), fill=CATS[c][1], width=2)
        label(dr, (bx + 12, (ya + yb) // 2 - 8), CATS[c][0], 13, INK)
    hb = [k * 228 * CW / len(by_line[ly]) for ly in range(60, 130) for k, ph in enumerate(by_line[ly]) if ph == 'stat']
    if hb:
        x = CX + min(hb)
        dr.line((x, T0 - 4, x, T0 + 154 * LH), fill=(255, 255, 255), width=1)
        label(dr, (x + 4, T0 + order.index(56) * LH - 40), 'HBlank starts:', 12, INK)
        label(dr, (x + 4, T0 + order.index(56) * LH - 25), 'the line interrupt', 12, INK)
    # legend
    n_all = sum(totals)
    y = T0 + 154 * LH + 18
    x = 0
    for k, (name, col, _p) in enumerate(CATS + [('idle (halt)', PANEL, ())]):
        cyc = totals[k] * 35112 / n_all
        t = '%s %s' % (name, '%.1fk' % (cyc / 1000))
        w = dr.textlength(t, font=font(14)) + 40
        if x + w > W:
            x = 0
            y += 26
        dr.rectangle((x, y + 2, x + 16, y + 18), fill=col, outline=FAINT)
        label(dr, (x + 22, y + 1), t, 14, INK)
        x += w
    label(dr, (0, y + 34), 'Machine cycles of this frame\'s 35,112, by part. The road is one picture every frame: 60 a second.', 14, QUIET)
    im = im.crop((0, 0, W, y + 60))
    im.save(OUT + 'f2-frametime.png')
    print('f2-frametime.png', im.size, ['%s %.0f' % (CATS[k][0] if k < len(CATS) else 'idle', totals[k] * 35112 / n_all) for k in range(len(totals))])


# ----------------------------------------------------------------------------------------
# A clip: weaving down Gold Wind's first straights and round its hairpin, with each line's
# registers beside the screen
CLIP = ('weave120', 0, 1010)                    # capture, first frame, end frame


def clip_frame(r, f, S3=3):
    st = r.st[f - 1] if f > 0 else r.st[0]
    have = st['ready'] and st['buf']
    lines = r.lines(f - 1, 'buf') if have else None
    pals = f2lib.line_palettes(st, 'buf') if have else None
    PW = 104
    W = 160 * S3 + 24 + 2 * (PW + 12) + 44 + 36
    Hh = 144 * S3 + 50
    im = Image.new('RGB', (W, Hh), BG)
    dr = ImageDraw.Draw(im)
    Y0 = 46
    im.paste(up(r.frame(f), S3), (0, Y0))
    label(dr, (0, 8), 'GOLD WIND, real time (60 frames a second)', 20, INK, True)
    X = 160 * S3 + 24
    for k, (name, w) in enumerate((('row (SCY)', PW), ('SCX', PW))):
        x = X + k * (PW + 12)
        dr.rectangle((x, Y0 + FIRST * S3, x + w, Y0 + LAST * S3 - 1), fill=PANEL)
        label(dr, (x + w // 2, Y0 + FIRST * S3 - 8), name, 14, CYAN if k == 0 else ORANGE, anchor='md')
        if not lines:
            continue
        for i, (fl, scy, scx) in enumerate(lines):
            v = ((FIRST + i + scy) & 255) / 111 if k == 0 else scx / 255
            px = x + 2 + v * (w - 6)
            y = Y0 + (FIRST + i) * S3
            dr.rectangle((px, y, px + 3, y + S3 - 1), fill=CYAN if k == 0 else ORANGE)
    x = X + 2 * (PW + 12)
    label(dr, (x + 18, Y0 + FIRST * S3 - 8), 'palette', 14, GREEN, anchor='md')
    if lines:
        for i in range(80):
            y = Y0 + (FIRST + i) * S3
            dr.rectangle((x, y, x + 15, y + S3 - 1), fill=tuple(int(v) for v in pals[i][2]))
            dr.rectangle((x + 16, y, x + 31, y + S3 - 1), fill=tuple(int(v) for v in pals[i][3]))
            if lines[i][0]:
                dr.rectangle((x + 34, y, x + 37, y + S3 - 1), fill=GREEN)
    # the picture behind this frame
    s16 = lambda v: v - 65536 if v & 0x8000 else v
    si = (st['s'] >> 8) // common.S_STEP
    ty = Y0 + 4
    txt = ['picture %d' % (si * common.CELLS + st['cell']),
           ' at %d units' % (si * common.S_STEP),
           ' heading %+.2f°' % ((st['cell'] - common.CELLS // 2) * 3.75),
           '+ forward %.1f units' % (st['ti'] / 2),
           '+ turn %+.2f°' % (road.sub_delta(st['sub']) * 180 / math.pi),
           '+ slide %+.2f px/line' % (s16(st['k']) / 256)]
    label(dr, (X, ty), 'this frame\'s road:', 13, INK)
    for n, t in enumerate(txt):
        label(dr, (X, ty + 20 + n * 17), t, 13, QUIET, mono=True)
    return im


def fig_clip():
    import subprocess
    name, a, b = CLIP
    r = run(name)
    first = clip_frame(r, a)
    W, Hh = first.size
    W -= W % 2
    Hh -= Hh % 2
    out = OUT + 'f2-weave.mp4'
    ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                           '-s', '%dx%d' % (W, Hh), '-r', '60', '-i', '-', '-an', '-c:v', 'libx264',
                           '-preset', 'slow', '-tune', 'animation', '-crf', '30', '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                           '-map_metadata', '-1', out], stdin=subprocess.PIPE)
    for f in range(a, b):
        im = clip_frame(r, f).crop((0, 0, W, Hh))
        ff.stdin.write(im.tobytes())
        if f == a + 420:
            im.save(OUT + 'f2-weave-poster.png')
    ff.stdin.close()
    ff.wait()
    print('f2-weave.mp4', W, Hh, '%d KB' % (os.path.getsize(out) // 1024), '%.1f s' % ((b - a) / 60))


# ----------------------------------------------------------------------------------------
# The library: every heading at one spot, and the camera that each picture is taken from
LIB = (0, 1166)                                  # track, and the capture frame whose spot is used


def ref_render(track, S, A, THETA, pals):
    """The road the ROM draws for a car state, by the reference renderer, in the game's greys."""
    import pickle
    key = ('pics', track)
    if key not in RUN:
        RUN[key] = pickle.load(open(os.path.join(f2lib.TOOLS, '..', 'build', 'road%d_40.pkl' % track), 'rb'))[1]
    pics = RUN[key]
    lv = common.chunk_levels(common.load_tracks()[track])
    p = road.frame_params(S, A, THETA, 3 * lv[(S >> 16) & 63])
    L, R = road.render_spans(pics[p['si']][p['cell']], p['sub'], p['k'], p['ti'])
    recs = [(0,) + v for v in gen_data.finalize(L, R)]
    nums = render_numbers(recs)
    rgb = np.stack([pals[i][nums[i]] for i in range(80)]).astype(np.uint8)
    return rgb, p


TICKS = (12, 24, 48)                             # ground lines (d) marked in both views


def topdown(course, s, theta, size=300, span=1300.0):
    """The course around lap distance s from above, turned so the road at s points up, with the
    camera and the ground it sees (lines 8..87) for heading theta (radians off the road)."""
    im = Image.new('RGB', (size, size), PANEL)
    dr = ImageDraw.Draw(im)
    px0, py0, h0 = course.pose(s)
    c, sn = math.cos(h0), math.sin(h0)
    k = size / (2 * span)
    cx, cy = size / 2, size * 0.86

    def to(x, y):
        dx, dy = x - px0, y - py0
        u = dx * c - dy * sn                    # rotate so the road at s heads up
        v = dx * sn + dy * c
        return cx + u * k, cy - v * k
    i0 = course.index(s)
    n = int(2 * span / course.FINE)
    for arrx, arry in ((course.lx, course.ly), (course.rx, course.ry)):
        pts = [to(arrx[i], arry[i]) for i in range(i0 - n, i0 + 2 * n)]
        dr.line(pts, fill=QUIET, width=2)
    h = h0 + theta
    fx, fy = math.sin(h), math.cos(h)
    rx, ry = fy, -fx
    camx, camy = px0 - common.CAR_Z * fx, py0 - common.CAR_Z * fy
    zn, zf = common.H / common.D_END, common.H / common.D_TOP
    quad = [(camx + fx * z + rx * u * z, camy + fy * z + ry * u * z) for z, u in ((zn, -0.5), (zf, -0.5), (zf, 0.5), (zn, 0.5))]
    ov = Image.new('RGBA', im.size, (0, 0, 0, 0))
    ImageDraw.Draw(ov).polygon([to(*q) for q in quad], fill=(255, 166, 48, 60), outline=(255, 166, 48, 255))
    im = Image.alpha_composite(im.convert('RGBA'), ov).convert('RGB')
    dr = ImageDraw.Draw(im)
    for d in TICKS:                              # the depth of some screen lines
        z = common.H / d
        dr.line((to(camx + fx * z - rx * 0.5 * z, camy + fy * z - ry * 0.5 * z),
                 to(camx + fx * z + rx * 0.5 * z, camy + fy * z + ry * 0.5 * z)), fill=ORANGE, width=1)
    a, b = to(camx, camy), to(px0, py0)
    dr.ellipse((a[0] - 4, a[1] - 4, a[0] + 4, a[1] + 4), fill=ORANGE)
    dr.ellipse((b[0] - 3, b[1] - 3, b[0] + 3, b[1] + 3), fill=INK)
    return im


def fig_library():
    track, f = LIB
    r = run('t0')
    st = r.st[f - 1]
    pals = f2lib.line_palettes(st, 'buf')
    course = common.Course(common.load_tracks()[track])
    si = (st['s'] >> 8) // common.S_STEP
    S = si * common.S_STEP * 256
    # the still: all 29 stored headings at this spot
    TW, TH = 160, 80
    cols = 6
    G = 10
    rows_ = (common.CELLS + cols - 1) // cols
    W = cols * (TW * 1 + G) - G
    im = Image.new('RGB', (W * 2, 70 + rows_ * (TH + 22) * 2), BG)
    dr = ImageDraw.Draw(im)
    label(dr, (0, 4), 'One spot on the lap, all %d stored headings' % common.CELLS, 22, INK, True)
    label(dr, (0, 36), 'Neo City, %d units along the lap; each picture 3.75 degrees from the next' % (si * common.S_STEP), 16, QUIET)
    for c in range(common.CELLS):
        th = (c - common.CELLS // 2) * common.CELL_STEPS
        rgb, p = ref_render(track, S, 0, th * 256 - (0 if th >= 0 else 0), pals)
        x = (c % cols) * (TW + G) * 2
        y = 70 + (c // cols) * (TH + 22) * 2
        im.paste(up(rgb, 2), (x, y + 22))
        label(dr, (x, y), '%+.2f°' % (th * 1.875), 15, ORANGE if th == 0 else QUIET, mono=True)
    im.save(OUT + 'f2-library.png')
    print('f2-library.png', im.size)
    # the sweep: the heading turned a step at a time, both ways
    frames = []
    steps = list(range(-26, 27)) + list(range(25, -26, -1))
    for t in steps:
        rgb, p = ref_render(track, S, 0, t * 256, pals)
        fr = Image.new('RGB', (300 + 24 + 480, 60 + 300), BG)
        d2 = ImageDraw.Draw(fr)
        fr.paste(topdown(course, si * common.S_STEP, t * common.STEP_RAD), (0, 56))
        fr.paste(up(rgb, 3), (324, 56 + 30))
        for d in TICKS:
            y = 56 + 30 + (d - common.D_TOP) * 3 + 1
            d2.line((310, y, 322, y), fill=ORANGE, width=2)
            label(d2, (306, y - 7), str(common.HORIZON_Y + d), 11, ORANGE, anchor='ra')
        label(d2, (0, 4), 'heading %+6.2f° off the road' % (t * 1.875), 20, INK, True, mono=True)
        label(d2, (0, 32), 'from above: the camera and the ground it sees', 14, QUIET)
        label(d2, (324, 32), 'picture for cell %+.2f°, turned %+.2f° by table' % ((p['cell'] - common.CELLS // 2) * 3.75, road.sub_delta(p['sub']) * 180 / math.pi), 14, QUIET)
        frames.append(fr)
    save_gif(frames, OUT + 'f2-sweep.gif', 80)


# ----------------------------------------------------------------------------------------
# Space and time: which row every line showed, frame after frame, through a corner
ST_RANGE = (1080, 1300)


def fig_spacetime():
    r = run('t0')
    a, b = ST_RANGE
    n = b - a
    CWD, LH = 4, 3
    img = np.zeros((80, n, 3), dtype=np.uint8)
    lo = np.array([16, 40, 70], dtype=np.float32)
    hi = np.array([150, 230, 255], dtype=np.float32)
    for k, f in enumerate(range(a, b)):
        for i, (_fl, scy, _scx) in enumerate(r.lines(f - 1, 'buf')):
            row = (FIRST + i + scy) & 255
            t = min(row, 111) / 111.0
            img[i, k] = (lo + (hi - lo) * t).astype(np.uint8)
    W = n * CWD + 120
    TH = 72
    im = Image.new('RGB', (W, 92 + 80 * LH + 40 + TH * 2 + 40), BG)
    dr = ImageDraw.Draw(im)
    label(dr, (0, 4), 'Which row each line showed, frame after frame (%.1f seconds)' % (n / 60), 22, INK, True)
    label(dr, (0, 36), 'Each column is one frame, each row one ground line. Dark: a narrow (far) road row; light: a wide (near) one.', 16, QUIET)
    Y0 = 84
    im.paste(Image.fromarray(img).resize((n * CWD, 80 * LH), Image.NEAREST), (0, Y0))
    for ly in (56, 76, 96, 116, 135):
        y = Y0 + (ly - FIRST) * LH
        label(dr, (n * CWD + 8, y - 8), 'line %d' % ly, 13, QUIET)
    # a few of the frames themselves, under their columns
    for f in range(a + 20, b, 50):
        x = (f - a) * CWD
        th = Image.fromarray(r.frame(f)).resize((80, 72), Image.NEAREST)
        y = Y0 + 80 * LH + 30
        dr.line((x, Y0 + 80 * LH + 2, x, y - 2), fill=FAINT)
        im.paste(th.resize((160, 144), Image.NEAREST), (max(0, min(x - 80, W - 160)), y))
        label(dr, (x, Y0 + 80 * LH + 8), 'frame %d' % (f - a), 12, QUIET, anchor='ma')
    im.save(OUT + 'f2-spacetime.png')
    print('f2-spacetime.png', im.size)


# ----------------------------------------------------------------------------------------
# Side by side: the first F-Sub 2 (30 a second) and F-Sub 2 now (60), same track, same driver
VERSUS = ('old2', 'weave120', 0, 1280)          # captures (old, new), frames: from the grid through the second bend


class OldRun:
    def __init__(self, name):
        import json
        d = os.path.join(HERE, '..', 'cap2', name)
        self.st = json.load(open(os.path.join(d, 'states.json')))
        self.n = len(self.st)
        self._fr = np.memmap(os.path.join(d, 'frames.rgba'), dtype=np.uint8, mode='r', shape=(self.n, 144, 160, 4))

    def frame(self, f):
        return np.array(self._fr[f, :, :, :3])


def new_pictures(run_, a, b):
    """For each frame: did the ground (lines 56-135) change from the frame before?  Read off the
    screen, so it counts what a player sees."""
    out = {}
    prev = run_.frame(max(a - 1, 0))[56:136]
    for f in range(a, b):
        cur = run_.frame(f)[56:136]
        out[f] = bool((cur != prev).any())
        prev = cur
    return out


def fig_versus():
    import subprocess
    oname, nname, a, b = VERSUS
    old, new = OldRun(oname), run(nname)
    chg = [new_pictures(old, a, b), new_pictures(new, a, b)]
    S3 = 3
    G = 40
    W = 2 * 160 * S3 + G
    Hh = 144 * S3 + 118
    out = OUT + 'f2-versus.mp4'
    ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                           '-s', '%dx%d' % (W, Hh), '-r', '60', '-i', '-', '-an', '-c:v', 'libx264',
                           '-preset', 'slow', '-tune', 'animation', '-crf', '30', '-pix_fmt', 'yuv420p',
                           '-movflags', '+faststart', '-map_metadata', '-1', out], stdin=subprocess.PIPE)
    heads = [('The earliest free-look version (Nov 30)', 'the road worked out every picture'),
             ('Full 3D version now (Dec 3)', 'every road picture stored in ROM')]
    for f in range(a, b):
        im = Image.new('RGB', (W, Hh), BG)
        dr = ImageDraw.Draw(im)
        for k, (r_, (t1, t2)) in enumerate(zip((old, new), heads)):
            x = k * (160 * S3 + G)
            label(dr, (x, 6), t1, 20, INK, True)
            label(dr, (x, 34), t2, 16, QUIET)
            im.paste(up(r_.frame(f), S3), (x, 64))
            n = sum(chg[k][g] for g in range(max(a, f - 59), f + 1))
            label(dr, (x, 64 + 144 * S3 + 12), 'new road pictures in the last second: %2d' % n, 18,
                  ORANGE if k == 0 else CYAN, mono=True)
        label(dr, (W, 6), 'Gold Wind, real time', 16, QUIET, anchor='ra')
        ff.stdin.write(im.tobytes())
        if f == a + 600:
            im.save(OUT + 'f2-versus-poster.png')
    ff.stdin.close()
    ff.wait()
    print('f2-versus.mp4', W, Hh, '%d KB' % (os.path.getsize(out) // 1024), '%.1f s' % ((b - a) / 60))


# ----------------------------------------------------------------------------------------
# Diagrams for the maths: the camera, and the car's state
SS = 2                                           # drawn at twice the size, then halved (smooth lines)


class Pen:
    def __init__(self, w, h):
        self.im = Image.new('RGB', (w * SS, h * SS), BG)
        self.dr = ImageDraw.Draw(self.im)

    def line(self, pts, col=INK, w=2, dash=0):
        pts = [(x * SS, y * SS) for x, y in pts]
        if not dash:
            self.dr.line(pts, fill=col, width=w * SS)
            return
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            n = max(1, int(math.hypot(x1 - x0, y1 - y0) / (dash * SS)))
            for k in range(0, n, 2):
                a, b = k / n, min(1, (k + 1) / n)
                self.dr.line((x0 + (x1 - x0) * a, y0 + (y1 - y0) * a, x0 + (x1 - x0) * b, y0 + (y1 - y0) * b), fill=col, width=w * SS)

    def arrow(self, a, b, col=INK, w=2, head=9):
        self.line([a, b], col, w)
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        for da in (2.6, -2.6):
            self.line([b, (b[0] + head * math.cos(ang + da), b[1] + head * math.sin(ang + da))], col, w)

    def dot(self, p, col=INK, r=5):
        self.dr.ellipse(((p[0] - r) * SS, (p[1] - r) * SS, (p[0] + r) * SS, (p[1] + r) * SS), fill=col)

    def text(self, xy, t, size=17, col=INK, bold=False, mono=False, anchor='la'):
        self.dr.text((xy[0] * SS, xy[1] * SS), t, font=font(size * SS, bold, mono), fill=col, anchor=anchor)

    def done(self, path):
        im = self.im.resize((self.im.width // SS, self.im.height // SS), Image.LANCZOS)
        im.save(path)
        print(os.path.basename(path), im.size)


def fig_camera():
    """The pinhole camera behind every number: from the side (lines) and from above (x).
    Both views are drawn to scale, so the rays cross the screen where the formulas say."""
    P = Pen(1200, 480)
    P.text((0, 4), 'The camera that every picture is taken with', 22, INK, True)
    # --- from the side, at 0.8 px a unit: camera 104 up, screen 160 out, points at z = 208, 520
    k = 0.8
    P.text((0, 44), 'From the side', 17, QUIET, True)
    ox, oy = 90, 120
    gy = oy + 104 * k
    P.line([(60, gy), (620, gy)], QUIET, 2)
    P.text((620, gy + 8), 'ground', 14, QUIET, anchor='ra')
    P.line([(ox, oy), (620, oy)], FAINT, 1, dash=4)
    P.text((620, oy - 22), 'horizon: screen line 48', 14, QUIET, anchor='ra')
    P.line([(ox, oy), (ox, gy)], FAINT, 1, dash=4)
    P.text((ox + 6, (oy + gy) / 2 - 9), '104', 15, INK)
    fx = ox + 160 * k
    P.line([(fx, oy - 16), (fx, gy + 4)], CYAN, 3)
    P.text((fx - 4, oy - 36), 'screen', 14, CYAN, anchor='ma')
    P.text(((ox + fx) / 2, oy - 22), '160', 15, INK, anchor='ma')
    for z, col, name in ((208, ORANGE, 'z = 208: the car'), (520, PINK, 'z = 520')):
        gx = ox + z * k
        d = 16640 / z
        P.line([(ox, oy), (gx, gy)], col, 2)
        P.dot((gx, gy), col, 5)
        P.dot((fx, oy + d * k), col, 4)
        P.text((gx, gy + 10), name, 14, col, anchor='ma')
        P.text((fx + 8, oy + d * k - 9), 'd = %d' % round(d), 14, col)
    P.dot((ox, oy), ORANGE, 6)
    P.text((ox - 12, oy - 9), 'camera', 15, ORANGE, anchor='ra')
    y = gy + 56
    for t, col in (('A ground point z units ahead is seen d lines below the horizon:', INK),
                   ('    d = 160 × 104 / z = 16,640 / z      (similar triangles)', INK),
                   ('The car, 208 units ahead, is on ground line 80 (screen line 128).', ORANGE),
                   ('The furthest ground line shown, d = 8, is 2,080 units ahead.', QUIET)):
        P.text((20, y), t, 16, col, mono=t.startswith('    '))
        y += 26
    # --- from above, at 0.5 px a unit: the screen 160 out, a point at u = 66, z = 240
    k2 = 0.6
    X0 = 680
    P.text((X0, 44), 'From above', 17, QUIET, True)
    cx, cy = X0 + 110, 450
    zf = 600
    P.line([(cx, cy), (cx - zf * k2 / 2, cy - zf * k2)], FAINT, 1)
    P.line([(cx, cy), (cx + zf * k2 / 2, cy - zf * k2)], FAINT, 1)
    P.line([(cx, cy), (cx, cy - zf * k2 - 6)], FAINT, 1, dash=4)
    sy = cy - 160 * k2
    P.line([(cx - 80 * k2, sy), (cx + 80 * k2, sy)], CYAN, 3)
    P.text((cx - 80 * k2 - 6, sy - 9), 'x = 0', 14, CYAN, anchor='ra')
    P.text((cx + 80 * k2 + 6, sy - 9), '160', 14, CYAN)
    pu, pz = 120, 520
    pt = (cx + pu * k2, cy - pz * k2)
    P.line([(cx, cy), pt], PINK, 2)
    P.dot(pt, PINK, 5)
    P.line([(cx, pt[1]), pt], PINK, 1, dash=3)
    P.text((cx + pu * k2 / 2, pt[1] - 22), 'u', 16, PINK, anchor='ma')
    P.text((cx - 8, cy - pz * k2 / 2 - 10), 'z', 16, PINK, anchor='ra')
    P.dot((cx + 80 * k2 * pu / (pz / 2), sy), PINK, 4)
    P.dot((cx, cy), ORANGE, 6)
    P.text((cx + 10, cy - 10), 'camera', 15, ORANGE)
    T = X0 + 250
    y = 90
    for t, col, mono in (('x = 80 + 160 × u / z', PINK, True), ('  = 80 + u × d / 104', PINK, True), ('', INK, False),
                         ('The screen is 160 px wide and 160', QUIET, False), ('px from the camera, so a point at', QUIET, False),
                         ('u = z/2 lands on its edge: the', QUIET, False), ('view is 2 atan(1/2) = 53° wide.', QUIET, False), ('', INK, False),
                         ('On ground line d, one unit', QUIET, False), ('sideways is d / 104 pixels.', QUIET, False)):
        P.text((T, y), t, 18 if mono else 15, col, mono=mono)
        y += 28 if mono else 22
    P.done(OUT + 'f2-camera.png')


def fig_state():
    """The car's state in the picture's own terms: s, a, theta, and why a is a pure slide."""
    P = Pen(1100, 500)
    P.text((0, 4), 'The car\'s state: s, a and θ', 22, INK, True)
    th = math.radians(28)
    # a straight piece of road, running up the page
    rx = 300
    for x, col in ((rx - 120, QUIET), (rx + 120, QUIET)):
        P.line([(x, 470), (x, 60)], col, 2)
    P.line([(rx, 470), (rx, 60)], FAINT, 1, dash=6)
    P.text((rx + 6, 60), 'centre line', 14, QUIET)
    S = (rx, 300)                                 # where the car's across-line meets the centre line
    a = 95
    right = (math.cos(th), math.sin(th))          # the car's right axis (screen y grows down)
    fwd = (math.sin(th), -math.cos(th))
    Pc = (S[0] + a * right[0], S[1] + a * right[1])
    P.line([(S[0] - 140 * right[0], S[1] - 140 * right[1]), (S[0] + 190 * right[0], S[1] + 190 * right[1])], CYAN, 2, dash=5)
    P.dot(S, CYAN, 6)
    P.text((S[0] - 16, S[1] - 8), 's', 20, CYAN, True, anchor='ra')
    P.dot(Pc, INK, 7)
    P.arrow(Pc, (Pc[0] + 80 * fwd[0], Pc[1] + 80 * fwd[1]), INK, 3)
    P.text((Pc[0] + 80 * fwd[0] + 6, Pc[1] + 80 * fwd[1] - 20), 'car', 16, INK)
    mid = ((S[0] + Pc[0]) / 2, (S[1] + Pc[1]) / 2)
    P.text((mid[0] + 4, mid[1] + 8), 'a', 20, CYAN, True)
    # theta between the road's direction and the car's heading
    P.line([(Pc[0], Pc[1]), (Pc[0], Pc[1] - 70)], FAINT, 1, dash=4)
    for k in range(12):
        a0, a1 = -math.pi / 2 + th * k / 12, -math.pi / 2 + th * (k + 1) / 12
        P.line([(Pc[0] + 50 * math.cos(a0), Pc[1] + 50 * math.sin(a0)), (Pc[0] + 50 * math.cos(a1), Pc[1] + 50 * math.sin(a1))], ORANGE, 2)
    P.text((Pc[0] + 14, Pc[1] - 76), 'θ', 20, ORANGE, True)
    # the two cameras, 208 behind along the same heading
    C0 = (S[0] - 120 * fwd[0], S[1] - 120 * fwd[1])
    C1 = (Pc[0] - 120 * fwd[0], Pc[1] - 120 * fwd[1])
    P.line([C0, S], PINK, 1, dash=3)
    P.line([C1, Pc], PINK, 1, dash=3)
    P.dot(C0, PINK, 5)
    P.dot(C1, PINK, 5)
    P.arrow(C0, C1, PINK, 2)
    P.text((C0[0] - 10, C0[1] + 2), 'picture\'s camera', 14, PINK, anchor='ra')
    P.text((C1[0] + 10, C1[1] + 2), 'car\'s camera', 14, PINK)
    # the words
    X = 560
    lines_ = [('s', CYAN, 'where the line through the car, square to its heading,'), ('', CYAN, 'meets the centre line (units along the lap)'),
              ('a', CYAN, 'how far along that line the car is (+ = right)'),
              ('θ', ORANGE, 'the car\'s heading against the road at s'),
              ('', INK, ''),
              ('', PINK, 'Both cameras sit 208 units behind their point, looking'), ('', PINK, 'the same way. So the car\'s camera is the stored picture\'s'),
              ('', PINK, 'camera slid sideways by exactly a: a shear, which is exact.'),
              ('', INK, ''),
              ('', INK, 'Driving u units forward:   s grows by u / cos θ'), ('', INK, '                           a grows by u tan θ'),
              ('', INK, 'and in a bend, θ turns by the bend\'s curvature times the'), ('', INK, 'growth of s. Exact on straights and arcs.')]
    y = 70
    for sym_, col, t in lines_:
        if sym_:
            P.text((X, y), sym_, 19, col, True)
        P.text((X + 30, y + 1), t, 15, col if col != INK else INK)
        y += 27
    P.done(OUT + 'f2-state.png')


# ----------------------------------------------------------------------------------------
# For the "What is in the 8 MB ROM?" box: one stored outline as its (line, x) vertices
OUTLINE = (944, 18)                             # Neo City, 15,104 units in, 15 degrees right of the road: a bend to the right


def fig_outline(pick=OUTLINE, path=None):
    """Sized to sit inside the ROM box (column width): the picture, then the two vertex lists
    below it. Drawn at Z times the size it is shown at, so it stays sharp."""
    si, cell = pick
    L, R, recs, _el, _er, pic = ref_picture(0, si, cell)
    chs, _items = chains(pic)
    Z = 2
    Sc = 3 * Z
    PX, PY = 92 * Z, 84 * Z                     # where the screen's ground starts in the image
    PW, PH = 160 * Sc, 80 * Sc
    W = PX + PW + 92 * Z
    im = Image.new('RGB', (W, PY + PH + 112 * Z), BG)
    nums = render_numbers(recs)
    im.paste(up(dim(FALSE[nums], 0.55), Sc), (PX, PY))
    dr = ImageDraw.Draw(im)
    dr.rectangle((PX - 1, PY - 1, PX + PW, PY + PH), outline=FAINT, width=Z)
    nv = sum(len(r_) for runs in chs for r_ in runs)
    label(dr, (8 * Z, 4 * Z), 'One stored outline: %d vertices, %d bytes' % (nv, len(pic)), 17 * Z, INK, True)
    label(dr, (8 * Z, 28 * Z), 'each vertex is (line, x): a ground line, and where the edge crosses it', 13 * Z, QUIET)
    for d in (8, 24, 48):
        y = PY + (d - common.D_TOP) * Sc + Sc // 2
        label(dr, (PX - 6 * Z, y), str(d), 11 * Z, QUIET, anchor='rm')
    label(dr, (PX - 30 * Z, PY + 4 * Z), 'line', 11 * Z, QUIET, anchor='ra')
    for x in (0, 80, 160):
        label(dr, (PX + x * Sc, PY + PH + 8 * Z), 'x = %d' % x, 11 * Z, QUIET, anchor='ma')
    # draw both chains first, then place each label where it covers no line, dot or other label
    allpts, segs = [], []
    for side, runs in enumerate(chs):
        col = LCOL if side == 0 else RCOL
        pts = []
        for run_ in runs:
            seg = [(dm + common.D_TOP, x9 - common.X9_OFF) for dm, x9 in run_]
            seg = [(d, x, (PX + x * Sc, PY + (d - common.D_TOP) * Sc + Sc // 2)) for d, x in seg]
            if len(seg) > 1:
                dr.line([p for _d, _x, p in seg], fill=col, width=3 * Z)
                segs += [(p, q) for (_a, _b, p), (_c, _e, q) in zip(seg, seg[1:])]
            pts += seg
        allpts.append(pts)
    R_ = 5 * Z
    for side, pts in enumerate(allpts):
        for d, x, p in pts:
            dr.ellipse((p[0] - R_, p[1] - R_, p[0] + R_, p[1] + R_), fill=LCOL if side == 0 else RCOL, outline=BG, width=Z + 1)
    FS = 13 * Z
    fnt = font(FS, mono=True)
    dots = [p for pts in allpts for _d, _x, p in pts]
    placed = []

    def hits(box):
        x0, y0, x1, y1 = box
        if x0 < 0 or x1 > W - 2 or y0 < 50 * Z:
            return True
        if any(not (x1 < b0 or x0 > b2 or y1 < b1 or y0 > b3) for b0, b1, b2, b3 in placed):
            return True
        if any(x0 - 6 * Z < q[0] < x1 + 6 * Z and y0 - 6 * Z < q[1] < y1 + 6 * Z for q in dots):
            return True
        for (ax, ay), (bx, by) in segs:
            for k in range(61):
                sx, sy = ax + (bx - ax) * k / 60, ay + (by - ay) * k / 60
                if x0 - 2 * Z < sx < x1 + 2 * Z and y0 - 2 * Z < sy < y1 + 2 * Z:
                    return True
        return False

    for side, pts in enumerate(allpts):
        col = LCOL if side == 0 else RCOL
        for d, x, p in pts:
            t = '(%d, %d)' % (d, x)
            w = dr.textlength(t, font=fnt)
            h = FS + 2 * Z
            sgn = -1 if side == 0 else 1
            cands = []
            for dy in (0, -12, 12, -22, 22, -34, 34):
                for dx in (10, 18, 30):
                    cands.append((sgn, dx * Z, dy * Z))
            for dy in (-20, 20, -30, 30):
                cands.append((0, 0, dy * Z))
            for dy in (0, -12, 12, -22, 22):
                cands.append((-sgn, 10 * Z, dy * Z))
            box = None
            for s_, dx, dy in cands:
                bx0 = p[0] - w / 2 if s_ == 0 else (p[0] - dx - w if s_ < 0 else p[0] + dx)
                by0 = p[1] + dy - h / 2
                cand = (bx0 - 3 * Z, by0 - 2 * Z, bx0 + w + 3 * Z, by0 + h + Z)
                if not hits(cand):
                    box = cand
                    break
            if box is None:
                box = cand
            placed.append(box)
            dr.rectangle(box, fill=BG)
            label(dr, (box[0] + 3 * Z, box[1] + 2 * Z), t, FS, col, mono=True)
    # the two lists, side by side under the picture
    ty = PY + PH + 30 * Z
    for side, pts in enumerate(allpts):
        col = LCOL if side == 0 else RCOL
        tx = 8 * Z + side * (W // 2)
        label(dr, (tx, ty), ('left edge, %d vertices' if side == 0 else 'right edge, %d vertices') % len(pts), 14 * Z, col, True)
        for k in range(0, len(pts), 3):
            label(dr, (tx, ty + 24 * Z + (k // 3) * 19 * Z), '  '.join('(%d, %d)' % (d, x) for d, x, _p in pts[k:k + 3]), FS, col, mono=True)
    im.save(path or OUT + 'f2-outline.png')
    print(os.path.basename(path or 'f2-outline.png'), im.size, 'picture', si * common.CELLS + cell, len(pic), 'bytes')


# ----------------------------------------------------------------------------------------
# For the first F-Sub 2: how two vertices on the centre line make a four-sided piece of road
def fig_quads():
    """A made-up course (a straight, then a 90-degree left-hander of radius 300), walked the way
    the first F-Sub 2 did, drawn from above and on the screen with the same projection."""
    RAD, HW = 300.0, 84.0
    ZC = 250.0
    verts = [(0.0, 198.0, 0.0), (0.0, ZC, 0.0)]            # (u, z, heading): just ahead, the corner's start
    for sarc in (64, 128, 192, 256):
        ph = sarc / RAD
        verts.append((-RAD + RAD * math.cos(ph), ZC + RAD * math.sin(ph), ph))
    edges = [((u - HW * math.cos(h), z - HW * math.sin(h)), (u + HW * math.cos(h), z + HW * math.sin(h))) for u, z, h in verts]
    QK = 2                                                  # the piece of road shaded: between vertex 2 and 3
    P = Pen(1200, 560)
    P.text((0, 4), 'The earliest free-look version: a piece of road between two vertices', 22, INK, True)
    # --- from above
    P.text((0, 44), 'From above', 17, QUIET, True)
    k = 0.75
    cx, cy = 400, 540

    def top(u, z):
        return (cx + u * k, cy - z * k)
    road_l = [(-HW, 120)] + [(-HW, ZC)] + [(-RAD + (RAD - HW) * math.cos(t / 40 * 1.2), ZC + (RAD - HW) * math.sin(t / 40 * 1.2)) for t in range(1, 41)]
    road_r = [(HW, 120)] + [(HW, ZC)] + [(-RAD + (RAD + HW) * math.cos(t / 40 * 1.2), ZC + (RAD + HW) * math.sin(t / 40 * 1.2)) for t in range(1, 41)]
    cen = [(0, 120), (0, ZC)] + [(-RAD + RAD * math.cos(t / 40 * 1.2), ZC + RAD * math.sin(t / 40 * 1.2)) for t in range(1, 41)]
    quad = [edges[QK][0], edges[QK][1], edges[QK + 1][1], edges[QK + 1][0]]
    P.dr.polygon([(top(*p)[0] * SS, top(*p)[1] * SS) for p in quad], fill=(70, 62, 40))
    P.line([top(*p) for p in road_l], QUIET, 2)
    P.line([top(*p) for p in road_r], QUIET, 2)
    P.line([top(*p) for p in cen], FAINT, 1, dash=5)
    for n, ((u, z, h), (le, re)) in enumerate(zip(verts, edges)):
        P.line([top(*le), top(*re)], ORANGE if n in (QK, QK + 1) else CYAN, 2)
        P.dot(top(*le), CYAN, 4)
        P.dot(top(*re), CYAN, 4)
        P.dot(top(u, z), INK, 5)
        lp = top(u + 14 * math.cos(h) + 20 * math.sin(h), z + 14 * math.sin(h) - 20 * math.cos(h))
        P.text(lp, str(n), 14, INK, True, anchor='lm')
    P.dot(top(0, 0), ORANGE, 6)
    P.text((top(0, 0)[0] + 10, top(0, 0)[1] - 12), 'camera', 15, ORANGE)
    P.line([top(0, 0), top(-260, 520)], FAINT, 1)
    P.line([top(0, 0), top(260, 520)], FAINT, 1)
    # --- on the screen: ground lines 8..87
    Sc = 3.2
    X0, Y0 = 600, 110

    def scr(u, z):
        d = 16640.0 / z
        return (X0 + (80 + 160 * u / z) * Sc, Y0 + (d - 8) * Sc)
    P.text((X0, 44), 'On the screen', 17, QUIET, True)
    P.dr.rectangle((X0 * SS, Y0 * SS, (X0 + 160 * Sc) * SS, (Y0 + 80 * Sc) * SS), outline=FAINT, width=SS)
    P.dr.polygon([(scr(*p)[0] * SS, scr(*p)[1] * SS) for p in quad], fill=(70, 62, 40))
    P.line([scr(*le) for le, _re in edges], CYAN, 2)
    P.line([scr(*re) for _le, re in edges], CYAN, 2)
    for n, (le, re) in enumerate(edges):
        P.line([scr(*le), scr(*re)], ORANGE if n in (QK, QK + 1) else FAINT, 2 if n in (QK, QK + 1) else 1)
        P.dot(scr(*le), CYAN, 4)
        P.dot(scr(*re), CYAN, 4)
        c = scr(*verts[n][:2])
        P.dot(c, INK, 4)
        P.text((c[0] - 4, c[1] + 4) if n else (c[0] - 6, c[1] - 4), str(n), 13, INK, True, anchor='ra' if n else 'rs')
    # one ground line through the shaded piece: its span
    a, b = scr(*quad[0]), scr(*quad[3])
    ly = (a[1] + b[1]) / 2
    xl = a[0] + (b[0] - a[0]) * (ly - a[1]) / (b[1] - a[1])
    c_, d_ = scr(*quad[1]), scr(*quad[2])
    xr = c_[0] + (d_[0] - c_[0]) * (ly - c_[1]) / (d_[1] - c_[1])
    P.line([(X0, ly), (X0 + 160 * Sc, ly)], PINK, 1, dash=3)
    P.line([(xl, ly), (xr, ly)], PINK, 3)
    P.text((X0 + 160 * Sc + 8, ly - 9), 'one line', 14, PINK)
    P.text((X0 + 160 * Sc + 8, ly + 9), 'its span', 14, PINK)
    y = Y0 + 80 * Sc + 46
    for t, col in (('Each vertex (white) is a point on the centre line. The game projected the', QUIET),
                   ('road\'s two edges there (blue): the cross-bar is the road\'s width at that point.', QUIET),
                   ('Two neighbouring vertices give four edge points, and the road between them', ORANGE),
                   ('is the four-sided shape they enclose (shaded). Walking its two sides down', ORANGE),
                   ('the screen gives every line it crosses a left and a right x (pink).', PINK)):
        P.text((X0 - 40, y), t, 15, col)
        y += 22
    P.done(OUT + 'f2-quads.png')


FIGS = {'scan': fig_scan, 'ground': fig_ground, 'blinds': fig_blinds, 'whatif': fig_whatif, 'pipeline': fig_pipeline, 'bytes': fig_bytes, 'frametime': fig_frametime, 'clip': fig_clip, 'library': fig_library, 'spacetime': fig_spacetime, 'versus': fig_versus, 'camera': fig_camera, 'state': fig_state, 'outline': fig_outline, 'quads': fig_quads}

if __name__ == '__main__':
    names = sys.argv[1:] or list(FIGS)
    for n in names:
        FIGS[n]()
