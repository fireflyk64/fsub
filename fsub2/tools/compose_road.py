#!/usr/bin/env python3
"""Level 5's songs: four Game Boy reinterpretations of the recording road.opus, as hUGETracker files.

From the recording (times in road.opus), each analysed for key, tempo, chords, bass and drums:
  road1  47:07-48:32  D minor, 123 bpm: a D drone, then Bb | Bb | C | Gm D, then a breakdown
  road2  44:30-47:07  G minor, 123 bpm: Gm | D | Eb | Cm over a Bb pedal, a D | Eb | Cm middle
  road3   4:53-7:44   D minor, 143 bpm: the two-bar arpeggio riff over Bb C | Dm, an F | A bridge
  road4   7:44-9:50   G, 103 bpm: Eb | G rock pedal, then a G minor section with a G-Bb-G call
They are reinterpretations: the melodies are new lines over the recording's harmony and riffs,
set at racing tempos (a 16th note a row: tempo 6 = 149 bpm, tempo 7 = 128 bpm).

Like compose_songs.py this only seeds the .uge files: from then on each .uge is the song. Open
it in hUGETracker, edit, save, rebuild. Running this again overwrites those edits.

The game takes channel 2 for the engine note, so each song is whole on channels 1, 3 and 4:
  ch1 lead (the tune or the riff)  ch2 chords (arpeggio)  ch3 wave bass  ch4 drums
The last pattern ends with a jump (effect B) back to the first pattern after the intro.

usage: compose_road.py SOUNDDIR [road1 road2 ...]
"""
import os
import sys

import uge

ROWS = 64
PC = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6,
      "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}
QUALITY = {"": (0, 4, 7), "m": (0, 3, 7), "5": (0, 7, 12), "sus4": (0, 5, 7), "7": (0, 4, 7, 10),
           "m7": (0, 3, 7, 10), "maj7": (0, 4, 7, 11), "sus2": (0, 2, 7)}
DRUM = {"K": (36, 3), "S": (18, 2), "h": (4, 1), "o": (2, 1)}   # noise note, instrument (1 = hat)
LONG = 6                        # a lead note this many rows or longer uses the slow-fading instrument


def midi(name):
    """'A5', 'F#4', 'Bb5' -> MIDI number (A4 = 69)."""
    return PC[name[:-1]] + 12 * (int(name[-1]) + 1)


def tune(text):
    """'A5:2 F5:2 . Bb4:4' -> [(row, midi, length)]: a note lasts :n rows (default 1); '.' is a rest row."""
    out, row = [], 0
    for tok in text.split():
        name, _, n = tok.partition(":")
        n = int(n or 1)
        if name not in (".", "-"):
            out.append((row, midi(name), n))
        row += n
    if row != ROWS:
        raise SystemExit(f"a 4-bar line must be {ROWS} rows, this is {row}: {text}")
    return out


def chord(name):
    """'Gm', 'Bb/D', 'Dsus4' -> (root pitch class, chord tones as intervals, bass pitch class)."""
    name, _, bass = name.partition("/")
    root = name[:2] if len(name) > 1 and name[1] in "#b" else name[:1]
    tones = QUALITY[name[len(root):]]
    return PC[root], tones, PC[bass] if bass else PC[root]


