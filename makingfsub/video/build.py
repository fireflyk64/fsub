#!/usr/bin/env python3
"""Build the F-Sub video from script.md: the race, then how it works.

    python3 build.py --plan              the timeline, beat by beat (no rendering)
    python3 build.py                     the video -> ~/Videos/fsub/fsub-how-it-works.mp4 (+ .srt, .talk.md, .chapters.txt)
    python3 build.py --guide             the same with the narration on screen, word by word at the voice's pace:
                                         a read-along for practising the read (-guide.mp4)
    python3 build.py --only scan,vram    render only these beats (to look at them), into the segment cache

Every beat lasts as long as its narration: the recorded clip voice/<id>.wav when there is one, otherwise the words
at WPM (script.py, the Wing Commander walkthrough's parser and timing; set FSUBVID_WPM).  The race is one planned
race (race.cjs) replayed in grey and in colour (~/.cache/fsubvideo/race/), at 60 pictures a second, one game frame
a video frame.  Needs ffmpeg, numpy, Pillow, and ~/dev/dosbox3d/walkthrough (WALKTHROUGH=dir) for script.py.
"""
import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import wave
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
MAKING = HERE.parent
os.environ.setdefault("WCWALK_WPM", os.environ.get("FSUBVID_WPM", "190"))
sys.path.insert(0, os.environ.get("WALKTHROUGH", str(Path.home() / "dev/dosbox3d/walkthrough")))
import script  # noqa: E402  (the walkthrough's: parse, durations, cue times)

W, H, FPS = 1920, 1080, 60
CACHE = Path(os.environ.get("FSUBVID_CACHE", Path.home() / ".cache/fsubvideo"))
RACE = CACHE / "race"
SEG = CACHE / "seg"
GB_FPS = 4194304 / 70224

BG = (20, 22, 26)
PANEL = (30, 33, 39)
INK = (230, 232, 236)
QUIET = (150, 158, 170)
FAINT = (70, 76, 86)
ORANGE = (255, 166, 48)
CYAN = (64, 208, 255)
YELLOW = (255, 204, 34)
GREEN = (125, 220, 111)

COLOUR = int(os.environ.get("FSUBVID_COLOUR", "3"))      # the hour the race turns to: 1 MORNING .. 4 EVENING
FADE = 1.5                                               # seconds of grey to colour, from the line that ends lap 1
SCALE = 7                                                # the game screen: 160 x 144 at 7 = 1120 x 1008
GX, GY = (W - 160 * SCALE) // 2, (H - 144 * SCALE) // 2


@lru_cache(None)
def font(size, kind="body"):
    files = {"body": "/usr/share/fonts/opentype/inter/Inter-Regular.otf",
             "semi": "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf",
             "bold": "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
             "black": "/usr/share/fonts/opentype/inter/Inter-Black.otf",
             "mono": "/usr/share/fonts/truetype/noto/NotoSansMono-Regular.ttf",
             "monob": "/usr/share/fonts/truetype/noto/NotoSansMono-Bold.ttf"}
    return ImageFont.truetype(files[kind], int(size))


def ease(u):
    return 0.0 if u <= 0 else 1.0 if u >= 1 else u * u * (3 - 2 * u)


# ---------------------------------------------------------------------------------------------------------------------
# The game's menu font, for titles (as share.py: it has no J, Q or digits; Z drawn by hand)
_MENU = np.array(Image.open(MAKING.parent / "fsub2/design/art/menu_font.png").convert("L"))[::4, ::4] < 128
_ROWS = [" ABCDEFGHIKLM", "NOPRSTUVWXY>-"]
_Z = [".#####..", ".....#..", "....#...", "...#....", "..#.....", ".#......", ".#####..", "........"]


def glyph(c):
    if c == "Z":
        return np.array([[ch == "#" for ch in r] for r in _Z])
    for r, row in enumerate(_ROWS):
        if c in row:
            k = row.index(c)
            return _MENU[r * 8:(r + 1) * 8, k * 8:(k + 1) * 8]
    return np.zeros((8, 8), bool)


def menu_text(dr, s, x, y, scale, col, anchor="l"):
    w = 8 * scale * len(s) - scale
    if anchor == "m":
        x -= w // 2
    for n, c in enumerate(s):
        g = glyph(c)
        for gy, gx in zip(*np.nonzero(g)):
            px, py = x + (n * 8 + gx) * scale, y + gy * scale
            dr.rectangle((px, py, px + scale - 1, py + scale - 1), fill=col)
    return w


