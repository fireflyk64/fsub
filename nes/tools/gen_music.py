#!/usr/bin/env python3
"""The Game Boy game's songs (fsub2/design/sound/*.uge, hUGETracker) as data for the NES's
music driver (src/music.s), and the driver's tables.

    gen_music.py            -> build/music0.bin, build/music1.bin   what follows the driver in
                                                                    each of the music's banks
                               build/music.inc                      where the tables are
    gen_music.py --bank DRIVER.bin OUT.bin   the banks themselves: the assembled driver
                                             (MUSIC_DRV bytes) and a part, for each
    gen_music.py --survey   what the songs use (instruments, effects, notes), and the voices

A music bank is the driver (MUSIC_DRV bytes at $8000, the same in every bank) and then this
tool's part: the tables (the same in every bank), then the songs put in that bank.

The voices.  Game Boy pulse 1, 2 -> the console's pulse 1, 2 (the same four duties).  Noise ->
the console's noise: the period whose rate is nearest (in 7-bit mode: short mode, the period
whose tone is nearest), silent for as long as the Game Boy's shift register takes to bring
its first bit out after a trigger (15 clocks: with the songs' "hat" and "snare", clocked at 5
and 51 Hz, that is longer than the note lasts: they are silent on the Game Boy and here).
The wave channel -> by the instrument's waveform: the triangle, or a pulse of 12.5, 25 or
50% (the MMC5's second pulse), at the wave's own frequency or twice or four times it:
whichever has the nearest spectrum and can reach the notes the song plays with that
instrument (a pulse cannot go below 54.6 Hz, the triangle 27.3 Hz).  See voices() below.

The format (all addresses absolute, the bank at $8000):
  song:  tempo, orders, the addresses of the four channels' cells and of the orders; the
         instruments (3 bytes each); the wave instruments' note tables; the cells; for each
         order the addresses of the four channels' patterns; the patterns
  an instrument: pulse  $30 | duty << 6, the Game Boy's envelope byte, frames until the
                        length counter cuts it (0: never)
                 wave   0 (or $FF: silent), the address of its note table: for the 72
                        notes the timer's low bytes, the high bytes, and the voice: 0 the
                        triangle or the MMC5 pulse's $30 | duty << 6 | volume
                 noise  $08 for 7-bit mode, the envelope byte, the frames
  cells: (note, instrument) pairs, what a pattern's byte under $80 stands for: the note
         0..71 (noise: as the Game Boy's NR43 byte), the instrument as its offset from
         the song's start (0: none, the pitch alone changes)
  a pattern: for each row a byte: $00-$7F a cell; $80-$BF this row and that many (0..63)
         more are empty; $CB or $CF an effect (position jump, set speed: all the songs
         use; any other stops this tool), its parameter, then the row's cell or $F0 for none
"""
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "fsub2", "tools"))
import uge  # noqa: E402

SONGS = ["race", "ocean", "wind", "port", "road3e"]     # by track: fsub2's SongTab
MUSIC_DRV = 0x0800                                      # the driver's share of a bank
BANK_SIZE = 0x2000
BANKS = 2
BASE = 0x8000 + MUSIC_DRV
CPU = 1789772.7272                                      # NTSC
NES_FPS = CPU * 3 / (341 * 262 - 0.5)                   # 60.0988
GB_FPS = 4194304 / 70224                                # 59.7275
NES_NOISE = [4, 8, 16, 32, 64, 96, 128, 160, 202, 254, 380, 508, 762, 1016, 2034, 4068]
ENGINE_K = CPU / 16 / 131072                            # Game Boy pulse period -> NES timer + 1
DRUMS = {"Hat": 1, "Snare": 2, "Kick": 3}                # noise instruments the NES plays as its drums
EFFECTS = {0xB: "position jump", 0xF: "set speed"}      # what the driver has
NAMES = ["arpeggio", "portamento up", "portamento down", "tone portamento", "vibrato",
         "master volume", "call routine", "note delay", "pan", "set duty", "volume slide",
         "position jump", "set volume", "pattern break", "note cut", "set speed"]


def gb_periods():
    """hUGEDriver's note table: the 72 notes' period register values."""
    text = open(os.path.join(ROOT, "fsub2", "include", "hUGE_note_table.inc")).read()
    v = [int(m) for m in re.findall(r"^dw (\d+)", text, re.M)]
    assert len(v) == 72
    return v


