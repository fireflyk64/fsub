"""From the road's two edges on each line to what the screen is told: the ground's tiles in
bands, the scroll records, the stripes.  The tables, and the 6502's Finalize integer for
integer (after fsub2/tools/gen_data.py's finalize, palette_tables, flag_tables).

A record, for one pair of scanlines:
    nt    $2006's first write: the nametable (0 or 4: the left or right half of the picture)
    row   $2005: the picture's row the first scanline shows (the second shows the next row)
    x     $2005: the low eight bits of where the row sits
    lo    $2006's second write: (row & $38) << 2 | x >> 3
    bank  $512B: the 4 KB page of tiles: the band the row's tiles are in, and the stripes
"""
import os
import sys

import numpy as np

import nesground as NG
from nesroad import D_END, D_TOP, H, XO_OFF, gb

sys.path.insert(0, os.path.join(NG.FSUB2, "tools"))
os.environ.setdefault("PIC_MAX", "40")
import gen_data as GD  # noqa: E402  (the Game Boy's own strips of city, moon and grass)

LINES = D_END - D_TOP               # 64
STYLES = ("city", "moon", "grass")
ROW_W = [NG.W - 2 * NG.row_left(m) for m in range(NG.ROWS)]
ROW_MAX = 234                       # the last row a line is given (the rows after 235 are all road)
# The nearer lines are set every FOUR scanlines, not two: from line index QUAD_FROM on only
# the even lines have a record, and its three scanlines after the first show the next three
# rows of the picture.  (64: none.  The edges near the car are all but straight, and the
# line interrupt and the spans-to-scroll pass are a third of the machine.)
QUAD_FROM = int(os.environ.get("QUAD_FROM", "28"))
FULL_ROW = NG.FULL_ROW


# ----------------------------------------------------------------------------------------
# Tiles: the picture's 30 rows of tiles in bands of 256 tiles at most; a line's page is its
# band's, in the colours of its stripes
# ----------------------------------------------------------------------------------------
def tile_bytes(px):
    """An 8 x 8 block of values 0..3 -> 16 bytes, the NES's two planes."""
    lo = bytes(int("".join(str(v & 1) for v in row), 2) for row in px)
    hi = bytes(int("".join(str(v >> 1) for v in row), 2) for row in px)
    return lo + hi