def bars(text):
    """'Bb | Bb | C | Gm D' -> 64 rows of chord names (a bar split evenly between its chords)."""
    rows = []
    for bar in text.split("|"):
        names = bar.split()
        for r in range(16):
            rows.append(names[r * len(names) // 16])
    if len(rows) != ROWS:
        raise SystemExit("a section is 4 bars: " + text)
    return rows


def near(pc, around):
    """The pitch with pitch class pc nearest to `around`."""
    return min(range(around - 6, around + 7), key=lambda p: (p % 12 != pc, abs(p - around)))


# ----------------------------------------------------------------------------------------
# The songs. Each section is 4 bars (one pattern): chords, a lead line (or none), and which
# arpeggio, bass and drum figures it uses. Figures are one bar of 16 rows:
#   arp:  digits = chord tone index (0 root, 1 third, 2 fifth, 3 next root/seventh...), '.' none
#   bass: R root, O root an octave up, F fifth, '.' none    drums: K kick, S snare, h hat, o open hat
SONGS = {}

SONGS["road1"] = dict(      # 47:07-48:32: D drone intro, Bb Bb C Gm-D groove, F-G-A breakdown
    title="Road 1", tempo=6, lead_duty=2, arp_duty=1, lead_vol=12, arp_vol=6,
    wave=[15, 15, 15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0, 0, 0, 1, 2, 4, 6, 8, 10,
          12, 13, 14, 15, 15, 15],
    arp_low=62,
    sections={
        "i1": dict(chords="D5 | D5 | D5 | D5",
                   lead="D5:2 D5:2 D6:2 .:2 D5:2 .:2 D4:2 D5:2 .:2 D5:2 D4:2 .:2 D5:2 .:2 A5:2 G5:2 "
                        "D5:2 D5:2 D6:2 .:2 D5:2 .:2 D4:2 D5:2 .:2 D5:2 D4:2 .:2 D5:2 .:2 A5:2 G5:2",
                   arp="0.2.0.2.0.2.0.2.", bass="R.......R.....R.", drums="h.h.h.h.h.h.h.hh"),
        "i2": dict(chords="Dm | Dm | G/D | A/D",
                   lead=None, arp="0.2.1.2.0.2.1.2.", bass="R.R.O.R.R.R.O.R.", drums="K.h.K.h.K.h.K.hS"),
        "a1": dict(chords="Bbmaj7 | Bbmaj7 | C | Gm D",
                   lead="F5:2 Bb5:2 D6:4 C6:2 Bb5:2 A5:4 F5:2 Bb5:2 D6:4 F6:4 E6:2 D6:2 "
                        "E6:4 C6:2 G5:2 C6:4 E6:4 D6:4 Bb5:4 A5:4 F#5:4",
                   arp="0.1.2.1.0.1.2.1.", bass="R.R.O.R.R.R.O.R.", drums="K.h.S.hKK.h.S.hh"),
        "a2": dict(chords="Bbmaj7 | Bbmaj7 | C | Gm D",
                   lead="F5:2 Bb5:2 D6:4 C6:2 Bb5:2 A5:4 F5:2 Bb5:2 D6:4 F6:4 G6:2 F6:2 "
                        "E6:4 G6:4 E6:2 C6:2 G5:4 Bb5:2 A5:2 G5:2 Bb5:2 A5:8",
                   arp="0.1.2.1.0.1.2.1.", bass="R.R.O.R.R.R.O.R.", drums="K.h.S.hKK.h.S.hh", fill=True),
        "b1": dict(chords="Dm | Bbmaj7 | F | C",
                   lead="A5:2 G5:2 F5:2 E5:2 F5:4 D5:4 F5:2 G5:2 A5:4 G5:4 F5:4 "
                        "A5:2 Bb5:2 C6:4 A5:4 F5:4 G5:2 A5:2 G5:2 F5:2 E5:4 C5:4",
                   arp="01210121", bass="R...R...R...R.O.", drums="K.h.h.h.S.h.h.h."),
        "b2": dict(chords="Dm | Bbmaj7 | Gm | A",
                   lead="A5:2 G5:2 F5:2 E5:2 F5:4 D5:4 F5:2 G5:2 A5:4 Bb5:4 D6:4 "
                        "D6:2 C6:2 Bb5:4 G5:4 Bb5:4 A5:4 C#6:4 E6:4 A6:4",
                   arp="01210121", bass="R...R...R...R.O.", drums="K.h.h.h.S.h.h.h.", fill=True),
    },
    order="i1 i2 a1 a2 b1 b2 a1 a2",
    loop_to=2,
)

SONGS["road2"] = dict(      # 44:30-47:07: Gm D Eb Cm under a Bb pedal; D Eb Cm middle; Bb F lift
    title="Road 2", tempo=6, lead_duty=1, arp_duty=2, lead_vol=12, arp_vol=6,
    wave=[0, 2, 4, 6, 8, 10, 12, 14, 15, 15, 15, 15, 14, 12, 10, 8, 6, 4, 2, 0, 0, 0, 0, 0, 0, 0,
          0, 0, 0, 0, 0, 0],
    arp_low=62,
    sections={
        "i1": dict(chords="Gm | D/F# | Eb | Cm",
                   lead=None, arp="2.2.2.2.2.2.2.2.", bass="R..R..R.O..R..R.", drums="h.hhh.hhh.hhh.ho"),
        "a1": dict(chords="Gm | D | Ebmaj7 | Cm",
                   lead="G5:2 Bb5:2 D6:4 C6:2 Bb5:2 G5:4 F#5:2 A5:2 D6:4 C6:2 A5:2 F#5:4 "
                        "G5:2 Bb5:2 Eb6:4 D6:2 Bb5:2 G5:4 C6:4 Bb5:2 G5:2 Eb5:4 D5:4",
                   arp="0120312001203120", bass="R..R..R.O..R..R.", drums="K.h.S.h.K.KhS.h."),
        "a2": dict(chords="Gm | D | Ebmaj7 | Cm D",
                   lead="G5:2 Bb5:2 D6:4 F6:4 Eb6:2 D6:2 F#6:4 D6:2 A5:2 C6:4 A5:4 "
                        "Bb5:2 C6:2 Eb6:4 G6:4 F6:2 Eb6:2 D6:4 C6:2 Bb5:2 A5:4 F#5:4",
                   arp="0120312001203120", bass="R..R..R.O..R..R.", drums="K.h.S.h.K.KhS.h.", fill=True),
        "b1": dict(chords="D | D | Ebmaj7 | Cm",
                   lead="A5:8 F#5:4 A5:4 D6:8 C6:4 A5:4 Bb5:8 G5:4 Bb5:4 C6:4 Eb6:4 D6:4 C6:4",
                   arp="0.1.2.3.2.1.0.2.", bass="R.R.R.R.O.R.R.R.", drums="K.h.S.h.K.h.S.hS"),
        "b2": dict(chords="Ebmaj7 | D | Ebmaj7 | Cm D",
                   lead="Bb5:8 Eb6:4 G6:4 F#6:8 D6:4 A5:4 G6:4 F6:4 Eb6:4 D6:4 C6:4 D6:4 F#6:4 A6:4",
                   arp="0.1.2.3.2.1.0.2.", bass="R.R.R.R.O.R.R.R.", drums="K.h.S.h.K.h.S.hS", fill=True),
        "c1": dict(chords="Bb | F | Dm | A",
                   lead="D6:4 F6:4 Bb5:8 C6:4 A5:4 F5:8 A5:4 D6:4 F6:4 E6:4 E6:8 C#6:8",
                   arp="0120312001203120", bass="R.O.R.O.R.O.R.O.", drums="K.hhS.hhK.hhS.hK"),
        "c2": dict(chords="Bb | F | Gm | D",
                   lead="D6:4 F6:4 Bb6:8 A6:4 F6:4 C6:8 Bb5:4 D6:4 G6:4 Bb5:4 A5:4 F#5:4 A5:4 D6:4",
                   arp="0120312001203120", bass="R.O.R.O.R.O.R.O.", drums="K.hhS.hhK.hhS.hK", fill=True),
    },
    order="i1 a1 a2 b1 b2 a1 a2 c1 c2",
    loop_to=1,
)

SONGS["road3"] = dict(      # 4:53-7:44: the arpeggio riff over Bb C | Dm, an F | A bridge
    title="Road 3", tempo=6, lead_duty=2, arp_duty=1, lead_vol=11, arp_vol=6,
    wave=[15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
          0, 0, 0, 0, 0, 0, 0],
    arp_low=60,
    sections={
        "i1": dict(chords="F | A | Bb | Dm",
                   lead="A4:2 F4:2 F5:2 F4:2 C5:2 F4:2 E4:2 F4:2 C#5:2 E5:2 A4:2 E5:2 C#5:2 A4:2 E4:2 A4:2 "
                        "Bb4:2 F4:2 F5:2 F4:2 D5:2 F4:2 Bb4:2 F4:2 D5:2 A4:2 F5:2 D5:2 A5:2 F5:2 D5:2 A4:2",
                   arp=None, bass="R.......R.......", drums="h...h...h...h.hh"),
        "r1": dict(chords="Bbmaj7 C | Dm | Bbmaj7 C | Dm",
                   lead="A5:2 F5:2 Bb4:2 F5:2 F4:2 F5:2 E5:2 C5:2 C5:2 A4:2 D5:2 D4:2 A4:2 A5:2 Bb5:2 D5:2 "
                        "A5:2 F5:2 Bb4:2 F5:2 F4:2 F5:2 E5:2 C5:2 C5:2 A4:2 D5:2 D4:2 A4:2 A5:2 Bb5:2 D5:2",
                   arp="0.1.2.1.0.1.2.1.", bass="R.R.R.R.O.R.R.R.", drums="K.hhS.hhK.hhS.hK"),
        "r2": dict(chords="Bbmaj7 C | Dm | Bbmaj7 F/A | Dm",
                   lead="A5:2 F5:2 Bb4:2 F5:2 F4:2 F5:2 E5:2 C5:2 C5:2 A4:2 D5:2 D4:2 A4:2 A5:2 Bb5:2 D5:2 "
                        "A5:2 F5:2 Bb4:2 F5:2 C5:2 F5:2 A5:2 C6:2 D6:2 A5:2 F5:2 D5:2 A4:2 D5:2 F5:2 A5:2",
                   arp="0.1.2.1.0.1.2.1.", bass="R.R.R.R.O.R.R.R.", drums="K.hhS.hhK.hhS.hK", fill=True),
        "b1": dict(chords="Fmaj7 | A | Fmaj7 | A7",
                   lead="C6:6 A5:2 F5:4 A5:4 C#6:6 E6:2 A6:8 C6:6 A5:2 F6:4 E6:4 E6:4 C#6:4 A5:4 G5:4",
                   arp="0120312001203120", bass="R.O.R.O.R.O.R.O.", drums="K.h.S.h.K.h.S.hh"),
        "b2": dict(chords="Fmaj7 | A | Bbmaj7 | C",
                   lead="A5:2 C6:2 F6:4 E6:2 C6:2 A5:4 C#6:2 E6:2 A6:4 G6:2 E6:2 C#6:4 "
                        "D6:2 F6:2 Bb6:4 A6:2 F6:2 D6:4 E6:4 G6:4 C6:4 E6:4",
                   arp="0120312001203120", bass="R.O.R.O.R.O.R.O.", drums="K.h.S.h.K.h.S.hh", fill=True),
        "c1": dict(chords="Bbmaj7 C | Dm | Bbmaj7 C | Dm",
                   lead="D6:6 C6:2 Bb5:4 C6:4 A5:8 F5:4 A5:4 D6:6 E6:2 F6:4 G6:4 A6:8 F6:4 D6:4",
                   arp="riff", bass="R.R.R.R.O.R.R.R.", drums="K.hhS.hhK.hhS.hK"),
        "c2": dict(chords="Bbmaj7 C | Dm | Bbmaj7 C | Dm",
                   lead="Bb6:4 A6:4 G6:4 E6:4 F6:8 D6:8 D6:4 C6:4 Bb5:4 C6:4 D6:12 A5:4",
                   arp="riff", bass="R.R.R.R.O.R.R.R.", drums="K.hhS.hhK.hhS.hK", fill=True),
    },
    riff="A5:2 F5:2 Bb4:2 F5:2 F4:2 F5:2 E5:2 C5:2 C5:2 A4:2 D5:2 D4:2 A4:2 A5:2 Bb5:2 D5:2 "
         "A5:2 F5:2 Bb4:2 F5:2 F4:2 F5:2 E5:2 C5:2 C5:2 A4:2 D5:2 D4:2 A4:2 A5:2 Bb5:2 D5:2",
    order="i1 r1 r2 b1 b2 c1 c2 r1 r2 b1 b2",
    loop_to=1,
)

SONGS["road4"] = dict(      # 7:44-9:50: a G pedal under Eb | G, a G minor section with the G-Bb-G call
    title="Road 4", tempo=7, lead_duty=3, arp_duty=2, lead_vol=12, arp_vol=6,
    wave=[15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 0, 0, 0, 0, 0, 0, 0, 0,
          0, 0, 0, 0, 0, 0, 0, 0],
    arp_low=55,
    sections={
        "i1": dict(chords="G5 | G5 | Eb5/G | F5/G",
                   lead=None, arp="0.0.1.0.0.1.0.2.", bass="R.R.RR.RR.R.RR.O", drums="K.K.h.hKK.K.h.hh"),
        "a1": dict(chords="Ebmaj7/G | G | Ebmaj7/G | F/G",
                   lead="G5:4 Bb5:4 Eb6:6 D6:2 D6:8 B5:4 G5:4 G5:4 Bb5:4 Eb6:4 F6:4 F6:4 Eb6:4 D6:4 C6:4",
                   arp="0.0.1.0.0.1.0.2.", bass="R.R.RR.RR.R.RR.O", drums="K.KhS.hKK.KhS.hh"),
        "a2": dict(chords="Ebmaj7/G | G | Ebmaj7/G | F/G",
                   lead="G6:6 F6:2 Eb6:4 Bb5:4 B5:6 D6:2 G6:8 Bb5:4 C6:4 Eb6:4 G6:4 A6:4 F6:4 C6:4 A5:4",
                   arp="0.0.1.0.0.1.0.2.", bass="R.R.RR.RR.R.RR.O", drums="K.KhS.hKK.KhS.hh", fill=True),
        "b1": dict(chords="Gm | Gm | Cm | D",
                   lead="G5:2 Bb5:6 G5:4 D5:4 G5:2 Bb5:6 C6:4 D6:4 Eb6:2 D6:2 C6:4 G5:4 Eb5:4 F#5:4 A5:4 C6:4 D6:4",
                   arp="0121012101210121", bass="R...R.O.R...R.O.", drums="K.h.S.h.K.KhS.h."),
        "b2": dict(chords="Gm | Cm | Eb | D",
                   lead="G6:2 F6:2 D6:4 Bb5:4 G5:4 C6:2 Eb6:6 D6:4 C6:4 Bb5:8 G5:4 Eb5:4 D5:4 F#5:4 A5:4 C6:4",
                   arp="0121012101210121", bass="R...R.O.R...R.O.", drums="K.h.S.h.K.KhS.h.", fill=True),
    },
    order="i1 a1 a2 b1 b2 a1 a2",
    loop_to=1,
)




def shift(text, semis):
    """A line moved by semis semitones."""
    out = []
    for tok in text.split():
        name, colon, n = tok.partition(":")
        if name not in (".", "-"):
            m = midi(name) + semis
            name = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"][m % 12] + str(m // 12 - 1)
        out.append(name + colon + n)
    return " ".join(out)


def variant(base, title, sections=(), **changes):
    """A copy of a song with some sections replaced or added and other fields changed."""
    song = dict(SONGS[base], title=title, **changes)
    song["sections"] = dict(SONGS[base]["sections"])
    for name, fields in dict(sections).items():
        song["sections"][name] = dict(song["sections"].get(name, {}), **fields)
    return song


# Road 3's variations (the user, 2026-12-10: "I really love song 3 ... the callback [is] a little too
# high pitched"). The callback is c1/c2, where the riff's chords come back after the bridge.
R3 = SONGS["road3"]["sections"]
LONGING = {   # the callback in the riff's own register: sighs from the maj7, the 9th over Dm, held
    "c1": dict(lead="A5:6 G5:2 F5:4 E5:4 F5:8 D5:4 E5:4 D5:4 F5:4 A5:4 G5:4 A5:12 E5:4"),
    "c2": dict(lead="Bb5:6 A5:2 G5:4 F5:4 E5:8 F5:4 A5:4 G5:4 F5:4 E5:4 C5:4 E5:8 D5:8"),
}
SONGS["road3a"] = variant("road3", "Road 3a", {   # as road3, the callback an octave lower
    "c1": dict(lead=shift(R3["c1"]["lead"], -12)), "c2": dict(lead=shift(R3["c2"]["lead"], -12))})
SONGS["road3b"] = variant("road3", "Road 3b", LONGING)
SONGS["road3c"] = variant("road3", "Road 3c", dict(LONGING, **{  # the long one: a darker riff turn, a breakdown
    "r3": dict(chords="Gm7 | Dm | Bbmaj7 | A",
               lead="Bb5:2 G5:2 D5:2 G5:2 G4:2 G5:2 F5:2 D5:2 C5:2 A4:2 D5:2 D4:2 A4:2 A5:2 Bb5:2 D5:2 "
                    "A5:2 F5:2 Bb4:2 F5:2 F4:2 F5:2 D5:2 Bb4:2 A4:2 C#5:2 E5:2 A5:2 G5:2 E5:2 C#5:2 A4:2",
               arp="0.1.2.1.0.1.2.1.", bass="R.R.R.R.O.R.R.R.", drums="K.hhS.hhK.hhS.hK", fill=True),
    "d1": dict(chords="Bbmaj7 C | Dm | Bbmaj7 C | Dm",          # the riff alone over the bass, half-time drums
               lead="A5:2 F5:2 Bb4:2 F5:2 F4:2 F5:2 E5:2 C5:2 C5:2 A4:2 D5:2 D4:2 A4:2 A5:2 Bb5:2 D5:2 "
                    "A5:2 F5:2 Bb4:2 F5:2 F4:2 F5:2 E5:2 C5:2 D5:16",
               arp=None, bass="R.......R.......", drums="K.......S......."),
    "d2": dict(chords="Gm | Gm | A | A",                    # building back: the riff climbs, a roll
               lead="Bb5:2 G5:2 D5:2 G5:2 G4:2 G5:2 F5:2 D5:2 Bb5:2 G5:2 D5:2 G5:2 A5:2 Bb5:2 C6:2 D6:2 "
                    "C#6:2 A5:2 E5:2 A5:2 A4:2 A5:2 G5:2 E5:2 A5:4 C#6:4 E5:2 G5:2 A5:2 C#6:2",
               arp="0.1.2.1.0.1.2.1.", bass="R.R.R.R.R.R.R.R.", drums="K...S...K.h.S.hh", fill=True),
}), order="i1 r1 r2 b1 b2 c1 c2 r1 r3 d1 d2 r1 r2 b1 b2 c1 c2 r1 r3")
SONGS["road3d"] = variant("road3", "Road 3d", LONGING, tempo=5)   # road3b, faster (179 bpm)
# road3d, but its opening at road3a's pace (the user, 2026-12-10: first "the first 16 seconds", then "if the
# speedup happened right at the song transition it would sound better... so more like at 19 or 19.5"): 149 bpm
# through i1 r1 r2, then 179 bpm from the bridge (b1, row 192 = 19.29 s) on, the loop included (the speed stays).
SONGS["road3e"] = variant("road3", "Road 3e", dict(LONGING, b1=dict(speed={0: 5})), tempo=6)


# ----------------------------------------------------------------------------------------
def compose(key, song, outdir):
    u = uge.blank_song()
    u["name"], u["artist"] = song["title"], "fsub"
    u["comment"] = "Level 5; reinterpreted from road.opus by tools/compose_road.py"
    u["tempo"] = song["tempo"]

    def instrument(kind, name, **fields):
        ins = uge.blank_instrument(kind)
        ins["name"] = name
        ins.update(fields)
        return ins

    u["duty"][0] = instrument(0, "Lead", duty=song["lead_duty"], volume=song["lead_vol"], vol_dir=1, vol_change=3)
    u["duty"][1] = instrument(0, "Chords", duty=song["arp_duty"], volume=song["arp_vol"], vol_dir=1, vol_change=1)
    u["duty"][2] = instrument(0, "Lead long", duty=song["lead_duty"], volume=song["lead_vol"], vol_dir=1, vol_change=6)
    u["wave"][0] = instrument(1, "Bass", wave_volume=1, wave=0)
    u["noise"][0] = instrument(2, "Hat", volume=6, vol_dir=1, vol_change=3, length=8, length_enabled=True)
    u["noise"][1] = instrument(2, "Snare", volume=12, vol_dir=1, vol_change=2, length=16, length_enabled=True)
    u["noise"][2] = instrument(2, "Kick", volume=15, vol_dir=1, vol_change=1, length=24, length_enabled=True)
    u["waves"][0] = list(song["wave"])

    def pattern(cells):                           # one copy of each distinct channel pattern
        for idx, old in u["patterns"].items():
            if old == cells:
                return idx
        u["patterns"][len(u["patterns"])] = cells
        return len(u["patterns"]) - 1

    def blank():
        return [uge.blank_cell() for _ in range(ROWS)]

    def put(cells, row, note, inst):
        if not 0 <= note < 72:
            raise SystemExit(f"{key}: note {note} out of the driver's range (C3..B8)")
        cells[row]["note"], cells[row]["instrument"] = note, inst

    def lead_cells(text):
        cells = blank()
        for row, m, n in tune(text):
            put(cells, row, m - 36, 3 if n >= LONG else 1)    # duty channels: index 0 = C2 (65 Hz)
        return cells

    names = song["order"].split()
    made = {}
    for i, name in enumerate(names):
        last = i == len(names) - 1
        if name in made and not last:
            continue
        sec = song["sections"][name]
        rows = bars(sec["chords"])
        lead = lead_cells(sec["lead"]) if sec["lead"] else blank()
        arp, bass, drums = blank(), blank(), blank()
        if sec["arp"] == "riff":
            arp = lead_cells(song["riff"])
            for c in arp:
                if c["instrument"]:
                    c["instrument"] = 2
                    c["note"] = min(c["note"] + 12, 71)           # an octave over the riff the lead had
        for r in range(ROWS):
            root, tones, bpc = chord(rows[r])
            fresh = r == 0 or rows[r] != rows[r - 1]
            if sec["arp"] and sec["arp"] != "riff":
                fig = sec["arp"] * (16 // len(sec["arp"]))
                ch = fig[r % 16]
                if ch != ".":
                    ladder = [p for p in range(song["arp_low"], song["arp_low"] + 30)
                              if (p - root) % 12 in [t % 12 for t in tones]]
                    put(arp, r, ladder[int(ch)] - 36, 2)
            b = sec["bass"][r % 16]
            if b != "." or fresh:
                low = near(bpc, 36)                               # wave: index 0 = C1 (32 Hz)
                if b == "O":
                    low += 12
                elif b == "F":
                    low = near((root + 7) % 12, 40)
                put(bass, r, low - 24, 1)
            d = sec["drums"][r % 16]
            if sec.get("fill") and r >= 56:                       # a fill into the next section
                d = "S" if r % 2 == 0 or r >= 60 else "K"
            if d != ".":
                n, inst = DRUM[d]
                put(drums, r, n, inst)
        for row, ticks in sec.get("speed", {}).items():           # a change of tempo (effect F)
            drums[row]["effect"], drums[row]["param"] = 0xF, ticks
        if last:                                                  # the loop: jump past the intro
            drums[ROWS - 1]["effect"], drums[ROWS - 1]["param"] = 0xB, song["loop_to"] + 1
        made[name if not last else name + "!"] = tuple(pattern(c) for c in (lead, arp, bass, drums))
    for ch in range(4):
        u["orders"][ch] = [made[n + "!" if i == len(names) - 1 else n][ch] for i, n in enumerate(names)]
    with open(os.path.join(outdir, key + ".uge"), "wb") as f:
        f.write(uge.write(u))
    ticks, speed = 0, song["tempo"]                               # once through, tempo changes counted
    for name in names:
        changes = song["sections"][name].get("speed", {})
        for r in range(ROWS):
            speed = changes.get(r, speed)
            ticks += speed
    secs = ticks / 59.73
    print(f"composed {key}: {len(names)} patterns, {secs:.0f} s once through, "
          f"{59.73 * 15 / song['tempo']:.0f} bpm")


if __name__ == "__main__":
    which = sys.argv[2:] or list(SONGS)
    for key in which:
        compose(key, SONGS[key], sys.argv[1])
