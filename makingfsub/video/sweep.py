"""The write-up's f2-sweep.gif (every heading at one spot: the camera from above and the picture it gets) made for the
video: drawn at twice the size and turned smoothly at 60 frames a second, one swing left and right that loops.
The gif steps 1.875 degrees a frame, 104 frames; stretched over a beat it played at about 4 a second.
usage: python3 sweep.py [SECONDS_A_SWING]   -> figs/v-sweep.mp4"""
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'f2'))
import figs                                      # noqa: E402  (chdirs to f2)
from figs import BG, INK, QUIET, ORANGE, TICKS, common, road, label, up, ref_render, topdown, run   # noqa: E402

PERIOD = float(sys.argv[1]) if len(sys.argv) > 1 else 9.0
AMP = 26 * 256                                   # +-26 steps of 1.875 degrees, as the gif; THETA is in 1/256 steps
FPS = 60
K = 2                                            # the gif's layout, twice the size
OUT = os.path.join(HERE, 'figs', 'v-sweep.mp4')


def main():
    track, f = figs.LIB
    r = run('t0')
    st = r.st[f - 1]
    pals = figs.f2lib.line_palettes(st, 'buf')
    course = common.Course(common.load_tracks()[track])
    si = (st['s'] >> 8) // common.S_STEP
    S = si * common.S_STEP * 256
    W, H = (300 + 24 + 480) * K, (60 + 300) * K
    n = int(round(PERIOD * FPS))
    ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (W, H),
                           '-r', str(FPS), '-i', '-', '-an', '-c:v', 'libx264', '-preset', 'slow', '-crf', '16',
                           '-pix_fmt', 'yuv420p', '-map_metadata', '-1', OUT], stdin=subprocess.PIPE)
    for i in range(n):
        th = int(round(AMP * math.sin(2 * math.pi * i / n)))
        rgb, p = ref_render(track, S, 0, th, pals)
        fr = figs.Image.new('RGB', (W, H), BG)
        dr = figs.ImageDraw.Draw(fr)
        fr.paste(topdown(course, si * common.S_STEP, th / 256 * common.STEP_RAD, size=300 * K), (0, 56 * K))
        fr.paste(up(rgb, 3 * K), (324 * K, (56 + 30) * K))
        for d in TICKS:
            y = (56 + 30) * K + (d - common.D_TOP) * 3 * K + K
            dr.line((310 * K, y, 322 * K, y), fill=ORANGE, width=2 * K)
            label(dr, (306 * K, y - 7 * K), str(common.HORIZON_Y + d), 11 * K, ORANGE, anchor='ra')
        label(dr, (0, 4 * K), 'heading %+6.2f° off the road' % (th / 256 * 1.875), 20 * K, INK, True, mono=True)
        label(dr, (0, 32 * K), 'from above: the camera and the ground it sees', 14 * K, QUIET)
        label(dr, (324 * K, 32 * K), 'picture for cell %+.2f°, turned %+.2f° by table'
              % ((p['cell'] - common.CELLS // 2) * 3.75, road.sub_delta(p['sub']) * 180 / math.pi), 14 * K, QUIET)
        ff.stdin.write(fr.tobytes())
    ff.stdin.close()
    ff.wait()
    print(OUT, W, H, n, 'frames', '%d KB' % (os.path.getsize(OUT) // 1024))


if __name__ == '__main__':
    main()