# ---------------------------------------------------------------------------------------------------------------------
# The race: frames and states of each paint
class Paint:
    def __init__(self, name):
        self.dir = RACE / name
        self.states = json.load(open(self.dir / "states.json"))
        self.n = len(self.states)
        self._frames = None

    @property
    def frames(self):
        if self._frames is None:
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(self.dir / "video.mkv"), "-f", "rawvideo",
                                  "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
            self._frames = np.frombuffer(raw, np.uint8).reshape(-1, 144, 160, 3)
        return self._frames

    def frame(self, f):
        return self.frames[max(0, min(f, len(self.frames) - 1))]


@lru_cache(None)
def paint(name):
    return Paint(name)


def race_events(states):
    ev = {}
    for i, s in enumerate(states):
        if "go" not in ev and i and states[i - 1]["st"] == 1 and s["st"] == 0:
            ev["go"] = i
        if i and s["lap"] != states[i - 1]["lap"] and s["st"] == 0:
            ev.setdefault("lap%d" % s["lap"], i)
        if "flag" not in ev and s["st"] == 2:
            ev["flag"] = i
        if "jump" not in ev and s.get("air") and s["lap"] >= 2:
            ev["jump"] = i
    n = len(states)            # (a race cut short, for trying the build: stand-ins)
    for k, back in (("lap2", 900), ("lap3", 600), ("flag", 300), ("jump", 700)):
        ev.setdefault(k, n - back)
    return ev


def race_at(name, ev):
    """'lap2+6' -> frame."""
    m = re.fullmatch(r"([a-z]+\d*)([+-][\d.]+)?", name)
    return ev[m.group(1)] + int(round(float(m.group(2) or 0) * FPS))


# ---------------------------------------------------------------------------------------------------------------------
# Timeline
def timeline(beats):
    """Every beat's start and length, with race beats running on to their `until`."""
    grey = paint("grey")
    ev = race_events(grey.states)
    natural = {}
    for _ in range(3):
        d = script.durations(beats, natural)
        cursor = 0
        for row in d:
            b = row["beat"]
            r = b.directive("race")
            if not r:
                continue
            kw = r[2]
            if "from" in kw:
                cursor = race_at(kw["from"], ev)
                if "at" in kw:                      # `from` lands on that cue: the jump as the voice reaches it
                    cursor -= int(round(row["cues"].get(kw["at"].strip("{}"), 0.0) * FPS))
            row["race0"] = cursor
            if "until" in kw:
                natural[b.id] = max(0.0, (race_at(kw["until"], ev) - cursor) / FPS)
            cursor += int(round(row["dur"] * FPS))
    t = 0.0
    for row in d:
        row["start"] = t
        row["frames"] = int(round(row["dur"] * FPS))
        t += row["frames"] / FPS
    return d, ev


# ---------------------------------------------------------------------------------------------------------------------
# Pictures
def blank():
    return Image.new("RGB", (W, H), BG)


def chapter_tag(dr, text):
    if text:
        dr.text((40, 26), text.upper(), font=font(22, "semi"), fill=QUIET)


def game_layer(im, rgb, x=GX, y=GY, scale=SCALE):
    pic = Image.fromarray(np.ascontiguousarray(rgb)).resize((160 * scale, 144 * scale), Image.NEAREST)
    im.paste(pic, (x, y))


def dmg_tint(rgb):
    """The grey screen as the original Game Boy's green LCD (for the shot of it)."""
    shades = np.array([[15, 56, 15], [48, 98, 48], [139, 172, 15], [155, 188, 15]], np.float32)
    lum = rgb.astype(np.float32).mean(axis=2) / 255.0
    k = np.clip(np.round(lum * 3), 0, 3).astype(int)
    return shades[k].astype(np.uint8)


