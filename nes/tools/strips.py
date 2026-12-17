"""Projection strips for the two small viewports. Coordinates are in screen pixels."""
import numpy as np
import nesroad as R
from nesroadgen import exact_spans

# Split at depth lines 12, 20 and 30. Near strips repeat on many
# different bends, while distant strips also depend on the next bends.
# Four directories of 512 three-byte pointers fit each track's PRG bank.
CUTS = (0, 3, 7, 12, 32)


def samples(track):
    course = R.gb.Course(track)
    lines = [R.D_TOP + i for i in range(0, 64, 2)]
    raw = [exact_spans(course, s, 0, lines=lines) for s in range(0, R.LAP, 32)]
    return np.rint(np.nan_to_num(raw, nan=-500) + R.XO_OFF).astype(int).clip(384, 1407).transpose(0, 2, 1)


def pack(rom, tracks):
    data = bytearray()
    dirs = []
    cache = {}
    for t, track in enumerate(tracks):
        spans = samples(track)
        # Specialize the most common foreground (the opening straight).
        # Both edges and both slopes must match, including rounding.
        if t == 0:
            straight = spans[0]
            for j in range(12, 32):
                rom.const(f"StraightL{j}", int(straight[j, 0]))
                rom.const(f"StraightR{j}", int(straight[j, 1]))
        diff = np.roll(spans, -1, axis=0) - spans
        # A discontinuity at a bend is a cut. Never stretch an edge across the screen.
        delta = np.where(abs(diff) < 128, diff, 0)
        # Most edges are stationary. Tag moving edges in the high
        # coordinate byte so stationary edges need only two reads.
        high = (spans >> 8) | ((delta != 0) << 7)
        records = np.stack((spans, high, delta + 128), axis=-1).astype('u1')
        directory = []
        for first, end in zip(CUTS, CUTS[1:]):
            offsets = []
            for row in records[:, first:end]:
                key = row.tobytes()
                if key not in cache:
                    if len(data) % 8192 + len(key) > 8192:
                        data.extend(bytes(-len(data) % 8192))
                    cache[key] = len(data)
                    data.extend(key)
                offsets.append(cache[key])
            # A pointer in $8000-$9FFF has two spare high bits. Encode
            # how far from the camera the fixed-width projection applies.
            flags = np.zeros(len(offsets), dtype=int)
            if end == 32:
                for code, n in enumerate((8, 14, 20), 1):
                    same = (spans[:, -n:] == straight[-n:]) & (delta[:, -n:] == 0)
                    flags[same.all(axis=(1, 2))] = code << 5
            directory.extend((bytes((x >> 13) + len(rom.banks) + 128 for x in offsets),
                              bytes(x & 255 for x in offsets),
                              bytes(128 + ((x >> 8) & 31) + int(f) for x, f in zip(offsets, flags))))
        dirs.append(b''.join(directory))
    data.extend(bytes(-len(data) % 8192))
    assert len(data) <= 10 * 8192, "strip data exceeds the MMC5 PRG budget"
    rom.add("STRIPS", data)
    return dirs


def render(spans, s, a, theta):
    """Integer reference for SplitRoad, including the multiplier's rounding."""
    i = s // 8192 % 512
    diff = spans[(i + 1) % 512] - spans[i]
    delta = np.where(abs(diff) < 128, diff, 0)
    interp = spans[i] + (delta * ((s >> 5) & 254) >> 8)
    t = theta >> 6
    side = a >> 4
    rem = theta & 63
    start = (-58 * 67 * t >> 3) - 3 * side + 128 - (58 * 67 * rem + 256) // 512
    step = (2 * 67 * t >> 3) - side + (67 * rem + 128) // 256
    left, right = [0] * 128, [0] * 128
    for j, (l, r) in enumerate(interp.tolist()):
        d = R.D_TOP + j * 2
        dx = (start + step * j) >> 8
        left[d], right[d] = l + dx, r + dx
    return left, right
