"""Build the MMC3 cartridge's tables and tiles without the MMC5 road assets."""
from pathlib import Path
import sys

import numpy as np

import gen_screen as screen
import nesfin as F
import nesroad as R
from nesroadgen import exact_spans

OUT = Path(sys.argv[1])
BANK = 8192


def course_data(track):
    # Four 8 KiB banks per lap. Each 64-byte record has 17 centre points,
    # one every eight scanlines plus an endpoint, and their forward slopes.
    course = R.gb.Course(track)
    lines = np.arange(6, 71, 4)
    rows = []
    for s in range(0, R.LAP, 32):
        edges = np.array(exact_spans(course, s, 0, lines=lines))
        x = edges.mean(axis=0)
        # Continue the last visible bend to the horizon.
        for i in reversed(range(len(x) - 1)):
            if not np.isfinite(x[i]):
                x[i] = x[i+1]
        rows.append(np.rint(x).clip(-96, 352).astype(int))
    x = np.array(rows)
    # Far intersections can jump between bends. Smooth those samples
    # along the lap, then bound the lateral slope towards the horizon.
    for i in range(5):
        radius = 5 - i
        x[:, i] = np.rint(np.mean([np.roll(x[:, i], j)
                                  for j in range(-radius, radius+1)], axis=0))
    for i in reversed(range(len(lines)-1)):
        x[:, i] = x[:, i].clip(x[:, i+1]-24, x[:, i+1]+24)
    dx = (np.roll(x, -1, axis=0) - x).clip(-127, 127)
    result = np.zeros((512, 64), dtype='u1')
    result[:, :51] = np.stack((x, x >> 8, dx + 128), axis=-1).reshape(512, 51)
    return result.tobytes()


def road_tiles():
    # A 512-pixel wide fan in the two internal nametables. All phases
    # use identical tile numbers so one R0 write animates an entire row.
    y, x = np.indices((128, 512))
    d = 6 + y / 2
    half = np.rint(1.625 * d).astype(int)
    r = np.abs(x - 255.5)
    frames = []
    for phase in range(4):
        verge = np.where(((x // 16 + phase) & 2) != 0, 1, 0)
        verge = np.where((x % 16 == 0) | (phase == 0), 0, verge)
        # Recessed windows and roof highlights on the passing blocks.
        windows = ((x % 4 < 2) & (x % 16 > 1) & (phase == 1))
        verge = np.where(windows & (verge == 1), 2, verge)
        verge = np.where((x % 16 == 1) & (phase == 3), 1, verge)
        px = np.where(r <= half, 2, verge)
        px = np.where(abs(r - half) < np.maximum(1, d // 18), 3 if phase & 2 else 0, px)
        px = np.where((r < d / 36) & (phase == 0), 3, px)
        frames.append(px)
    frames.append(np.zeros_like(x))  # the jumps over gaps
    ids = {}
    nt = np.zeros((16, 64), dtype='u1')
    for ty in range(16):
        for tx in range(64):
            key = tuple(F.tile_bytes(f[ty*8:ty*8+8, tx*8:tx*8+8]) for f in frames)
            nt[ty, tx] = ids.setdefault(key, len(ids))
    print("Road tiles per phase:", len(ids))
    assert len(ids) <= 128
    return nt, b''.join(b''.join(k[i] for k in ids).ljust(2048, b'\0') for i in range(5))


def main():
    tracks = R.gb.load_tracks()
    maps, road = road_tiles()
    pages, screens, coords, names, pals = screen.build(str(OUT))
    # R0: map and skyline, then road. R1: HUD and menu. R2..5: 8x16 sprites.
    tiles = (OUT / 'sprites.chr').read_bytes()
    tiles += pages[-1][:2048]
    tiles += b''.join(p[:2048] for p in pages[:-1])
    tiles = tiles.ljust(32768, b"\0") + road
    assert len(tiles) <= 65536
    (OUT / 'chr.bin').write_bytes(tiles.ljust(65536, b'\0'))
    data = b''.join(course_data(t) for t in tracks)
    assert len(data) == 20 * BANK
    info, display = bytearray(), bytearray()
    for t, track in enumerate(tracks):
        info += bytes(l * 3 & 255 for l in R.gb.chunk_levels(track))
        info += bytes(track['pace_per_chunk']) + bytes(F.GD.thing_table(track))
        info += bytes(v & 255 for v in track['wind_per_chunk'])
        info += bytes(v | (128 if ice else 0) for v, ice in
                      zip(track['scenery_per_chunk'], track.get('ice_per_chunk') or [0]*64))
        info += bytes(192) + coords[t]
        old = np.frombuffer(screens[t], dtype='u1')[:960].reshape(30, 32)
        assert old[:11].max() < 128
        for side in range(2):
            nt = np.zeros_like(old)
            nt[:5] = old[:5]
            nt[6:11] = old[[6, 6, 7, 8, 10]]
            nt[11:27] = maps[:, side*32:(side+1)*32]
            nt[27] = old[5] + 128
            display += nt.tobytes()
            # Palette 1 for the map and skyline, 2 for the glow, 0 for the road.
            display += bytes([0x55]*16 + [0x0a]*8 + [0]*40)
    data += info.ljust(BANK, b'\0')
    data += pals[:-8].ljust(BANK, b'\0')
    data += display.ljust(2*BANK, b'\0')
    assert len(data) == 24 * BANK
    (OUT / 'data.prg').write_bytes(data)
    names.update(DATA_BANKS=28, BANK_PALS=21, PalSets=0x8000, CHR_BAR=16,
                 TRACKS=5, D_TOP=6, D_END=70, LINES=64, SPLIT_SIX=64, HUD_AT=27*32+6)
    for k in names:
        if k.startswith('HUDT_') or k == 'FONT0':
            names[k] += 128
    (OUT / 'gen.inc').write_text(''.join(f'{k} = {v}\n' for k, v in names.items()))


if __name__ == '__main__':
    main()