def callouts(states):
    """What a viewer might miss, as it happens: places gained, boosts, jumps, laps, the finish."""
    out = []
    settled, since, last = states[0]["place"], 0, states[0]["place"]
    for i in range(1, len(states)):
        a, b = states[i - 1], states[i]
        # a place counts once it has held for half a second; a run of passes is one callout
        if b["place"] != last:
            last, since = b["place"], i
        elif i - since == 30 and b["st"] == 0 and last < settled:
            out.append((since, "P%d  >  P%d" % (settled, last), GREEN))
        if i - since >= 30:
            settled = last
        if b["boost"] > a["boost"] + 2 and a["boost"] < 4:
            what = "BOOST" if "U" in a["k"] + b["k"] else "BRAKE BOOST" if a["charge"] else "BOOST PAD"
            out.append((i, what, YELLOW))
        if b["air"] and not a["air"]:
            out.append((i, "JUMP", CYAN))
        if b["lap"] != a["lap"] and b["st"] == 0:
            out.append((i, "FINAL LAP" if b["lap"] == 3 else "LAP %d" % b["lap"], INK))
        if b["st"] == 2 and a["st"] != 2:
            out.append((i, "FINISH: P%d" % b["place"], YELLOW))
    out.sort()
    # a kind of boost says itself a few times, not every time
    seen, keep = {}, []
    for f, text, col in out:
        if "BOOST" in text:
            k = (text, f // 1900)                   # (about a lap)
            seen[k] = seen.get(k, 0) + 1
            if seen[k] > 2 or any(text == t and f - g < 8 * FPS for g, t, _ in keep):
                continue
        keep.append((f, text, col))
    return keep


class Race:
    def __init__(self, row, kw, chapter, ev):
        self.calls = callouts(paint("grey").states) if row["beat"].directive("caption") else []
        self.r0 = row["race0"]
        self.kw = kw
        self.chapter = chapter
        self.ev = ev
        self.paintname = kw.get("paint", "colour")
        self.fade_at = ev["lap2"]

    def frame(self, i, t):
        f = int(i * float(self.kw.get("speed", 1)))
        if "loop" in self.kw:                       # the same few seconds again and again (the jump)
            f %= int(float(self.kw["loop"]) * FPS)
        f += self.r0
        grey = paint("grey").frame(f)
        if self.kw.get("rom") == "dmg":
            rgb = paint("dmg").frame(f)
        elif self.paintname == "grey" and f < self.fade_at:
            rgb = grey
        else:
            col = paint("c%d" % COLOUR).frame(f)
            # grey until the line that ends lap 1, then the dissolve, whichever beat that falls in
            u = ease((f - self.fade_at) / (FADE * FPS)) if self.paintname in ("grey", "fade") else 1.0
            rgb = col if u >= 1 else (grey * (1 - u) + col * u).astype(np.uint8)
        im = blank()
        game_layer(im, rgb)
        dr = ImageDraw.Draw(im)
        chapter_tag(dr, self.chapter)
        shown = [c for c in self.calls if 0 <= f - c[0] < 3 * FPS][-5:]
        for n, (f0, text, col) in enumerate(reversed(shown)):
            age = (f - f0) / FPS
            u = min(1.0, age / 0.15) * (1 - ease((age - 2.4) / 0.6))
            c = tuple(int(BG[k] + (col[k] - BG[k]) * u) for k in range(3))
            x = GX + 160 * SCALE + 36 + int(30 * (1 - min(1.0, age / 0.2)))
            dr.text((x, GY + 40 + n * 60), text, font=font(36, "bold"), fill=c)
        return im


def fit_box(box, aw, ah):
    """Grow box (x0, y0, x1, y1) to the aspect aw:ah about its centre."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if w / h < aw / ah:
        nw = h * aw / ah
        x0, x1 = x0 - (nw - w) / 2, x1 + (nw - w) / 2
    else:
        nh = w * ah / aw
        y0, y1 = y0 - (nh - h) / 2, y1 + (nh - h) / 2
    return x0, y0, x1, y1


AREA = (60, 80, W - 60, H - 60)          # where figures go (the chapter tag above)


class Still:
    def __init__(self, path, views, row, chapter):
        self.src = Image.open(path).convert("RGB")
        self.chapter = chapter
        self.keys = []
        sw, sh = self.src.size
        aw, ah = AREA[2] - AREA[0], AREA[3] - AREA[1]
        for v in views:
            box, _, at = v.partition("@")
            box = (0, 0, sw, sh) if box == "all" else tuple(float(x) for x in box.split(","))
            if at.startswith("{"):
                t = row["cues"].get(at.strip("{}"), 0.0)
            elif at.endswith("s"):
                t = float(at[:-1])
            else:
                t = float(at or 0) * row["dur"]
            self.keys.append((t, fit_box(box, aw, ah)))
        if not self.keys:
            self.keys = [(0.0, fit_box((0, 0, sw, sh), aw, ah))]
        self.keys.sort()

    def box(self, t):
        k = self.keys
        if t <= k[0][0]:
            return k[0][1]
        for (t0, b0), (t1, b1) in zip(k, k[1:]):
            if t < t1:
                u = ease((t - t0) / min(0.9, t1 - t0)) if t > t0 else 0.0
                return tuple(a + (b - a) * u for a, b in zip(b0, b1))
        return k[-1][1]

    def frame(self, i, t):
        key = (id(self.src), tuple(round(v, 1) for v in self.box(t)))
        if getattr(self, "_key", None) == key:
            return self._im.copy()
        im = self._draw(t)
        self._key, self._im = key, im
        return im.copy()

    def _draw(self, t):
        x0, y0, x1, y1 = self.box(t)
        aw, ah = AREA[2] - AREA[0], AREA[3] - AREA[1]
        k = aw / (x1 - x0)
        sw, sh = self.src.size
        # the part of the figure on screen (the box may reach past the figure: that is background)
        cx0, cy0, cx1, cy1 = max(0, x0), max(0, y0), min(sw, x1), min(sh, y1)
        im = blank()
        if cx1 > cx0 and cy1 > cy0:
            part = self.src.resize((max(1, round((cx1 - cx0) * k)), max(1, round((cy1 - cy0) * k))),
                                   Image.LANCZOS, box=(cx0, cy0, cx1, cy1))
            im.paste(part, (round(AREA[0] + (cx0 - x0) * k), round(AREA[1] + (cy0 - y0) * k)))
        chapter_tag(ImageDraw.Draw(im), self.chapter)
        return im


class Gif:
    def __init__(self, path, row, kw, chapter):
        src = Image.open(path)
        self.frames, self.ends = [], []
        t = 0.0
        for k in range(src.n_frames):
            src.seek(k)
            self.frames.append(src.convert("RGB"))
            t += (src.info.get("duration", 100) or 100) / 1000.0
            self.ends.append(t)
        if kw.get("fit", "own") == "beat":
            k = row["dur"] / t
            self.ends = [e * k for e in self.ends]
        self.still = Still(path, [], row, chapter)
        self.chapter = chapter

    def frame(self, i, t):
        k = next((n for n, e in enumerate(self.ends) if t < e), len(self.frames) - 1)
        self.still.src = self.frames[k]
        return self.still.frame(i, t)


class Clip:
    def __init__(self, path, row, kw, chapter):
        t0 = float(kw.get("from", 0))
        self.loop = "loop" in kw                # a clip made to loop (the sweep): all of it, again and again
        span = [] if self.loop else ["-t", "%.2f" % (row["dur"] + 0.5)]
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t0)] + span + ["-i", str(path),
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                "stream=width,height,r_frame_rate", "-of", "json", str(path)],
                               capture_output=True, text=True).stdout
        s = json.loads(probe)["streams"][0]
        self.w, self.h = s["width"], s["height"]
        num, den = s["r_frame_rate"].split("/")
        self.fps = float(num) / float(den)
        self.data = np.frombuffer(raw, np.uint8).reshape(-1, self.h, self.w, 3)
        self.t0 = 0.0                       # (decoded from `from` on)
        self.still = Still(path.with_name(path.stem + "-poster.png") if path.with_name(path.stem + "-poster.png").exists()
                           else MAKING / "img/f2-versus-poster.png", [], row, chapter)

    def frame(self, i, t):
        k = int((self.t0 + t) * self.fps)
        k = k % len(self.data) if self.loop else min(len(self.data) - 1, k)
        self.still.src = Image.fromarray(self.data[k])
        self.still.keys = [(0.0, fit_box((0, 0, self.w, self.h), AREA[2] - AREA[0], AREA[3] - AREA[1]))]
        return self.still.frame(i, t)


class Card:
    def __init__(self, title, sub, chapter, backdrop=None):
        self.title, self.sub = title, sub
        self.backdrop = backdrop

    def frame(self, i, t):
        im = blank()
        if self.backdrop is not None:
            im.paste(self.backdrop, (0, 0))
        dr = ImageDraw.Draw(im)
        u = ease(t / 0.5)
        if re.fullmatch(r"[A-Z \->]+", self.title) and len(self.title) <= 22:
            scale = min(12, (W - 200) // (8 * len(self.title)))
            menu_text(dr, self.title, W // 2, H // 2 - 4 * scale - 40 + int(20 * (1 - u)), scale, YELLOW, "m")
        else:
            dr.text((W // 2, H // 2 - 50), self.title, font=font(84, "bold"), fill=YELLOW, anchor="mm")
        dr.text((W // 2, H // 2 + 70), self.sub, font=font(40, "body"), fill=INK, anchor="mm")
        return im


def card_backdrop():
    """A dimmed, blurred race frame behind the cards."""
    f = paint("c%d" % COLOUR).frame(race_events(paint("grey").states)["lap3"] + 200)
    im = Image.fromarray(np.ascontiguousarray(f)).resize((W, int(W * 144 / 160)), Image.NEAREST).crop((0, 0, W, H))
    im = im.filter(ImageFilter.GaussianBlur(18))
    return Image.blend(blank(), im, 0.22)


# ---------------------------------------------------------------------------------------------------------------------
# The read-along (--guide): the beat's words at the bottom, the one being said lit
def word_spans(row):
    beat = row["beat"]
    words = beat.text.split()
    times = script.word_times(beat)
    if all(x is None for x in times):
        # spread by the estimate, as script.cue_times does
        est = [script.estimate_speech(" ".join(words[:k + 1])) for k in range(len(words))]
        total = est[-1] if est else 1.0
        sp = row["speech"]
        out, prev = [], 0.0
        for e in est:
            out.append((row["lead"] + sp * prev / total, row["lead"] + sp * e / total))
            prev = e
        return words, out
    return words, [(row["lead"] + a, row["lead"] + b) if a is not None else None for a, b in
                   [(x if x else (None, None)) for x in times]]


def guide_overlay(im, row, t):
    words, spans = word_spans(row)
    if not words:
        return im
    cur = max([k for k, s in enumerate(spans) if s and s[0] <= t] or [0])
    f = font(34, "semi")
    lines, line, wpx = [], [], 0
    for k, w in enumerate(words):
        ww = f.getlength(w + " ")
        if line and wpx + ww > W - 240:
            lines.append(line)
            line, wpx = [], 0
        line.append(k)
        wpx += ww
    if line:
        lines.append(line)
    which = next(n for n, l in enumerate(lines) if cur in l)
    show = lines[which:which + 2]
    over = Image.new("RGBA", (W, 130), (0, 0, 0, 185))
    im.paste(over, (0, H - 130), over)
    dr = ImageDraw.Draw(im)
    for n, l in enumerate(show):
        x = 120
        for k in l:
            col = YELLOW if k == cur else INK if k < cur else QUIET
            dr.text((x, H - 112 + n * 50), words[k], font=f, fill=col)
            x += f.getlength(words[k] + " ")
    return im


# ---------------------------------------------------------------------------------------------------------------------
def renderer(row, chapter, ev):
    b = row["beat"]
    for name, args, kw in b.directives:
        if name == "race":
            return Race(row, kw, chapter, ev)
        if name == "still":
            return Still(resolve(args[0]), args[1:], row, chapter)
        if name == "gif":
            return Gif(resolve(args[0]), row, kw, chapter)
        if name == "clip":
            return Clip(resolve(args[0]), row, kw, chapter)
        if name == "card":
            return Card(args[0], args[1] if len(args) > 1 else "", chapter, card_backdrop())
    return Card("", "", chapter)


def resolve(p):
    for base in (HERE, MAKING):
        if (base / p).exists():
            return base / p
    raise FileNotFoundError(p)


def seg_key(row, guide):
    b = row["beat"]
    h = hashlib.sha1()
    h.update(repr((b.directives, b.text, row["dur"], row.get("race0"), sorted(row["cues"].items()), guide,
                   COLOUR, row.get("chapter"), SCALE)).encode())
    for name, args, _ in b.directives:
        if name in ("still", "gif", "clip"):
            p = resolve(args[0])
            h.update(str(p.stat().st_mtime).encode())
    if b.directive("race"):
        for n in ("grey", "c%d" % COLOUR):
            h.update(str((RACE / n / "states.json").stat().st_mtime).encode())
    return h.hexdigest()[:16]


def render_beat(job):
    row, ev, guide, out, fast = job
    r = renderer(row, row["chapter"], ev)
    tmp = str(out) + ".tmp.mp4"
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H),
                           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast" if fast else "medium",
                           "-crf", "18", "-pix_fmt", "yuv420p", "-g", "120", tmp], stdin=subprocess.PIPE)
    for i in range(row["frames"]):
        t = i / FPS
        im = r.frame(i, t)
        if guide:
            im = guide_overlay(im, row, t)
        ff.stdin.write(im.tobytes())
    ff.stdin.close()
    ff.wait()
    os.replace(tmp, out)
    return row["beat"].id


# ---------------------------------------------------------------------------------------------------------------------
# Sound: the race's own (music and the car) under the race; the voice; nothing else yet
RATE = 44100


def read_wav(path):
    with wave.open(str(path)) as w:
        n, ch, sw, rate = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(n)
    if sw == 1:
        a = (np.frombuffer(raw, np.uint8).astype(np.float32) - 128) / 128
    else:
        a = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    a = a.reshape(-1, ch)
    if ch == 1:
        a = np.repeat(a, 2, axis=1)
    if rate != RATE:
        x = np.arange(0, len(a), rate / RATE)
        a = np.stack([np.interp(x, np.arange(len(a)), a[:, c]) for c in range(2)], axis=1)
    return a


def ramp(mask, secs):
    """A 0..1 envelope from a bool mask, eased over `secs` at each change."""
    n = max(1, int(secs * RATE))
    k = np.ones(n, np.float32) / n
    return np.convolve(mask.astype(np.float32), k, mode="same")


def mix(rows, ev, total):
    """The voice; under it the race's own sound on race beats, and a track's song between them."""
    n_out = int(total * RATE) + RATE
    voice = np.zeros((n_out, 2), np.float32)
    voiced = np.zeros(n_out, bool)
    for row in rows:
        b = row["beat"]
        s0 = int(row["start"] * RATE)
        at = s0 + int(row["lead"] * RATE)
        vp = script.voice_path(b)
        if vp:
            v = read_wav(vp)
            m = min(len(v), n_out - at)
            voice[at:at + m] += v[:m]
            voiced[at:at + m] = True
        elif row["speech"]:
            voiced[at:at + int(row["speech"] * RATE)] = True
    spr = RATE / FPS          # samples a frame (race.cjs makes the sound at the rate that keeps it in step)
    game = np.zeros((n_out, 2), np.float32)
    in_race = np.zeros(n_out, bool)
    sources = {}
    for row in rows:
        r = row["beat"].directive("race")
        if not r or float(r[2].get("speed", 1)) != 1 or "loop" in r[2]:
            continue
        name = "dmg" if r[2].get("rom") == "dmg" else "grey"
        if name not in sources:
            a_ = read_wav(RACE / name / "audio.wav")
            sources[name] = a_ - a_.mean(axis=0)
        src = sources[name]
        s0 = int(row["start"] * RATE)
        g0 = int(row["race0"] * spr)
        m = max(0, min(int(row["frames"] / FPS * RATE), len(src) - g0, n_out - s0))
        game[s0:s0 + m] = src[g0:g0 + m]
        in_race[s0:s0 + m] = True
    bed = np.zeros((n_out, 2), np.float32)
    music = CACHE / "music/audio.wav"
    if music.exists():
        song = read_wav(music)
        song -= song.mean(axis=0)
        song = song[int(4 * RATE):]                  # (past the countdown's beeps)
        reps = int(np.ceil(n_out / len(song)))
        song = np.tile(song, (reps, 1))[:n_out]
        bed = song
    race_env = ramp(in_race, 0.6)[:, None]
    duck = ramp(voiced, 0.25)[:, None]
    out = voice * 1.0
    out += game * race_env * (0.85 - 0.55 * duck)
    out += bed * (1 - race_env) * (0.30 - 0.16 * duck)
    peak = np.abs(out).max() or 1.0
    out *= min(1.0, 0.89 / peak)
    return out


def write_wav(path, a):
    a = (np.clip(a, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(a.tobytes())


def mmss(t):
    return "%d:%02d" % (int(t) // 60, int(t) % 60)


def srt_time(t):
    return "%02d:%02d:%02d,%03d" % (int(t) // 3600, int(t) // 60 % 60, int(t) % 60, int(t * 1000) % 1000)


def papers(rows, out):
    base = str(out)[:-4]
    with open(base + ".chapters.txt", "w") as f:
        seen = set()
        for row in rows:
            ch = row["beat"].directive("chapter")
            if ch and ch[1][0] not in seen:
                seen.add(ch[1][0])
                f.write("%s %s\n" % (mmss(row["start"]), ch[1][0]))
    with open(base + ".srt", "w") as f:
        n = 0
        for row in rows:
            words, spans = word_spans(row)
            if not words:
                continue
            # a caption a sentence (or 14 words)
            k = 0
            while k < len(words):
                j = k
                while j < len(words) - 1 and j - k < 13 and not re.search(r"[.!?:]$", words[j]):
                    j += 1
                a = spans[k] or (0, 0)
                z = spans[j] or a
                n += 1
                f.write("%d\n%s --> %s\n%s\n\n" % (n, srt_time(row["start"] + a[0]), srt_time(row["start"] + z[1]),
                                                   " ".join(words[k:j + 1])))
                k = j + 1


def talk_track(rows, out):
    """The read: every beat's words, with its seconds and the pace it needs."""
    path = str(out)[:-4] + "-READ.md"
    with open(path, "w") as f:
        f.write("# F-Sub: the read\n\nRead each paragraph as one breath-group, a short breath between them. "
                "The seconds are what the picture gives the words at %s words a minute.\n\n" % script.WPM)
        part = None
        for row in rows:
            b = row["beat"]
            if b.part != part:
                part = b.part
                f.write("\n## %s\n\n" % part)
            if not b.text:
                continue
            n = len(b.text.split())
            f.write("**%s** (%s, %.1f s, %d words)\n\n" % (b.id, mmss(row["start"]), row["speech"], n))
            for k in range(len(b.lines)):
                f.write(script.with_cues(b, k, "▸") + "\n\n")
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--guide", action="store_true")
    ap.add_argument("--only")
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    beats = script.parse(str(HERE / "script.md"))
    rows, ev = timeline(beats)
    chapter = ""
    for row in rows:
        ch = row["beat"].directive("chapter")
        if ch:
            chapter = ch[1][0]
        row["chapter"] = chapter
    total = sum(r["frames"] for r in rows) / FPS
    if a.plan:
        words = sum(len(r["beat"].text.split()) for r in rows)
        print("race events (frames): %s" % ev)
        for row in rows:
            b = row["beat"]
            print("%-10s %6s  %5.1f s  speech %5.1f%s  %s" % (b.id, mmss(row["start"]), row["dur"], row["speech"],
                  " rec" if row["recorded"] else "", b.visual()[0] + " " + " ".join(b.visual()[1][:1])))
        print("total %s (%d words, %.0f a minute of speech)" % (mmss(total), words,
              words / (sum(r["speech"] for r in rows) / 60)))
        return
    SEG.mkdir(parents=True, exist_ok=True)
    out = Path(os.path.expanduser(script.SETTINGS.get("out", ["~/Videos/fsub/fsub-how-it-works.mp4"])[0]))
    if a.guide:
        out = out.with_name(out.stem + "-guide.mp4")
    out.parent.mkdir(parents=True, exist_ok=True)
    only = set(a.only.split(",")) if a.only else None
    jobs, segs = [], []
    for row in rows:
        p = SEG / ("%s-%s.mp4" % (row["beat"].id, seg_key(row, a.guide)))
        segs.append(p)
        if (only is None or row["beat"].id in only) and not p.exists():
            jobs.append((row, ev, a.guide, p, a.fast))
    for name in ("grey", "c%d" % COLOUR):       # (load the race once, before the workers fork)
        paint(name).frames
    with ProcessPoolExecutor(a.jobs) as pool:
        for bid in pool.map(render_beat, jobs):
            print("rendered", bid, flush=True)
    if only:
        return
    lst = SEG / "concat.txt"
    lst.write_text("".join("file '%s'\n" % p for p in segs))
    wav = SEG / "mix.wav"
    write_wav(wav, mix(rows, ev, total))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(wav),
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
                    "-movflags", "+faststart", str(out)], check=True)
    papers(rows, out)
    print("wrote", out, mmss(total), "| read:", talk_track(rows, out))


if __name__ == "__main__":
    main()
