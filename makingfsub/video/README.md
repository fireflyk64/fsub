# F-Sub: the video

About eight minutes: a short intro over a race's first lap in grey, the same race turning to colour as lap 1 ends,
two more laps, then six minutes on how it works, built on the write-up's figures (fireflyk64.github.io/makingfsub).
`script.md` is the source of truth: what is said, and what is on screen while it is said. It uses the same format as
the Wing Commander, TIE and Raptor videos (`~/dev/dosbox3d/walkthrough`, whose `script.py` and `split_voice.py`
this uses), so the voice tools there cut a recording into beats the same way.

```sh
cd makingfsub/video
./make.sh race-plan.json race-plan-dmg.json              # replays, figure dumps, music bed, figs/ (~1 minute)
python3 sweep.py                                          # figs/v-sweep.mp4: f2-sweep.gif smooth at 60 fps, 2x
python3 build.py --plan                                   # the timeline
python3 build.py --guide                                  # the read-along: the words on screen at the pace
python3 build.py                                          # the video -> ~/Videos/fsub/fsub-how-it-works.mp4
```

## The race

`race-plan.json` is the race in the video: NEO CITY, the ARROW, RIVALS EASY, won by the planner (its finish
re-planned with `RESUME=plan.json@5400 PLACE_W=4000 HORIZON=180`: the first plan was passed 0.2 s from the line).
`race-plan-dmg.json` is a short one planned on the original Game Boy's ROM for the `dmg` beat. To plan anew:

```sh
LEVEL=2 CAR=0 HORIZON=96 node race.cjs plan new.json          # ~20 minutes for 3 laps (8 frames, ~16 choices each)
ROM=../../fsub2/build/dmg/fsub2.gb LEVEL=2 node race.cjs plan new-dmg.json 1500
```

Against NORMAL rivals the planner finished 2nd-3rd with the ARROW and nearly wrecked the COMET; EASY it wins.

`race-plan-dmg-full.json` is a whole race planned on the original Game Boy (1st). `node race.cjs keys PLAN OUT.bin`
records what the game read at each of its steps: fsub2's demo cartridges (`fsub2/demo`) drive those.

`race.cjs plan` drives fsub (the Color ROM) with a planner rather than a script: every 8 frames it saves the
emulator's state, tries a handful of choices for the next second and a half (a line across the road, steering
hard, lifting off, braking, firing a boost), and keeps the one that ends furthest along the lap, fastest, with the
least energy lost and the best place. It knows nothing about the track: boost pads, rivals, dirt and bends are found
by trying. The keys it chose are saved, and `play` replays them, frame for frame (binjgb is deterministic), once for
each COLOUR setting. COLOUR only paints, so the five replays are the same race, and the video can dissolve from the
grey one to a coloured one at any frame: it does so as lap 1 ends. The sound is made at 43,900 a second and played at
44,100, so that one game frame is one video frame at 60 a second (the game runs at 59.73).

The grey race is COLOUR OFF on the Game Boy Color, not the original Game Boy: the original's build draws 30
pictures a second and its race would differ. The original Game Boy's own capture is the `dmg` beat near the end.

## Recording the voice

1. Watch `fsub-how-it-works-guide.mp4` once with the sound off: the words run along the bottom at the pace the
   picture gives them (190 words a minute), the word being said in yellow.
2. Read along with it, out loud, two or three times, a chapter at a time. When you can stay with the yellow word,
   you are at pace. Where you can't, that line is too long: say so and it gets cut, rather than you rushing it.
3. Record `fsub-how-it-works-READ.md` straight through, a breath between paragraphs, on camera if you want the
   face circle. Slips: stop, breathe, say the whole paragraph again. The splitter keeps the last complete read.
4. Then:

```sh
asr="$HOME/.cache/wcdemo/asr/venv/bin/python"
"$asr" ~/dev/dosbox3d/walkthrough/split_voice.py --script=$PWD/script.md \
    --model=mobiuslabsgmbh/faster-whisper-large-v3-turbo TAKE.mov
python3 build.py
```

Every beat then lasts as long as you took to say it, and every `{cue}` lands on the word you said.

## Coaching: fast without sounding rushed

Your TIE narration averaged 183 words a minute; this script is timed at 190. That is only 4% faster, so the speed
comes from the script, not from talking faster: short sentences, one idea each, and no pauses inside a beat. What
bores viewers is rarely the speed of the words; it is the gaps between them and a picture that waits for the voice.

- **Pause only at the paragraph breaks.** Inside a paragraph, a full stop is a beat, not a breath. The build adds
  air between beats (0.12 s before, 0.22 s after); it can't take it out of the middle.
- **Land on the last word of each sentence, then go.** Don't trail off. Downward inflection, then straight into
  the next sentence.
- **Stress one word per sentence**, the new thing: "one more *register*", "*every* row a different width",
  "ROM is *cheap*". Everything else is said lightly and quickly.
- **Numbers**: say them the short way, as written in READ.md: "one-oh-three", "two twenty-eight" is fine if it is
  easier than "two hundred and twenty-eight" (tell me and the script changes to match). Practise the number-heavy
  lines (`scy`, `scan`, `outline`) on their own first.
- **Register names**: say the letters, "S-C-Y", "S-C-X", "L-C-D-C", the way they are labelled on screen.
- **Energy**: stand up, sit forward, or smile while reading; it raises the pitch and the pace by itself. Read a
  touch louder than feels natural.
- **Warm up** with the intro three times before recording: it is the paragraph that sets the pace for the rest.
- **Don't fix it live**: a stumble costs nothing; say the paragraph again from its start.

If a paragraph still feels crammed after a few read-alongs, it is the script's fault: mark it in READ.md and I'll
cut words rather than ask for more speed.
