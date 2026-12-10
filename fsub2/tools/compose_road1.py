#!/usr/bin/env python3
"""Road 1 (level 5), transcribed from the recording road.opus 47:07-48:32 as closely as a Game Boy allows.

The user (2026-12-10): "that sounds nothing at all like the recording I made ... make it as faithful as
possible"; "it should sound like an impressive long haul night driving song". So this one is a transcription,
not a reinterpretation. How it was read (scratch tools, not kept): demucs (htdemucs) split the clip into
drums, bass and the rest; the beat is a steady 122.0 bpm (the drums' onsets); the bass is pyin on its stem;
chords, stabs and lines are basic-pitch and the constant-Q spectrum of the "other" stem, read on a 16th grid.

What the recording has, bar by bar (16 rows a bar, 4 bars a pattern):
  bars  0-15  intro: a held D5+D6 drone over stabs on 16ths 2, 5 and 8 of a bar. The stabs are one chord shape
              moved in parallel (a root, a 6th and a 10th above it: arpeggio 09F) on F F G A | F F E A.
              Half-time drums (a kick on beats 2 and 4, open hats off the beat); four kicks from bar 8, a fill at 12.
  bars 16-23  groove: bass Bb | Bb | C | D (falling to A), held. A pad pumping on every beat (sidechained to the
              kick: here a hit on the 16th after each kick, fading), a minor triad shape Dm Dm Am Dm over that bass
              (= Bbmaj7, Bbmaj7, C6, Dm). Kick on every beat, open hats between. Bell plinks (G6, C7) at first.
  bars 24-31  the same with the synth riff on top: a low note on the second 16th, then a high one held (C6 C6 D6 A).
  bars 32-39  breakdown: no kick; the bass hits off the beat (Bb | Bb | F | D, walking A G F), the pad goes on,
              a falling G G F E line.
The song then loops to bar 16 (the intro plays once). Tempo: the driver counts whole frames, so rows are
8, 7, 7, 7 frames a beat (effect F on the drums) = 29 frames a beat = 123.6 bpm (the recording: 122.0).

Channel 2 is the engine's in a race, so channel 1 has what must be heard: the stabs, then the pad, then the
riff and the breakdown's line (the pad moves to channel 2 under them); channel 2 has the drone and the bells.

usage: compose_road1.py SOUNDDIR
"""
import os
import sys

import uge
from compose_road import midi

ROWS = 64
CUT = "-"                      # a rest: note cut (effect E00)


def line(text):
    """'.:1 D5:4 A5:1 C6:10' -> [(row, midi or CUT, length)] for one 16-row bar."""
    out, row = [], 0
    for tok in text.split():
        name, _, n = tok.partition(":")
        n = int(n or 1)
        if name == CUT:
            out.append((row, CUT, n))
        elif name != ".":
            out.append((row, midi(name), n))
        row += n
    if row != 16:
        raise SystemExit(f"a bar is 16 rows, this is {row}: {text}")
    return out


# ---- the parts, bar by bar ------------------------------------------------------------------
STAB_ROOTS = "F3 F3 G3 A3 F3 F3 E3 A3"                     # intro stabs (shape 09F), an 8-bar cycle
BASS = {
    9: ".:5 C2:2 -:6 C2:2 -:1", 10: ".:13 Eb1:1 E1:2", 11: "E1:1 D1:2 Eb1:2 E1:1 -:10", 15: ".:14 C2:1 B1:1",
    16: "Bb1:11 -:4 C2:1", 17: "Bb1:15 B1:1", 18: "C2:7 Ab1:1 E1:1 D1:1 Eb1:1 D1:1 Eb1:2 E1:2", 19: "D2:10 A1:6",
    20: "Bb1:11 -:5", 21: "Bb1:15 -:1", 22: "C2:11 -:5", 23: "D2:10 A1:5 -:1",
    24: "Bb1:11 -:5", 25: "Bb1:16", 26: "C2:11 -:5", 27: "D2:10 A1:5 -:1",
    28: "Bb1:11 -:5", 29: "Bb1:16", 30: "C2:11 -:5", 31: "D2:10 A1:2 G1:1 F1:2 -:1",
    32: ".:1 Bb1:2 -:13", 33: ".:1 Bb1:2 -:7 Bb1:5 -:1", 34: ".:1 F1:2 -:13", 35: ".:1 D1:2 -:6 A1:3 G1:1 F1:2 -:1",
    36: ".:1 Bb1:2 -:13", 37: ".:1 Bb1:2 -:6 Bb1:7", 38: ".:1 F1:2 -:13", 39: ".:1 D1:2 -:6 A1:4 F1:2 -:1",
}
PAD = {16: "D4", 17: "D4", 18: "A3", 19: "D4"}            # pad shape 037 on this note, a hit every beat
for b in range(20, 32):
    PAD[b] = PAD[16 + (b % 4)]
