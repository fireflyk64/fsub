#!/usr/bin/env python3
"""Check the NES's music and car sounds against the Game Boy's.

    check_music.py songs [TICKS]    (6000: every song whole, and round again; SONG=race: that
                                    one only) for each song: the Game Boy's driver (hUGEDriver, a one-song
                                    ROM in PyBoy) with every write to a sound register logged,
                                    against the NES driver's state after every frame
    check_music.py audio [SECONDS]  for each song and voice alone: the pitch of every note
                                    measured in the NES's sound (Mesen) and the Game Boy's (PyBoy)
    check_music.py car [FRAMES]     the Game Boy game driven at random, its DriveSound's and
                                    Sfx's inputs and what they did, replayed on the NES's
    check_music.py cost             the driver's cycles a frame (the idle loop's count with
                                    and without it)
    check_music.py all

songs, car and audio need rgbds (rgbasm, rgblink, rgbfix) and PyBoy; audio and car build a
second ROM with -D MUSDEBUG in build/dbg (a mute mask for the voices, a door to Sfx).
The Game Boy game: GBDIR (default ~/dev/fsub/fsub2, with build/dmg/fsub2.gb and .sym).
"""
import math
import os
import random
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NESDIR = os.path.dirname(HERE)
ROOT = os.path.dirname(NESDIR)
sys.path.insert(0, HERE)
import gen_music as G  # noqa: E402
from nesrun import Nes  # noqa: E402

GBDIR = os.environ.get("GBDIR", os.path.expanduser("~/dev/fsub/fsub2"))
CPU = G.CPU
FPS = G.NES_FPS

# SM83 instruction lengths (for finding the driver's writes to the sound registers)
LEN2 = {0x06, 0x0E, 0x16, 0x1E, 0x26, 0x2E, 0x36, 0x3E, 0x18, 0x20, 0x28, 0x30, 0x38, 0xE0, 0xF0,
        0xC6, 0xCE, 0xD6, 0xDE, 0xE6, 0xEE, 0xF6, 0xFE, 0xE8, 0xF8, 0xCB, 0x10}
LEN3 = {0x01, 0x11, 0x21, 0x31, 0x08, 0xC2, 0xC3, 0xCA, 0xD2, 0xDA, 0xC4, 0xCC, 0xCD, 0xD4, 0xDC, 0xEA, 0xFA}


def symbols(path):
    out = {}
    for line in open(path):
        p = line.split()
        if len(p) == 2 and ":" in p[0] and not line.startswith(";"):
            bank, addr = p[0].split(":")
            out[p[1]] = (int(bank, 16), int(addr, 16))
    return out


def sound_writes(rom, sym, first, last, skip=()):
    """the addresses of `ldh [$FF10..$FF26], a` between two labels (same bank), by decoding
    from every label in between (skip: labels of data, with their lengths)"""
    bank, lo = sym[first]
    hi = sym[last][1]
    base = bank * 0x4000 - (0x4000 if bank else 0)
    starts = sorted(a for b, a in sym.values() if b == bank and lo <= a < hi)
    data = {sym[k][1]: n for k, n in skip}
    out = {}
    for i, a in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else hi
        if a in data:
            a += data[a]
        while a < end:
            op = rom[base + a]
            if op == 0xE0 and 0x10 <= rom[base + a + 1] <= 0x26:
                out[a] = rom[base + a + 1]
            a += 2 if op in LEN2 else 3 if op in LEN3 else 1
    return bank, out


def pyboy(rom, sound=False):
    import warnings
    warnings.simplefilter("ignore")
    from pyboy import PyBoy
    return PyBoy(rom, window="null", sound_emulated=sound, sound_sample_rate=48000, cgb=False)