GB_NOTE = gb_periods()


def pulse_timer(hz):
    return round(CPU / (16 * hz)) - 1


def tri_timer(hz):
    return round(CPU / (32 * hz)) - 1


def gb_pulse_hz(x):
    return 131072 / (2048 - x)


def gb_wave_hz(x):
    """the frequency of one pass through the 32 samples"""
    return 65536 / (2048 - x)


def gb_noise_rate(poly):
    r, s = poly & 7, poly >> 4
    return 0.0 if s >= 14 else 524288 / (r or 0.5) / 2 ** (s + 1)


def nes_noise(poly):
    """-> ($400E's byte, frames of silence after a trigger: 255 for ever)"""
    rate = gb_noise_rate(poly)
    short = bool(poly & 8)
    if not rate:
        return 15, 255
    want = rate * 93 / 127 if short else rate           # (a short sequence: its tone)
    i = min(range(16), key=lambda i: abs(math.log(CPU / NES_NOISE[i] / want)))
    wait = round((7 if short else 15) / rate * NES_FPS)
    return (0x80 if short else 0) | i, min(wait, 255)


def length_frames(n, of):
    """a length counter's time in frames: `of` - n ticks at 256 Hz"""
    return max(1, min(255, round((of - n) / 256 * NES_FPS)))


# ----------------------------------------------------------------------------------------
# the wave channel's voice
def harmonics(samples, n=10):
    """amplitudes of the first n harmonics of a cycle of steps"""
    out = []
    p = len(samples)
    mean = sum(samples) / p
    for h in range(1, n + 1):
        re_ = im = 0.0
        for i, v in enumerate(samples):                 # a step from i/p to (i+1)/p
            a, b = 2 * math.pi * h * i / p, 2 * math.pi * h * (i + 1) / p
            re_ += (v - mean) * (math.sin(b) - math.sin(a)) / (2 * math.pi * h)
            im += (v - mean) * (math.cos(a) - math.cos(b)) / (2 * math.pi * h)
        out.append(2 * math.hypot(re_, im))
    return out