for b in range(32, 40):
    PAD[b] = ["D4", "D4", "A3", "D4"][b % 4]               # breakdown: Bb Bb F D under it
RIFF = {
    24: ".:1 D5:1 F5:4 A5:10", 25: ".:1 A5:4 A5:1 A5:3 D5:2 D5:2 E5:2 A5:1",
    26: ".:1 E5:4 G5:1 D6:1 G5:2 G5:7", 27: ".:2 F5:3 A5:9 G5:2",
    28: ".:1 D5:4 A5:1 C6:4 A5:1 A5:2 A5:3", 29: ".:1 A5:4 A5:1 C6:5 D5:5",
    30: ".:1 G5:4 G5:1 D6:3 G5:7", 31: ".:1 F5:1 F5:4 A5:5 A5:3 G5:2",
    32: ".:1 D5:2 G5:2 G5:1 F5:10", 33: ".:9 G5:5 D5:2",
    34: ".:1 A5:2 G5:2 G5:1 F5:3 E5:7", 35: ".:6 F5:3 E5:4 F5:1 G5:2",
    36: ".:2 D5:1 G5:2 G5:1 F5:4 E5:1 E5:5", 37: ".:1 F5:5 F5:3 G5:7",
    38: ".:1 A5:2 G5:2 G5:1 F5:3 E5:7", 39: ".:1 F5:1 F5:1 G5:3 F5:10",
}
DRONE = {  # channel 2 in the intro: the D drone (octave shimmer 0C0), its moves, the bells
    7: "D5:12 A5:4", 8: "A5:2 D5:11 G6:1 D5:2", 9: "D5:5 G6:1 D5:7 G6:1 D5:2", 10: "D5:5 G6:1 D5:7 C7:1 D5:2",
    11: "D5:8 F5:5 A5:3", 15: "D5:15 G6:1",
}
BELLS = {16: ".:7 G6:1 .:7 G6:1", 17: ".:7 G6:1 .:7 G6:1", 18: "G6:1 .:6 C7:1 .:8"}
DRUMS = {}
for b in range(0, 8):
    DRUMS[b] = "..o.K.o...o.K.o."                        # half-time: a kick on beats 2 and 4
for b in range(8, 11):
    DRUMS[b] = "K.h.K.h.K.h.K.h."
DRUMS[11] = "K.h.K.h.K...S.SS"
DRUMS.update({12: "KSKSK.KSKSKK.SKS", 13: "KK.S.SK..K.SS...", 14: "KS....KS........", 15: "..K.....S......."})
for b in range(16, 32):
    DRUMS[b] = "K.o.K.o.K.o.K.o."
DRUMS[23] = "K.o.K.o.K.o.KSS."
DRUMS[31] = "K.o.K.o.K...KSSS"
for b in range(32, 40):
    DRUMS[b] = "..o.K.o...o.K.o."
DRUMS[39] = "..o.K.o...o.SSSS"
NOISE = {"K": (36, 3), "S": (38, 2), "h": (54, 1), "o": (58, 4)}  # noise note (higher = brighter), instrument