def jukebox(song, tmp):
    """a one-song Game Boy ROM (fsub2/tools/jukebox: the song's tick from the vertical blank)"""
    f2 = os.path.join(ROOT, "fsub2")
    d = os.path.join(tmp, song)
    os.makedirs(d, exist_ok=True)
    run = lambda *a: subprocess.run(a, check=True, cwd=f2)
    run(sys.executable, "tools/uge.py", f"design/sound/{song}.uge", f"{d}/song.asm", "--name", "SONG", "--bank", "1")
    run("rgbasm", "-I", ".", "-I", "include", "-o", f"{d}/song.o", f"{d}/song.asm")
    run("rgbasm", "-I", ".", "-I", "include", "-o", f"{d}/drv.o", "src/hUGEDriver.asm")
    run("rgbasm", "-I", ".", "-I", "include", "-o", f"{d}/jb.o", "tools/jukebox/jukebox.asm")
    run("rgblink", "-n", f"{d}/jb.sym", "-o", f"{d}/jb.gb", f"{d}/jb.o", f"{d}/drv.o", f"{d}/song.o")
    run("rgbfix", "-v", "-m", "MBC5", "-p", "0xFF", "-t", "JUKEBOX", f"{d}/jb.gb")
    return f"{d}/jb.gb", symbols(f"{d}/jb.sym")


def build_nes(debug=False):
    args = ["make", "-C", NESDIR, f"PY={sys.executable}"]
    if debug:
        args += ["OUT=build/dbg", "AFLAGS=-D MUSDEBUG"]
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL)
    d = os.path.join(NESDIR, "build", "dbg" if debug else "")
    return os.path.join(d, "fsub.nes"), os.path.join(d, "fsub.lbl")


ONE = None


def nes_start(rom, lbl, track, mute=None):
    """the ROM with the track's song about to start, the game's loop idle (test mode)"""
    global ONE
    if ONE is None:                                     # (the core takes one game a process)
        ONE = Nes(rom)
        ONE.rom = rom
        ONE.labels(lbl)
    assert ONE.rom == rom
    nes = ONE
    nes.sound = None
    nes.pad = 0
    nes.lib.retro_reset()
    nes.poke("tMode", 1)
    nes.run(30)                                         # (the reset's own start of song 0 is past)
    nes.poke("tMode", 1)                                # (the reset cleared it)
    nes.run(2)
    if mute is not None:
        nes.poke("musMute", mute)
    nes.poke("wEngine", 1)
    nes.poke("mNew", track + 1)
    return nes