class Ground:
    """One style's picture cut into tiles: .bands (first tile row of each), .tiles (per band,
    256 blocks of colour numbers), .map (30 x 64 tile numbers), .band_of (per tile row)."""

    def __init__(self, style):
        self.style = style
        px = NG.picture(style)
        self.px = px
        rows = [[px[ty * 8:ty * 8 + 8, tx * 8:tx * 8 + 8] for tx in range(64)] for ty in range(30)]
        # (grass: the four ways a cell the wind moves can be drawn are in its row's band too,
        # .wind[(ty, tx)] their tile numbers: NG.grass_variant)
        extra = [[] for _ in range(30)]
        self.wind = {}
        if style == "grass":
            for ty, tx in NG.grass_cells():
                extra[ty].append((tx, [NG.grass_variant(ty, tx, k) for k in range(4)]))
        self.bands, self.tiles, self.band_of = [], [], []
        self.map = np.zeros((30, 64), dtype=int)
        index = None
        for ty in range(30):
            blocks = rows[ty] + [b for _tx, bs in extra[ty] for b in bs]
            keys = [c.tobytes() for c in blocks]
            if index is None or len(set(index) | set(keys)) > 256:
                index = {}
                self.bands.append(ty)
                self.tiles.append([])
            for b, k in zip(blocks, keys):
                if k not in index:
                    index[k] = len(index)
                    self.tiles[-1].append(b)
            for tx in range(64):
                self.map[ty, tx] = index[keys[tx]]
            for tx, bs in extra[ty]:
                self.wind[ty, tx] = tuple(index[b.tobytes()] for b in bs)
                assert self.wind[ty, tx][NG.grass_calm(ty, tx)] == self.map[ty, tx], (ty, tx)
            self.band_of.append(len(self.bands) - 1)
        # the strips of the two sets of buildings (or pits, or tufts) and the pairs of shades
        # a line can have
        tabs, _data = GD.palette_tables(style)
        a, b = GD.depth_strip(style)
        self.c0 = GD.MOON_DUST if style == "moon" else 3
        self.raw = raw_tables(style)
        pairs = sorted({e for t in self.raw.values() for e in t})
        self.pairs = pairs
        self.pair_index = {p: i for i, p in enumerate(pairs)}

    def bad_row(self, m, n=2):
        """A row some of whose next n - 1 rows are in another band: a line of n scanlines
        cannot start on it."""
        last = min(m + n - 1, 239)
        return self.band_of[last // 8] != self.band_of[m // 8]

    def pages(self):
        """The 4 KB pages: for each band, for each pair of shades, its tiles in those shades.
        A pixel's value is the palette entry: entry n is shade 3 - n (0 the darkest).  (Values
        4..7, only in the grass's lit cells: entry value - 4 whatever the stripes.)"""
        out = []
        for tiles in self.tiles:
            for (sa, sb) in self.pairs:
                lut = np.array([3 - self.c0, 2, 3 - sa, 3 - sb, 0, 1, 2, 3])
                page = b"".join(tile_bytes(lut[t]) for t in tiles)
                out.append(page.ljust(4096, b"\0"))
        return out

    def nametables(self):
        """The two nametables (left and right half), 960 bytes of tiles + 64 of attributes."""
        return [bytes(self.map[:, h * 32:h * 32 + 32].flatten().tolist()) + bytes(64) for h in (0, 1)]


def raw_tables(style):
    """The Game Boy's six tables of a line's shades by distance: name -> 256 (shade A, shade B)."""
    a, b = GD.depth_strip(style)
    raw = {}
    for name, win in (("Near0", 1), ("Near1", 5), ("Near2", 11), ("Near3", 21)):
        sa, sb = GD.smooth(a, win), GD.smooth(b, win)
        raw[name] = [(sa[i], sb[i]) for i in range(256)]
    if style == "moon":
        def far(strip, i):
            return 3 if sum(v == 3 for v in strip[i * 16 % 256:i * 16 % 256 + 16]) >= 6 else GD.MOON_DUST
        raw["Far0"] = [(far(a, i), far(b, i)) for i in range(256)]
        raw["Far1"] = [(GD.MOON_DUST, far(b, i)) for i in range(256)]
    elif style == "grass":
        def far(strip, i):
            return min(2, strip[(i * 16 + 8) % 256])
        raw["Far0"] = [(far(a, i), far(b, i)) for i in range(256)]
        raw["Far1"] = [(max(1, far(a, i)), max(1, far(b, i + 1))) for i in range(256)]
    else:
        raw["Far0"] = [(3, 3) if i % 16 == 0 else (1, 2) for i in range(256)]
        raw["Far1"] = [(1, 2) if (i // 48) % 2 == 0 else (2, 3) for i in range(256)]
    return raw


# The Game Boy's bands of lines (first, last, table, coarse) on this screen's lines (a line
# here is 1.25 of its)
BANDS = [(6, 9, "Far1", True), (10, 20, "Far0", True), (21, 28, "Near3", False),
         (29, 39, "Near2", False), (40, 55, "Near1", False), (56, 69, "Near0", False)]
FAR_LINES = [d for lo, hi, _n, coarse in BANDS if coarse for d in range(lo, hi + 1)]
NEAR_LINES = [d for lo, hi, _n, coarse in BANDS if not coarse for d in range(lo, hi + 1)]
FAR_N, NEAR_N = len(FAR_LINES), len(NEAR_LINES)      # 15, 49


def stripe_rows(g):
    """For every distance driven: the index of the pair of shades of every line.  Far lines go
    by distance / 16, near lines by distance.  -> (256 rows of FAR_N, 256 rows of NEAR_N)."""
    band = {d: (name, coarse) for lo, hi, name, coarse in BANDS for d in range(lo, hi + 1)}

    def rows(lines):
        out = []
        for pos in range(256):
            row = []
            for d in lines:
                name, coarse = band[d]
                z = int(H / d + 0.5)
                row.append(g.pair_index[g.raw[name][(((z >> 4) if coarse else z) + pos) & 255]])
            out.append(row)
        return out

    return rows(FAR_LINES), rows(NEAR_LINES)


# ----------------------------------------------------------------------------------------
# Spans -> records
# ----------------------------------------------------------------------------------------
def finalize_tables(g):
    """ROWW[w], XB[w] by the road's width on the line (0..511): the row whose road is nearest
    that wide, and 256 - half that row's road, for a line of two scanlines and for one of four;
    then for each line the record of a line with no road on it, the road off the left and
    off the right."""
    out = []
    for n in (2, 4):
        ok = [m for m in range(ROW_MAX + 3 - n) if not g.bad_row(m, n)]
        roww, xb = [], []
        for w in range(512):
            m = min(ok, key=lambda i: (abs(ROW_W[i] - w), i))
            roww.append(m)
            xb.append(256 - ROW_W[m] // 2)
        out += [roww, xb]
    none = {"l": [], "r": []}
    for i, d in enumerate(range(D_TOP, D_END)):
        n = 4 if i >= QUAD_FROM else 2
        m = 2 * d - 1
        while g.bad_row(m, n):
            m -= 1
        vl = NG.void_left(m + n - 1)                      # the dark strip's first pixel
        gap = max(0, min(2 + d // 3, vl - 128))
        none["l"].append((m, (NG.W - vl + gap) & 511))    # the road just off the left edge
        none["r"].append((m, (vl - gap - 256) & 511))     # ... off the right
    return out[0], out[1], out[2], out[3], none


# A split screen (two players, src/split.s): each view is 96 scanlines for the one-player
# screen's 64 lines, 1.5 a line: records for lines 0, 2 .. 30 of three scanlines (rows m,
# m + 1, m + 2), then for lines 24, 28 .. 60 of six
SPLIT_SIX = 24                      # (lines from here: six scanlines)
SPLIT_LINES = list(range(0, SPLIT_SIX, 2)) + list(range(SPLIT_SIX, 64, 4))


def split_rows(i):
    """The scanlines (rows) of a split screen's record for line i."""
    return 3 if i < SPLIT_SIX else 6


def split_tables(g):
    """By the road's width: the row and x for a split screen's line of three scanlines and of
    six; and the no-road records by line."""
    out = []
    for n in (3, 6):
        ok = [m for m in range(ROW_MAX + 2 - n) if not g.bad_row(m, n)]
        roww, xb = [], []
        for w in range(512):
            m = min(ok, key=lambda i: (abs(ROW_W[i] - w), i))
            roww.append(m)
            xb.append(256 - ROW_W[m] // 2)
        out += [roww, xb]
    none = {"l": [], "r": []}
    for i, d in enumerate(range(D_TOP, D_END)):
        n = split_rows(i)
        m = 2 * d - 1
        while g.bad_row(m, n):
            m -= 1
        vl = NG.void_left(m + n - 1)
        gap = max(0, min(2 + d // 3, vl - 128))
        none["l"].append((m, (NG.W - vl + gap) & 511))
        none["r"].append((m, (vl - gap - 256) & 511))
    return out[0], out[1], out[2], out[3], none


def finalize_split(g, left, right, combos):
    """A split screen's view: a record for each of SPLIT_LINES.  The assembly's FinalizeSplit."""
    roww3, xb3, roww6, xb6, none = g.split
    out = []
    for i in SPLIT_LINES:
        roww, xb = (roww3, xb3) if i < SPLIT_SIX else (roww6, xb6)
        d = i + D_TOP
        l, r = left[d], right[d]
        lh, rh = l >> 8, r >> 8
        if lh < 3:
            if rh >= 4:
                m, x = FULL_ROW, 0
            elif rh < 3:
                m, x = none["l"][i]
            else:
                w = min(r - l, 511)
                m = roww[w]
                x = (256 + (256 - xb[w]) - (r & 255)) & 511
        elif lh >= 4 or r <= l:
            m, x = none["r"][i]
        else:
            w = min(r - l, 511)
            m = roww[w]
            x = (xb[w] - (l & 255)) & 511
        out.append(record(g, m, x, combos[i]))
    return out


def has_record(i):
    """Line index i (0..63) has a record of its own."""
    return i < QUAD_FROM or not (i - QUAD_FROM) & 1


def record(g, m, x, combo):
    return (4 if x & 256 else 0, m, x & 255, ((m & 0x38) << 2) | ((x & 255) >> 3),
            g.page0 + 16 * 0 + len(g.pairs) * g.band_of[m // 8] + combo)


def finalize(g, left, right, combos):
    """Spans (16-bit x by line) and each line's pair of shades -> the records (one for each
    line that has one: has_record).  The assembly's
    Finalize, integer for integer."""
    roww2, xb2, roww4, xb4, none = g.fin
    out = []
    for i, d in enumerate(range(D_TOP, D_END)):
        if not has_record(i):
            continue
        roww, xb = (roww4, xb4) if i >= QUAD_FROM else (roww2, xb2)
        l, r = left[d], right[d]
        lh, rh = l >> 8, r >> 8
        if lh < 3:
            if rh >= 4:
                m, x = FULL_ROW, 0
            elif rh < 3:
                m, x = none["l"][i]
            else:
                w = min(r - l, 511)
                m = roww[w]
                x = (256 + (256 - xb[w]) - (r & 255)) & 511
        elif lh >= 4:
            m, x = none["r"][i]
        elif r <= l:
            m, x = none["r"][i]
        else:
            w = min(r - l, 511)
            m = roww[w]
            x = (xb[w] - (l & 255)) & 511
        out.append(record(g, m, x, combos[i]))
    return out


# A gap in the road (OLD PORT, RING ROAD): its lines show the ground over again with no road,
# rows of the third nametable from GAP_ROW (tools/gen_screen.py), the line's own depth's row
GAP_ROW = 96


def gap_tables(g, split=False):
    """By line index: the gap row's nametable row, the band's first page, the road's half width
    when it runs straight ahead (split: for a split screen's lines of three and six)."""
    rows, base, half = [], [], []
    for i, d in enumerate(range(D_TOP, D_END)):
        n = split_rows(i) if split else 4 if i >= QUAD_FROM else 2
        m = 2 * d - 1
        while g.bad_row(m, n):
            m -= 1
        assert m + n - 1 < 18 * 8
        rows.append(GAP_ROW + m)
        base.append(g.page0 + len(g.pairs) * g.band_of[m // 8])
        half.append(min(int(round(2 * 84 * d / 52.0)), 255) >> 1)
    return rows, base, half


def gap_picture(g):
    """The ground's tile rows 0..17 with no road, 256 wide, as tools/gen_screen.py lays them out
    in the third nametable (colour numbers)."""
    out = np.zeros((18 * 8, 256), dtype=int)
    for ty in range(18):
        lo = min(NG.void_left(m) for m in range(ty * 8, ty * 8 + 8))
        n = max(1, lo // 8)
        rows = g.px[ty * 8:ty * 8 + 8]
        for k in range(16):
            for col, src in ((15 - k, n - 1 - k % n), (16 + k, 64 - n + k % n)):
                out[ty * 8:ty * 8 + 8, col * 8:col * 8 + 8] = rows[:, src * 8:src * 8 + 8]
    return out


def gap_scroll(g, recs, left, right, combos, gap, split=False):
    """finalize()'s records (split: finalize_split's) with a gap's (gap: (first line d, how
    many)) put in.  The assembly's GapScroll (after the Game Boy's gap_scroll)."""
    if not gap or not gap[1]:
        return recs
    rows, base, half = g.gaps_split if split else g.gaps
    out = list(recs)
    lines = SPLIT_LINES if split else [i for i in range(LINES) if has_record(i)]
    for k, i in enumerate(lines):
        d = i + D_TOP
        if not gap[0] <= d < gap[0] + gap[1]:
            continue
        l, r = left[d], right[d]
        if l >= 769:
            mid = (l + r) >> 1 if r < 1024 else l + half[i]
        elif 769 <= r < 1024:
            mid = r - half[i]
        else:
            mid = 128
        x = (128 - mid) & 255
        row = rows[i]
        out[k] = (8, row, x, ((row & 0x38) << 2) | (x >> 3), base[i] + combos[i])
    return out


_grounds = {}


def ground(style):
    """The style's Ground with its tables (.fin, .far, .near) and its first page (.page0)."""
    if style not in _grounds:
        page = 0
        for s in STYLES:
            g = Ground(s)
            g.page0 = page
            page += len(g.bands) * len(g.pairs)
            g.fin = finalize_tables(g)
            g.far, g.near = stripe_rows(g)
            g.gaps = gap_tables(g)
            g.gaps_split = gap_tables(g, True)
            g.split = split_tables(g)
            _grounds[s] = g
    return _grounds[style]


GROUND_OF = GD.GROUND_OF


def style_of(track):
    return GROUND_OF.get(track["skyline"], "city")


def combos(g, pos_far, pos_near):
    """The index of the pair of shades of each of the 64 lines, for the frame's two phases."""
    return g.far[pos_far & 255] + g.near[pos_near & 255]


if __name__ == "__main__":
    for s in STYLES:
        g = ground(s)
        print(s, "bands at tile rows", g.bands, [len(t) for t in g.tiles], "pairs", len(g.pairs),
              "pages", len(g.bands) * len(g.pairs), "from", g.page0)