def compose(outdir):
    u = uge.blank_song()
    u["name"], u["artist"] = "Road 1", "fsub"
    u["comment"] = "Level 5; transcribed from road.opus 47:07-48:32 by tools/compose_road1.py"
    u["tempo"] = 7

    def ins(kind, name, **f):
        i = uge.blank_instrument(kind)
        i["name"] = name
        i.update(f)
        return i

    u["duty"][0] = ins(0, "Stab", duty=2, volume=12, vol_dir=1, vol_change=1)
    u["duty"][1] = ins(0, "Pump", duty=2, volume=8, vol_dir=1, vol_change=3)    # a hit after each kick
    u["duty"][2] = ins(0, "Drone", duty=1, volume=5, vol_dir=1, vol_change=0)
    u["duty"][3] = ins(0, "Lead", duty=2, volume=9, vol_dir=1, vol_change=6)      # under the pad, as recorded
    u["duty"][4] = ins(0, "Bell", duty=2, volume=8, vol_dir=1, vol_change=1)
    u["wave"][0] = ins(1, "Bass", wave_volume=1, wave=0)
    u["noise"][0] = ins(2, "Hat", volume=5, vol_dir=1, vol_change=1, length=4, length_enabled=True)
    u["noise"][1] = ins(2, "Clap", volume=11, vol_dir=1, vol_change=2, length=16, length_enabled=True)
    u["noise"][2] = ins(2, "Kick", volume=15, vol_dir=1, vol_change=2, length=0, length_enabled=False)
    u["noise"][3] = ins(2, "Open hat", volume=5, vol_dir=1, vol_change=3, length=32, length_enabled=True)
    # the kick falls in pitch a frame at a time (a subpattern: 36 = the note struck) to a low rumble and stays:
    # the recording's kick is the loudest thing in its low end
    kick = u["noise"][2]
    kick["sub_enabled"] = True
    for row, note in enumerate((36, 24, 12, 0)):
        kick["subpattern"][row]["note"] = note
    kick["subpattern"][3]["jump"] = 4                     # row 3 jumps to itself
    u["waves"][0] = [15 - i // 2 for i in range(32)]                              # a saw, for the synth bass

    def blank():
        return [uge.blank_cell() for _ in range(ROWS)]

    def put(cells, row, note, inst, effect=0, param=0):
        if note is not None:
            if not 0 <= note < 72:
                raise SystemExit(f"note {note} out of range")
            cells[row]["note"], cells[row]["instrument"] = note, inst
        if effect or param:
            cells[row]["effect"], cells[row]["param"] = effect, param

    def melody(cells, r0, text, inst, arp=0, offset=36):
        for row, m, n in line(text):
            if m == CUT:
                put(cells, r0 + row, None, 0, 0xE, 0x00)
                continue
            put(cells, r0 + row, m - offset, inst, 0 if not arp else 0x0, arp)
            if arp:
                for k in range(1, n):
                    put(cells, r0 + row + k, None, 0, 0x0, arp)

    patterns = {}

    def pattern(cells):
        for idx, old in u["patterns"].items():
            if old == cells:
                return idx
        u["patterns"][len(u["patterns"])] = cells
        return len(u["patterns"]) - 1

    def section(first_bar, last=False):
        ch1, ch2, ch3, ch4 = blank(), blank(), blank(), blank()
        for i in range(4):
            b, r0 = first_bar + i, i * 16
            if b < 16:                                            # intro: stabs on 1, drone on 2
                root = midi(STAB_ROOTS.split()[b % 8]) - 36
                for s in (2, 5, 8):
                    put(ch1, r0 + s, root, 1, 0x0, 0x9F)
                    put(ch1, r0 + s + 1, None, 0, 0x0, 0x9F)
                melody(ch2, r0, DRONE.get(b, "D5:16"), 3, arp=0xC0)
            else:
                pad = midi(PAD[b]) - 36
                padch = ch2 if b in RIFF else ch1
                for s in (1, 5, 9, 13):                           # just after each kick, then fading
                    put(padch, r0 + s, pad, 2, 0x0, 0x37)
                    for k in range(1, 4):
                        if s + k < 16:
                            put(padch, r0 + s + k, None, 0, 0x0, 0x37)
                if b in RIFF:
                    melody(ch1, r0, RIFF[b], 4)
                if b in BELLS:
                    melody(ch2, r0, BELLS[b], 5)
            if b in BASS:
                melody(ch3, r0, BASS[b], 1, offset=24)            # wave: index 0 = C1
            for s, d in enumerate(DRUMS[b]):
                if d != ".":
                    n, inst = NOISE[d]
                    put(ch4, r0 + s, n, inst)
        for r in range(ROWS):                                     # 8, 7, 7, 7 frames a beat
            if r % 4 == 0:
                ch4[r]["effect"], ch4[r]["param"] = 0xF, 8
            elif r % 4 == 1:
                ch4[r]["effect"], ch4[r]["param"] = 0xF, 7
        if last:                                                  # loop to the groove (order 4 = bar 16)
            ch4[ROWS - 1]["effect"], ch4[ROWS - 1]["param"] = 0xB, 4 + 1
        return tuple(pattern(c) for c in (ch1, ch2, ch3, ch4))

    bars = [0, 4, 8, 12, 16, 20, 24, 28, 32, 36]
    made = [section(b, last=(b == bars[-1])) for b in bars]
    for ch in range(4):
        u["orders"][ch] = [m[ch] for m in made]
    with open(os.path.join(outdir, "road1.uge"), "wb") as f:
        f.write(uge.write(u))
    frames = len(bars) * 16 * 29
    print(f"composed road1: {len(bars)} patterns ({len(u['patterns'])} distinct channel patterns), "
          f"{frames / 59.7275:.1f} s once through, loop {(len(bars) - 4) * 16 * 29 / 59.7275:.1f} s, 123.6 bpm")


if __name__ == "__main__":
    compose(sys.argv[1])