# ----------------------------------------------------------------------------------------
# songs: the registers
def gb_song_trace(song, ticks, tmp):
    """-> for each tick the writes [(register, value)], and (order, row, tick) after it"""
    rom, sym = jukebox(song, tmp)
    data = open(rom, "rb").read()
    bank, sites = sound_writes(data, sym, "hUGE_init", "note_table_rom", skip=[("do_effect.jump", 32)])
    pb = pyboy(rom)
    cur = []
    out = []
    pos = []
    for a, reg in sites.items():
        pb.hook_register(bank, a, lambda reg: cur.append((reg, pb.register_file.A)), reg)
    m = lambda name, off=0: pb.memory[sym[name][1] + off]
    state = {"n": 0}

    def tick(s):                                        # a tick starts: the last one is whole
        if s["n"]:
            out.append(cur[:])
            pos.append((m("current_order") // 2, m("row"), m("tick"), m("ticks_per_row"), m("current_wave")))
            cur.clear()
        s["n"] += 1
    pb.hook_register(0, sym["hUGE_dosound"][1], tick, state)
    while len(out) < ticks:
        pb.tick(1, False, False)
    pb.stop(save=False)
    return out, pos


def env_at(env, k):
    """the Game Boy's envelope byte, k NES frames after the trigger: the volume (the first
    step taken half a 64th early: the Game Boy's comes anywhere in the first 64th)"""
    v, up, pace = env >> 4, env & 8, env & 7
    if not pace:
        return v
    steps = int((k * 64 / FPS + 0.5) / pace)
    return min(15, v + steps) if up else max(0, v - steps)


def cents(a, b):
    return 1200 * math.log2(a / b)


def check_songs(ticks):
    rom, lbl = build_nes()
    nes_start(rom, lbl, 0)                              # (the core loads before PyBoy does: after, it fails)
    tmp = tempfile.mkdtemp()
    ok = True
    for track, song in enumerate(G.SONGS):
        if os.environ.get("SONG", song) != song:
            continue
        writes, pos = gb_song_trace(song, ticks, tmp)
        src = G.Song(song)
        nes = nes_start(rom, lbl, track)
        reg = {}
        ch = [dict(k=None, env=0, len=None, x=None) for _ in range(4)]
        notes = [0] * 4
        bad_note = [0] * 4
        bad_vol = [0] * 4
        vol_frames = [0] * 4
        worst = [0.0] * 4
        bad_pos = 0
        vol_off = 0
        first = None
        for t in range(ticks):
            nes.run()
            if t == 0:
                assert nes.peek("musOn") == 1
            # the Game Boy's registers after this tick
            trig = [False] * 4
            for r, v in writes[t]:
                reg[r] = v
                for c, r4 in enumerate((0x14, 0x19, 0x1E, 0x23)):
                    if r == r4:
                        base = r4 - 4 + (1 if c == 0 else 0)
                        st = ch[c]
                        if c != 3:
                            st["x"] = reg.get(r4 - 1, 0) | (v & 7) << 8
                        if v & 0x80:
                            trig[c] = True
                            st["k"] = 0
                            st["env"] = reg.get({0: 0x12, 1: 0x17, 3: 0x21}.get(c, 0), 0)
                            n = reg.get({0: 0x11, 1: 0x16, 2: 0x1B, 3: 0x20}[c], 0)
                            st["len"] = (G.length_frames(n & 63, 64) if c != 2 else None) if v & 0x40 else None
                            if c == 3:
                                st["wait"] = G.nes_noise(reg.get(0x22, 0))[1]
            p = (nes.peek("mOrder"), nes.peek("mRow"), nes.peek("mTick"), nes.peek("mTempo"))
            if p != pos[t][:4]:
                bad_pos += 1
                if first is None:
                    first = f"tick {t}: the Game Boy at order/row/tick/tempo {pos[t][:4]}, the NES at {p}"
            # the two pulses
            for c in (0, 1):
                st = ch[c]
                if st["k"] is None:
                    continue
                hz = G.gb_pulse_hz(st["x"])
                timer = nes.peek("vLo", off=c) | nes.peek("vHi", off=c) << 8
                want = G.pulse_timer(hz)
                duty = reg[0x11 if c == 0 else 0x16] >> 6
                vol = env_at(st["env"], st["k"])
                if st["len"] is not None and st["k"] >= st["len"]:
                    vol = 0
                got = nes.peek("eVol", off=c)
                if trig[c]:
                    notes[c] += 1
                    worst[c] = max(worst[c], abs(cents(CPU / 16 / (timer + 1), hz)) if timer else 9999)
                    if timer != want or nes.peek("vCtl", off=c) != (0x30 | duty << 6) or got != vol:
                        bad_note[c] += 1
                        first = first or f"tick {t} channel {c + 1}: timer {timer} for {want}, volume {got} for {vol}"
                elif timer != want:
                    bad_note[c] += 1
                vol_frames[c] += 1
                if got != vol:
                    bad_vol[c] += 1
                    vol_off = max(vol_off, abs(got - vol))
                st["k"] += 1
            # the wave channel
            st = ch[2]
            if st["x"] is not None:
                ins = next(iter(src.bass.values()))
                wave = pos[t][4]
                tab = next(v for i, v in src.bass.items() if src.s["wave"][i - 1]["wave"] == wave)
                note = G.GB_NOTE.index(st["x"])
                timer = nes.peek("bLo") | nes.peek("bHi") << 8
                ctl = nes.peek("bCtl")
                want = tab["lo"][note] | tab["hi"][note] << 8
                hz = CPU / (16 if ctl else 32) / (timer + 1)
                per_pass = hz / G.gb_wave_hz(st["x"])
                mult = round(per_pass)
                level = reg.get(0x1C, 0) >> 5 & 3
                on = nes.peek("bOn") and not nes.peek("bMute")
                if trig[2]:
                    notes[2] += 1
                    worst[2] = max(worst[2], abs(cents(per_pass, mult)))
                    if timer != want or ctl != tab["ctrl"][note] or bool(on) != bool(level) or mult not in (1, 2, 4):
                        bad_note[2] += 1
                        first = first or f"tick {t} wave: timer {timer} for {want}, voice {ctl:02X}"
                elif timer != want:
                    bad_note[2] += 1
            # noise
            st = ch[3]
            if st["k"] is not None:
                per, _ = G.nes_noise(reg[0x22])
                vol = env_at(st["env"], st["k"])
                if (st["len"] is not None and st["k"] >= st["len"]) or st["k"] < st["wait"]:
                    vol = 0
                got = 0 if nes.peek("nWait") else nes.peek("eVol", off=3)
                if trig[3]:
                    notes[3] += 1
                    if nes.peek("nPer") != per or got != vol:
                        bad_note[3] += 1
                        first = first or f"tick {t} noise: period {nes.peek('nPer')} for {per}, volume {got} for {vol}"
                elif nes.peek("nPer") != per:
                    bad_note[3] += 1
                vol_frames[3] += 1
                if got != vol:
                    bad_vol[3] += 1
                    vol_off = max(vol_off, abs(got - vol))
                st["k"] += 1
        fx = sorted({f"{k[0]:X}{k[1]:02X}" for k in src.effects})
        print(f"{song}: {ticks} ticks ({ticks / FPS:.0f} s), {sum(notes)} notes "
              f"({'/'.join(str(n) for n in notes)} on channels 1-4): {sum(bad_note)} differ in onset, "
              f"pitch or voice; position (order, row, tick, tempo) differs on {bad_pos} ticks; "
              f"volume differs on {sum(bad_vol)} of {sum(vol_frames)} channel-frames (by {vol_off} at most); "
              f"pitch against the Game Boy's registers: within {max(worst[0], worst[1]):.1f} cents (pulses), "
              f"{worst[2]:.1f} (wave); effects in the song: {', '.join(fx) or 'none'}")
        if first:
            print("   first:", first)
        ok = ok and not sum(bad_note) and not bad_pos
    print(f"tempo: tick for tick; in time the NES's frame is {FPS:.4f} a second, the Game Boy's "
          f"{G.GB_FPS:.4f}: the NES plays {100 * (FPS / G.GB_FPS - 1):.2f}% faster, as the whole game does")
    return ok


# ----------------------------------------------------------------------------------------
# audio: the pitch of every note, measured
def pitch(x, rate, hz):
    """the frequency near hz in the samples x, by the autocorrelation's peak around a
    multiple of the period (within 3%) -> (Hz, the correlation there) or None"""
    x = x.astype(np.float64)
    x = x - x.mean()
    n = len(x)
    per = rate / hz
    if n < 2.2 * per or not np.any(x):
        return None
    m = max(1, min(12, int(n / 3 / per)))               # (within 3% of 12 periods is under half of one)
    lo, hi = int(m * per * 0.97) - 1, int(m * per * 1.03) + 2
    r = []
    for lag in range(lo, hi + 1):
        a, b = x[:-lag], x[lag:]
        d = math.sqrt(float(a @ a) * float(b @ b))
        r.append(float(a @ b) / d if d else 0.0)
    i = int(np.argmax(r))
    if i == 0 or i == len(r) - 1:
        return None
    y0, y1, y2 = r[i - 1], r[i], r[i + 1]
    lag = lo + i + 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2)
    return rate * m / lag, y1


def gb_audio(song, ticks, tmp, solo):
    """the Game Boy's sound with one channel alone -> (samples, where each tick starts, rate)"""
    rom, sym = jukebox(song, tmp)
    pb = pyboy(rom, sound=True)
    state = {"n": 0}

    def tick(s):
        s["n"] += 1
        pb.memory[sym["mute_channels"][1]] = 15 ^ 1 << solo
    pb.hook_register(0, sym["hUGE_dosound"][1], tick, state)
    chunks, starts, total = [], [], 0
    while len(starts) < ticks + 1:
        seen = state["n"]
        pb.tick(1, False, True)
        a = np.array(pb.sound.ndarray).reshape(-1, 2)[:, 0].copy()
        if state["n"] != seen or starts:
            starts.append(total)
            chunks.append(a)
            total += len(a)
    pb.stop(save=False)
    return np.concatenate(chunks), starts, 48000


def check_audio(seconds):
    rom, lbl = build_nes(debug=True)
    nes_start(rom, lbl, 0)
    tmp = tempfile.mkdtemp()
    ticks = int(seconds * FPS)
    ok = True
    for track, song in enumerate(G.SONGS):
        writes, pos = gb_song_trace(song, ticks, tmp)
        src = G.Song(song)
        onsets = [[], [], []]                           # (tick, the Game Boy's period register)
        reg = {}
        for t in range(ticks):
            for r, v in writes[t]:
                reg[r] = v
                for c, r4 in enumerate((0x14, 0x19, 0x1E)):
                    if r == r4 and v & 0x80:
                        onsets[c].append((t, reg.get(r4 - 1, 0) | (v & 7) << 8))
        line = []
        for c in range(3):
            nes = nes_start(rom, lbl, track, mute=31 ^ 1 << c)
            nes.sound = []
            nstart, total, got = [], 0, 0
            for t in range(ticks + 1):
                nstart.append(total)
                nes.run()
                total += sum(len(a) for a in nes.sound[got:])
                got = len(nes.sound)
            nsig = nes.samples()[:, 0]
            gsig, gstart, grate = gb_audio(song, ticks, tmp, c)
            tab = next(iter(src.bass.values()))
            n = short = lost = other = 0
            worst = worst_reg = 0.0
            for i, (t0, x) in enumerate(onsets[c]):
                t1 = onsets[c][i + 1][0] if i + 1 < len(onsets[c]) else ticks
                t1 = min(t1, t0 + 12, ticks)
                if c == 2:
                    note = G.GB_NOTE.index(x)
                    timer = tab["lo"][note] | tab["hi"][note] << 8
                    hz = CPU / (16 if tab["ctrl"][note] else 32) / (timer + 1)
                    want = G.gb_wave_hz(x) * round(hz / G.gb_wave_hz(x))
                else:
                    want = G.gb_pulse_hz(x)
                a = pitch(nsig[int(nstart[t0] + 0.4 * (nstart[t0 + 1] - nstart[t0])):nstart[t1] - 80], nes.rate, want)
                b = pitch(gsig[int(gstart[t0] + 0.4 * (gstart[t0 + 1] - gstart[t0])):gstart[t1] - 80], grate, want)
                if t1 - t0 < 3 or (nstart[t1] - nstart[t0]) < 2.6 * nes.rate / want:
                    short += 1
                    continue
                if a is None or a[1] < 0.5:
                    lost += 1
                    continue
                n += 1
                if b is None or b[1] < 0.5:             # (a wave played by its second harmonic:
                    assert c == 2                       # the Game Boy's sound does not repeat there)
                    other += 1
                else:
                    worst = max(worst, abs(cents(a[0], b[0])))
                worst_reg = max(worst_reg, abs(cents(a[0], want)))
            ok = ok and not lost
            line.append(f"{('pulse 1', 'pulse 2', 'wave')[c]}: {n} notes measured, the NES within {worst:.1f} cents "
                        f"of the Game Boy's sound and {worst_reg:.1f} of its registers' pitch"
                        + (f", {short} too short to measure" if short else "")
                        + (f", {other} against the registers only" if other else "") + (f", {lost} NOT FOUND" if lost else ""))
        # noise: is there sound where there should be
        nes = nes_start(rom, lbl, track, mute=31 ^ 8)
        nes.sound = []
        level = []
        want = []
        for t in range(ticks):
            before = len(nes.sound)
            nes.run()
            a = np.concatenate(nes.sound[before:])[:, 0].astype(float) if len(nes.sound) > before else np.zeros(0)
            level.append(float(np.ptp(np.diff(a))) if len(a) > 1 else 0.0)   # (steps: not the slow settling)
            want.append(0 if nes.peek("nWait") else nes.peek("eVol", off=3))
        loud = [l for l, w in zip(level, want) if w >= 4]
        quiet = [l for l, w, w0 in zip(level[1:], want[1:], want[:-1]) if w == 0 and w0 == 0]
        line.append(f"noise: {len(loud)} frames at volume 4 or more, the largest step between samples {min(loud):.0f} "
                    f"at least; {len(quiet)} silent frames, {max(quiet):.0f} at most")
        ok = ok and min(loud) > 4 * max(max(quiet), 1)
        print(f"{song}, {seconds} s:\n   " + "\n   ".join(line))
    return ok


# ----------------------------------------------------------------------------------------
# car: DriveSound and Sfx against the Game Boy game's
def check_car(frames):
    rom, lbl = build_nes(debug=True)
    nes = nes_start(rom, lbl, 0)
    gbrom = os.path.join(GBDIR, "build", "dmg", "fsub2.gb")
    sym = symbols(os.path.join(GBDIR, "build", "dmg", "fsub2.sym"))
    data = open(gbrom, "rb").read()
    bank, entry = sym["DriveSound"]
    after = min(a for b, a in sym.values() if b == bank and a > max(
        a2 for k, (b2, a2) in sym.items() if k.startswith("DriveSound")))
    names = {a: k for k, (b, a) in sym.items() if b == bank}
    last = names[after]
    _, sites = sound_writes(data, sym, "EngineApply", last)
    pb = pyboy(gbrom)
    m = lambda name, off=0: pb.memory[sym[name][1] + off]
    calls, sfx, cur, now, snow = [], [], [], {}, {}
    for a, reg in sites.items():
        pb.hook_register(bank, a, lambda reg: cur.append((reg, pb.register_file.A)), reg)

    def state():
        return dict(rev=m("wRev"), kick=m("wKick"), gas=m("wGasWas"), playing=int(m("wSfxPtr", 1) != 0), wait=m("wSfxWait"), pri=m("wSfxPri"),
                    new=m("wSfxNew"), newpri=m("wSfxNewPri"), muted=m("wSfxMuted"), mode=m("hEngineMode"))

    def enter(_):
        cur.clear()
        now.clear()
        now.update(keys=m("hKeys"), speed=(m("wSpeed"), m("wSpeed", 1)), driven=m("hDriven"),
                   engine=m("wEngine"), before=state())

    def leave(_):
        if now:
            calls.append(dict(now, after=state(), writes=cur[:]))
            now.clear()
    pb.hook_register(bank, entry, enter, None)
    key = bytes((0xCD, entry & 255, entry >> 8))
    at = data.find(key)
    n_sites = 0
    while at >= 0:
        b = at // 0x4000
        if b in (0, bank):
            pb.hook_register(b, (at + 3) % 0x4000 + (0x4000 if b else 0), leave, None)
            n_sites += 1
        at = data.find(key, at + 1)
    assert n_sites

    def sfx_in(_):
        snow.clear()
        snow.update(a=pb.register_file.A, playing=int(m("wSfxPtr", 1) != 0), pri=m("wSfxPri"),
                    new=m("wSfxNew"), newpri=m("wSfxNewPri"))

    def sfx_out(_):
        if snow:
            sfx.append(dict(snow, out=(m("wSfxNew"), m("wSfxNewPri"))))
            snow.clear()
    pb.hook_register(bank, sym["Sfx"][1], sfx_in, None)
    pb.hook_register(bank, sym["Sfx.busy"][1], sfx_out, None)
    # the Game Boy game, driven at random: gas, brakes, into the rails; Select now and then
    # (the engine's note off and on), Start when the race is over
    rng = random.Random(1)
    for _ in range(80):
        pb.tick(1, False, False)
    pb.button("start", 3)
    held = set()
    for f in range(frames):
        if f % 12 == 0:
            mood = rng.randrange(6)
            want = {0: {"b"}, 1: {"b", "left"}, 2: {"b", "right"}, 3: {"b"}, 4: {"a"}, 5: {"down", "left"}}[mood]
            for k in held - want:
                pb.button_release(k)
            for k in want - held:
                pb.button_press(k)
            held = want
        if f % 700 == 350:
            pb.button("select", 2)
        if f % 600 == 599:
            pb.button("start", 3)
        if f % 90 == 45:
            pb.button("up", 2)
        if f % 170 == 100:                              # and every effect asked for in turn, put
            e = f // 170 % 7                            # into the Game Boy's RAM as Sfx would
            pb.memory[sym["wSfxNew"][1]] = e + 1
            pb.memory[sym["wSfxNewPri"][1]] = (1, 2, 2, 4, 1, 3, 3)[e]
        pb.tick(1, False, False)
    pb.stop(save=False)

    # the same calls on the NES
    def step():
        done = nes.peek("tDone")
        nes.poke("tReq", 1)
        for _ in range(6):
            nes.run()
            if nes.peek("tDone") != done:
                return
        raise RuntimeError("the NES did not make the step")
    nes.poke("tMode", 2)
    nes.poke("tSteps", 1)
    nes.poke("dbgSfx", 0)
    nes.run(2)
    bad = 0
    first = None
    seen = {}
    for c in calls:
        b = c["before"]
        nes.poke("wSpeed", *c["speed"])
        nes.poke("hDriven", c["driven"] - 1)
        nes.poke("tKeys", c["keys"])
        nes.poke("wEngine", c["engine"])
        nes.poke("wRev", b["rev"])
        nes.poke("wKick", b["kick"])
        nes.poke("wGasWas", b["gas"])
        nes.poke("wSfxWait", b["wait"])
        nes.poke("wSfxPri", b["pri"])
        nes.poke("wSfxNew", b["new"])
        nes.poke("wSfxNewPri", b["newpri"])
        nes.poke("wSfxMuted", b["muted"])
        nes.poke("hEngineMode", b["mode"])
        if not b["playing"]:
            nes.poke("wSfxPtr", 0, 0)
        elif not nes.peek("wSfxPtr", off=1):
            bad += 1                                    # (an effect playing there and not here)
            first = first or "an effect plays on the Game Boy and not on the NES"
        trig, pit = nes.peek("sNoiTrig"), nes.peek("sNoiPit")
        step()
        a = c["after"]
        got = dict(rev=nes.peek("wRev"), kick=nes.peek("wKick"), gas=nes.peek("wGasWas"), playing=int(nes.peek("wSfxPtr", off=1) != 0), wait=nes.peek("wSfxWait"),
                   pri=nes.peek("wSfxPri"), new=nes.peek("wSfxNew"), newpri=nes.peek("wSfxNewPri"),
                   muted=nes.peek("wSfxMuted"), mode=nes.peek("hEngineMode") if not c["engine"] else a["mode"])
        w = dict(c["writes"])
        errs = [f"{k}: {got[k]} for {a[k]}" for k in a if got[k] != a[k]]
        kinds = []
        if 0x18 in w:                                   # the engine's note
            x = w[0x18] | (w[0x19] & 7) << 8
            # (ours is the note, in units of 10.8 Hz; the Game Boy's register is that note with
            # the frame's roughness on it, by its table: fsub2/src/sound.asm EngRough, EngTab)
            u = nes.peek("sEngFreq")
            u += (0, 2, -1, -3, 3, 1, -3, -2, 0, 3, -2, -1, 2, 1, 1, -1)[c["driven"] & 15] * (u >> 5)
            nx = 2048 - 1310720 // (108 * u)
            if nx != x:
                errs.append(f"engine {nx} for {x}")
            kinds.append("engine")
        vol = nes.peek("sEngVol")
        if 0x17 in w and vol != w[0x17] >> 4:
            errs.append(f"engine volume {vol} for {w[0x17] >> 4}")
        if c["engine"] and vol:
            errs.append("engine note with the engine off")
        trigs = sum(1 for r, v in c["writes"] if r == 0x23 and v & 0x80)
        if (nes.peek("sNoiTrig") - trig) & 255 != trigs:
            errs.append(f"{(nes.peek('sNoiTrig') - trig) & 255} noises started for {trigs}")
        elif trigs:
            if (nes.peek("sNoiEnv"), nes.peek("sNoiPoly")) != (w[0x21], w[0x22]):
                errs.append(f"noise {nes.peek('sNoiEnv'):02X} {nes.peek('sNoiPoly'):02X} for {w[0x21]:02X} {w[0x22]:02X}")
            kinds.append(f"noise {w[0x21]:02X}")
        elif 0x22 in w:
            if (nes.peek("sNoiPit") - pit) & 255 != 1 or nes.peek("sNoiPoly") != w[0x22]:
                errs.append("a change of the noise's pitch")
            kinds.append("pitch")
        elif (nes.peek("sNoiPit") - pit) & 255:
            errs.append("a change of pitch the Game Boy did not make")
        for k in kinds:
            seen[k] = seen.get(k, 0) + 1
        if errs:
            bad += 1
            first = first or f"call {calls.index(c)}: " + "; ".join(errs)
    print(f"car: {len(calls)} calls of DriveSound on the Game Boy ({frames} frames at random) replayed: "
          f"{bad} differ (wRev, wSfx*, hEngineMode, the engine's note and volume, the noises started and "
          f"their envelope and pitch); seen: " + ", ".join(f"{k} x{v}" for k, v in sorted(seen.items())))
    if first:
        print("   first:", first)
    # Sfx itself
    sbad = 0
    cases = {(s["a"], s["playing"], s["pri"], s["new"], s["newpri"]): s["out"] for s in sfx}
    for (a, playing, pri, new, newpri), out in cases.items():
        nes.poke("wSfxPtr", 0, playing)
        nes.poke("wSfxPri", pri)
        nes.poke("wSfxNew", new)
        nes.poke("wSfxNewPri", newpri)
        nes.poke("dbgSfx", a + 1)
        step()
        if (nes.peek("wSfxNew"), nes.peek("wSfxNewPri")) != out:
            sbad += 1
            first = first or f"Sfx {a} with {playing, pri, new, newpri}: {nes.peek('wSfxNew'), nes.peek('wSfxNewPri')} for {out}"
    kinds = {}
    for s in sfx:
        kinds[s["a"]] = kinds.get(s["a"], 0) + 1
    print(f"car: {len(sfx)} calls of Sfx ({', '.join(f'{k}: {v}' for k, v in sorted(kinds.items()))}), "
          f"{len(cases)} different cases replayed: {sbad} differ")
    return not bad and not sbad


# ----------------------------------------------------------------------------------------
# cost: cycles a frame
def check_cost():
    rom, lbl = build_nes()
    TURN = 24                                           # the idle loop in the test mode
    FRAME = CPU / FPS

    def frames(nes, n, each=None):
        out = []
        last = nes.peek("idle") | nes.peek("idle", off=1) << 8
        for f in range(n):
            if each:
                each(f)
            nes.run()
            now = nes.peek("idle") | nes.peek("idle", off=1) << 8
            if not now & 255 and (now - last) & 0xFFFF < 700:
                now = now + 256 & 0xFFFF                # (stopped between the count's two bytes)
            turns = (now - last) & 0xFFFF
            wraps = (last & 255) + turns >> 8
            out.append(FRAME - turns * TURN - wraps * 4)
            last = now
        return np.array(out)
    nes = nes_start(rom, lbl, 0)
    nes.run(10)
    bank = nes.peek("musBank")
    nes.poke("musBank", 0)
    nes.run(2)
    base = frames(nes, 600).mean()
    nes.poke("musBank", bank)
    worst_all = 0
    for track, song in enumerate(G.SONGS):
        src = G.Song(song)
        n = len(src.orders[0]) * 64 * src.s["tempo"] + 200
        nes = nes_start(rom, lbl, track)
        first = frames(nes, 1)[0] - base
        song_only = frames(nes, n) - base

        def busy(f):                                    # the engine's note and a noise started every frame
            nes.poke("wEngine", 0)
            nes.poke("sEngVol", 6)
            nes.poke("sEngFreq", 14 + f % 217)
            nes.poke("sndBusy", 0)
            nes.poke("sNoiTrig", f & 255)
        nes = nes_start(rom, lbl, track)
        frames(nes, 1)
        full = frames(nes, n, busy) - base
        worst_all = max(worst_all, full.max(), first)
        print(f"{song}: {n} frames: the song alone {song_only.mean():.0f} cycles a frame on average, "
              f"{song_only.max():.0f} at most; with the engine's note and a noise effect starting every frame "
              f"{full.mean():.0f}, {full.max():.0f}; the frame a song starts {first:.0f}")
    print(f"cost: at most {worst_all:.0f} cycles in a frame (measured by the idle loop's turns, {TURN} cycles each)")
    return worst_all < 3000


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else None
    if what == "all":                                   # (each in a process of its own: the core
        codes = [subprocess.call([sys.executable, __file__, w])    # takes one ROM a process)
                 for w in ("songs", "audio", "car", "cost")]
        sys.exit(max(codes))
    ok = {"songs": lambda: check_songs(n or 6000), "audio": lambda: check_audio(n or 20),
          "car": lambda: check_car(n or 4000), "cost": check_cost}[what]()
    sys.exit(0 if ok else 1)