def voices(wave, level, notes):
    """wave: 32 samples; level: the instrument's volume (1 whole, 2 half, 3 quarter, 0 mute);
    notes: {note: how many times the song plays it}.
    A candidate is a kind (the triangle, or a pulse of 12.5, 25 or 50%) at 1, 2 or 4 times
    the frequency of the wave's cycle; its distance is that between its first ten harmonics
    and the wave's (both scaled to the same power).  The channel is one for the whole
    instrument (the timbre should not jump between the triangle and a pulse from note to
    note): the triangle or the MMC5's pulse, whichever is nearer on average over the notes
    played, each note taking the nearest candidate of that channel that can reach its pitch.
    -> dict: lo, hi, ctrl (72 bytes each: the timer, and 0 for the triangle or the pulse's
    $30 | duty << 6 | volume), silent, family, cost, other (the other channel's cost), parts
    (text: which candidate for which notes)"""
    period = next(p for p in (1, 2, 4, 8, 16, 32) if wave == wave[:p] * (32 // p))
    cycles = 32 // period
    shift = {1: 0, 2: 1, 3: 2}.get(level, 4)
    cyc = [v >> shift for v in wave[:period]]
    have = harmonics(cyc)
    norm = math.sqrt(sum(v * v for v in have)) or 1.0
    mean = sum(cyc) / period
    rms = math.sqrt(sum((v - mean) ** 2 for v in cyc) / period)
    cands = []
    for kind, duty in (("tri", None), ("p12", 1 / 8), ("p25", 1 / 4), ("p50", 1 / 2)):
        for m in (1, 2, 4):
            cand = [0.0] * 10
            for h in range(1, 11):
                if h * m > 10:
                    break
                cand[h * m - 1] = ((1 / h ** 2 if h % 2 else 0.0) if duty is None
                                   else abs(math.sin(math.pi * h * duty)) / h)
            cn = math.sqrt(sum(v * v for v in cand))
            dist = math.sqrt(sum((a / norm - b / cn) ** 2 for a, b in zip(have, cand)))
            mult = cycles * m
            timers = [(tri_timer if duty is None else pulse_timer)(gb_wave_hz(x) * mult) for x in GB_NOTE]
            if duty is None:
                ctrl = 0
            else:                                       # as loud as the wave: the same RMS
                vol = max(1, min(15, round(rms / math.sqrt(duty * (1 - duty)))))
                ctrl = 0x30 | {1 / 8: 0, 1 / 4: 1, 1 / 2: 2}[duty] << 6 | vol
            cands.append({"kind": kind, "mult": mult, "dist": dist, "ctrl": ctrl, "timers": timers})
    best = None
    for family in ("tri", "pulse"):
        mine = sorted((c for c in cands if (c["kind"] == "tri") == (family == "tri")), key=lambda c: c["dist"])
        pick = {}
        for n in range(72):
            pick[n] = next((c for c in mine if 2 <= c["timers"][n] <= 2047), None)
        if any(pick[n] is None for n in notes):
            continue
        total = sum(notes.values()) or 1
        cost = sum(pick[n]["dist"] * k for n, k in notes.items()) / total
        parts = {}
        for n in sorted(notes):
            parts.setdefault((pick[n]["kind"], pick[n]["mult"], pick[n]["ctrl"] & 15, round(pick[n]["dist"], 3)), []).append(n)
        got = {"family": family, "cost": cost, "pick": pick, "parts": parts}
        if best is None or cost < best["cost"]:
            got["other"] = best["cost"] if best else None
            best = got
        else:
            best["other"] = cost
    pick = best["pick"]
    last = None
    lo, hi, ctrl = bytearray(72), bytearray(72), bytearray(72)
    for n in list(range(72)) + list(range(71, -1, -1)):   # (a note out of every reach: its neighbour's)
        c = pick[n] or last
        if c is None:
            continue
        last = c
        if pick[n] is None and lo[n] | hi[n] | ctrl[n]:
            continue
        t = min(max(c["timers"][n], 2), 2047)
        lo[n], hi[n], ctrl[n] = t & 255, t >> 8, c["ctrl"]
    best.update(lo=bytes(lo), hi=bytes(hi), ctrl=bytes(ctrl), silent=rms == 0)
    best["hz"] = {n: gb_wave_hz(GB_NOTE[n]) * pick[n]["mult"] for n in notes}
    return best


# ----------------------------------------------------------------------------------------
class Song:
    def __init__(self, name):
        self.name = name
        self.s = s = uge.read(open(os.path.join(ROOT, "fsub2", "design", "sound", name + ".uge"), "rb").read())
        if s["timer_enabled"]:
            raise SystemExit(f"{name}: a timer-driven song (the NES plays from the vertical blank)")
        self.orders = s["orders"]
        n = len(self.orders[0])
        assert all(len(o) == n for o in self.orders) and 0 < n < 128
        self.cells = [[], [], [], []]                   # a channel's distinct (note, instrument)
        if any(1 <= c["instrument"] <= 15 and c["note"] < 72 and s["noise"][c["instrument"] - 1]["noise_7bit"]
               for p in self.orders[3] for c in s["patterns"][p]) and \
           any(c["instrument"] == 0 and c["note"] < 72 for p in self.orders[3] for c in s["patterns"][p]):
            raise SystemExit(f"{name}: a noise note without an instrument in a song with 7-bit noise "
                             "(the NES driver does not keep the mode from note to note)")
        self.used = [set(), set(), set(), set()]        # instruments
        self.notes = {}                                 # (channel, instrument) -> note -> times played
        self.effects = {}
        self.patterns = {}                              # (channel kind, bytes) -> index
        self.streams = []
        self.order_ix = [[self.pattern(ch, p) for p in self.orders[ch]] for ch in range(4)]
        self.bass = {}
        for i in sorted(self.used[2]):
            ins = s["wave"][i - 1]
            self.unsupported(ins, f"wave instrument {i}")
            if ins["length_enabled"]:
                raise SystemExit(f"{name}: wave instrument {i} has a length (not in the driver)")
            self.bass[i] = voices(list(s["waves"][ins["wave"]]), ins["wave_volume"] & 3,
                                  self.notes.get((2, i), {}))

    def unsupported(self, ins, what):
        if ins["sub_enabled"]:
            raise SystemExit(f"{self.name}: {what} has a subpattern (not in the NES driver)")
        if ins["type"] == 0 and ins["sweep_shift"]:
            raise SystemExit(f"{self.name}: {what} has a sweep (not in the NES driver)")

    def cell(self, ch, c, last):
        """a row -> its bytes; `last`: the note the channel has (a cell without an instrument)"""
        note = c["note"] if 0 <= c["note"] < 72 else None
        fx, par = c["effect"], c["param"]
        out = b""
        if fx or par:
            self.effects[(fx, par if fx in (0xB, 0xD, 0xF) else None)] = self.effects.get((fx, par if fx in (0xB, 0xD, 0xF) else None), 0) + 1
            if fx not in EFFECTS or (fx == 0xF and not par) or (fx == 0xB and par > len(self.orders[0])):
                raise SystemExit(f"{self.name}: effect {fx:X}{par:02X} ({NAMES[fx]}) is not in the NES driver "
                                 f"(src/music.s has: {', '.join(EFFECTS.values())})")
            out = bytes((0xC0 | fx, par))
        if note is None:
            return out + b"\xF0" if out else None
        ins = c["instrument"] if 1 <= c["instrument"] <= 15 else 0
        if ins:
            self.used[ch].add(ins)
            times = self.notes.setdefault((ch, ins), {})
            times[note] = times.get(note, 0) + 1
        key = (note, ins)
        if key not in self.cells[ch]:
            self.cells[ch].append(key)
            assert len(self.cells[ch]) <= 128, "too many kinds of cell in a channel"
        return out + bytes((self.cells[ch].index(key),))

    def pattern(self, ch, p):
        out = bytearray()
        gap = 0
        for c in self.s["patterns"][p]:
            b = self.cell(ch, c, None)
            if b is None:
                gap += 1
                continue
            if gap:
                out.append(0x80 | (gap - 1))
                gap = 0
            out += b
        if gap:
            out.append(0x80 | (gap - 1))
        key = (ch, bytes(out))
        if key not in self.patterns:
            self.patterns[key] = len(self.streams)
            self.streams.append(bytes(out))
        return self.patterns[key]

    def instruments(self, bass_at):
        """the three tables; bass_at: a wave instrument's note table -> its address"""
        s = self.s
        duty = bytearray()
        for i in range(1, max(self.used[0] | self.used[1] | {0}) + 1):
            ins = s["duty"][i - 1]
            if i in self.used[0] | self.used[1]:
                self.unsupported(ins, f"duty instrument {i}")
            env = ins["volume"] << 4 | (8 if ins["vol_dir"] == 0 else 0) | ins["vol_change"]
            duty += bytes((0x30 | ins["duty"] << 6, env,
                           length_frames(ins["length"] & 63, 64) if ins["length_enabled"] else 0))
        wave = bytearray()
        for i in range(1, max(self.used[2] | {0}) + 1):
            if i in self.bass:
                v = self.bass[i]
                at = bass_at[v["lo"] + v["hi"] + v["ctrl"]]
                wave += bytes((0xFF if v["silent"] else 0, at & 255, at >> 8))
            else:
                wave += bytes(3)
        noise = bytearray()
        for i in range(1, max(self.used[3] | {0}) + 1):
            ins = s["noise"][i - 1]
            if i in self.used[3]:
                self.unsupported(ins, f"noise instrument {i}")
            env = ins["volume"] << 4 | (8 if ins["vol_dir"] == 0 else 0) | ins["vol_change"]
            drum = DRUMS.get(ins["name"].strip())       # (the NES's drums: src/music.s)
            noise += bytes((0x80 | drum if drum else 8 if ins["noise_7bit"] else 0, env,
                            length_frames(ins["length"] & 63, 64) if ins["length_enabled"] else 0))
        return bytes(duty), bytes(wave), bytes(noise)

    def build(self, at):
        """the song's bytes, to sit at address `at`"""
        n = len(self.orders[0])
        head = 12
        bass = []                                       # the wave instruments' note tables
        for v in self.bass.values():
            key = v["lo"] + v["hi"] + v["ctrl"]
            if key not in bass:
                bass.append(key)
        duty, wave, noise = self.instruments({k: 0 for k in bass})
        off = [head, head, head + len(duty), head + len(duty) + len(wave)]   # by channel
        tabs_at = at + off[3] + len(noise)
        assert tabs_at - at <= 256, "the instruments must be within 256 bytes of the song's start"
        duty, wave, noise = self.instruments({k: tabs_at + 216 * i for i, k in enumerate(bass)})
        body = bytearray(duty + wave + noise + b"".join(bass))
        where = at + head + len(body)
        cells_at = []
        cells = bytearray()
        for ch in range(4):
            cells_at.append(where + len(cells))
            for note, ins in self.cells[ch]:
                if ch == 3:                             # noise: the note as the Game Boy's NR43
                    note = uge_poly(note) | (8 if ins and self.s["noise"][ins - 1]["noise_7bit"] else 0)
                cells += bytes((note, off[ch] + 3 * (ins - 1) if ins else 0))
        orders_at = where + len(cells)
        streams_at = []
        p = orders_at + 8 * n
        for st in self.streams:
            streams_at.append(p)
            p += len(st)
        out = bytearray((self.s["tempo"] & 255, n))
        for a in cells_at + [orders_at]:
            out += bytes((a & 255, a >> 8))
        assert len(out) == head
        out += body + cells
        for o in range(n):
            for ch in range(4):
                a = streams_at[self.order_ix[ch][o]]
                out += bytes((a & 255, a >> 8))
        for st in self.streams:
            out += st
        assert len(out) == p - at
        return bytes(out)

    def size(self):
        return len(self.build(0x8000))


def tables(songs):
    """the part that is the same in every bank -> (bytes, names -> addresses), the songs'
    directory left blank (15 bytes at SongBank)"""
    names = {}
    out = bytearray()

    def put(name, data):
        names[name] = BASE + len(out)
        out.extend(data)

    put("SongBank", bytes(len(SONGS)))
    put("SongLo", bytes(len(SONGS)))
    put("SongHi", bytes(len(SONGS)))
    put("SongEcho", bytes(len(SONGS)))                  # (1: its bass on the triangle: link)
    timers = [pulse_timer(gb_pulse_hz(x)) for x in GB_NOTE]
    put("NoteLo", bytes(t & 255 for t in timers))
    put("NoteHi", bytes(t >> 8 for t in timers))
    conv = [nes_noise(p) for p in range(256)]
    put("NoisePer", bytes(c[0] for c in conv))
    put("NoiseWait", bytes(c[1] for c in conv))
    # the engine's note: a Game Boy period register x -> the timer of the same pitch:
    # (2048 - x) * ENGINE_K - 1, as EngF/EngI[low byte] + EngAF/EngAL/EngAH[high byte]
    # (8 fraction bits; the - 1 and the rounding's half are in the second)
    one = [round(i * ENGINE_K * 256) for i in range(256)]
    put("EngF", bytes(v & 255 for v in one))
    put("EngI", bytes(v >> 8 for v in one))
    two = [max(0, round((i * 256 * ENGINE_K - 1 + 0.5) * 256)) for i in range(9)]
    put("EngAF", bytes(v & 255 for v in two))
    put("EngAL", bytes(v >> 8 & 255 for v in two))
    put("EngAH", bytes(v >> 16 for v in two))
    return out, names


def link():
    songs = [Song(n) for n in SONGS]
    common, names = tables(songs)
    room = BANK_SIZE - MUSIC_DRV - len(common)
    fill = [0] * BANKS
    where = {}
    for s in sorted(songs, key=lambda s: -s.size()):    # the biggest first, where it fits
        b = next((b for b in range(BANKS) if fill[b] + s.size() <= room), None)
        if b is None:
            raise SystemExit(f"the songs do not fit {BANKS} banks: raise BANKS (and MUSIC_BANKS in the Makefile)")
        where[s.name] = (b, BASE + len(common) + fill[b])
        fill[b] += s.size()
    banks = [bytearray(common) for _ in range(BANKS)]
    for b in range(BANKS):
        for i, s in enumerate(songs):
            bank, at = where[s.name]
            banks[b][names["SongBank"] - BASE + i] = bank
            banks[b][names["SongLo"] - BASE + i] = at & 255
            banks[b][names["SongHi"] - BASE + i] = at >> 8
            banks[b][names["SongEcho"] - BASE + i] = int(any(v["family"] == "tri" for v in s.bass.values()))
    for s in sorted(songs, key=lambda s: where[s.name]):
        bank, at = where[s.name]
        assert len(banks[bank]) == at - BASE
        banks[bank] += s.build(at)
    return songs, banks, names, where, len(common)


def survey(songs):
    for s in songs:
        u = s.s
        print(f"{s.name}: tempo {u['tempo']}, {len(s.orders[0])} orders, {len(s.streams)} patterns "
              f"({len({p for o in s.orders for p in o})} in the file), {s.size()} bytes")
        fx = ", ".join(f"{k[0]:X}{'xx' if k[1] is None else format(k[1], '02X')} {NAMES[k[0]]} x{n}"
                       for k, n in sorted(s.effects.items(), key=lambda kv: (kv[0][0], kv[0][1] or 0))) or "none"
        print("  effects:", fx)
        for ch in range(4):
            kind = ("duty", "duty", "wave", "noise")[ch]
            for i in sorted(s.used[ch]):
                ins = u[kind][i - 1]
                notes = sorted(s.notes[(ch, i)])
                line = f"  channel {ch + 1} instrument {i} {ins['name']!r}: notes {notes[0]}..{notes[-1]}"
                if kind == "wave":
                    v = s.bass[i]
                    line += (f", wave {''.join('%X' % x for x in u['waves'][ins['wave']])} -> "
                             + ("the triangle" if v["family"] == "tri" else "the MMC5's pulse") + ": "
                             + "; ".join(f"{k[0]} at {k[1]} x the wave's pass" + (f", volume {k[2]}" if k[2] else "")
                                         + f", distance {k[3]}, notes {ns[0]}..{ns[-1]} "
                                         f"({v['hz'][ns[0]]:.1f}..{v['hz'][ns[-1]]:.1f} Hz)" for k, ns in v["parts"].items())
                             + f" (mean distance {v['cost']:.3f}; the other channel: "
                             + ("out of reach" if v["other"] is None else f"{v['other']:.3f}") + ")")
                else:
                    env = f"volume {ins['volume']} {'up' if ins['vol_dir'] == 0 else 'down'} {ins['vol_change']}"
                    line += f", {env}" + (f", duty {ins['duty']}" if kind == "duty" else "")
                    if ins["length_enabled"]:
                        line += f", length {length_frames(ins['length'] & 63, 64)} frames"
                    if kind == "noise":
                        for n in notes:
                            poly = uge_poly(n) | (8 if ins["noise_7bit"] else 0)
                            per, wait = nes_noise(poly)
                            line += (f"; note {n}: {gb_noise_rate(poly):.1f} Hz -> period {per & 15} "
                                     f"({CPU / NES_NOISE[per & 15]:.0f} Hz), silent {wait} frames")
                print(line)


def uge_poly(note):
    """hUGEDriver's get_note_poly"""
    a = (~(note + 192)) & 255
    if a < 7:
        return a
    return ((a >> 2) - 1) << 4 & 255 | ((a & 3) + 4)


def main():
    if "--bank" in sys.argv:                            # the banks: the driver, then a part
        drv, out = sys.argv[sys.argv.index("--bank") + 1:][:2]
        drv = open(drv, "rb").read()
        assert len(drv) == MUSIC_DRV, "the driver's size is MUSIC_DRV"
        build = os.path.join(os.path.dirname(HERE), "build")
        with open(out, "wb") as f:
            for b in range(BANKS):
                f.write(drv + open(os.path.join(build, f"music{b}.bin"), "rb").read())
        return
    songs, banks, names, where, common = link()
    if "--survey" in sys.argv:
        survey(songs)
    build = os.path.join(os.path.dirname(HERE), "build")
    os.makedirs(build, exist_ok=True)
    for b, data in enumerate(banks):
        assert len(data) <= BANK_SIZE - MUSIC_DRV
        with open(os.path.join(build, f"music{b}.bin"), "wb") as f:
            f.write(bytes(data).ljust(BANK_SIZE - MUSIC_DRV, b"\xFF"))
    with open(os.path.join(build, "music.inc"), "w") as f:
        f.write("; made by tools/gen_music.py\n")
        f.write(f"MUSIC_BANKS = {BANKS}\nMUSIC_DRV = ${MUSIC_DRV:04X}\nMUSIC_SONGS = {len(SONGS)}\n")
        for k, v in names.items():
            f.write(f"{k} = ${v:04X}\n")
    used = [len(b) for b in banks]
    print("gen_music: " + ", ".join(f"{s.name} {s.size()}" for s in songs) + f" bytes; tables {common}; "
          + ", ".join(f"bank {b}: {u} of {BANK_SIZE - MUSIC_DRV}" for b, u in enumerate(used))
          + "; " + ", ".join(f"{n} in {where[n][0]}" for n in SONGS))


if __name__ == "__main__":
    main()
