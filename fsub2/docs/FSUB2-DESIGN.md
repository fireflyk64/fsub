# FSUB2 design: what it is, how it works today, what was learned

> Written 2026-11-30 about the 30 Hz fsub2, before the rewrite that is now `fsub2/`. That game's
> source (its `render.asm`, `tools/export_design.py`, ...) is at the git tag `fsub2-30hz`; paths
> below are as they were then.

This is a knowledge dump for someone who will design fsub2 again from scratch (a cleanroom
rewrite). It says what the game is, how the current build makes its picture, what every part
costs, what was tried, and where the current method runs out. It contains no code. The art,
track data, driving numbers, songs and captures of the running game are in `design/`
(`design/README.md` lists them; `tools/export_design.py` regenerates them).

Numbers are from the build `BORDER=2 VANISH=87 FARON=1 PHYS=60` (the one on the web page) unless
they say otherwise. Longer measurement logs are in `perf-notes.md`.

Contents:

1. What the game is
2. The platform and its budget
3. The screen
4. How the picture is made (the technique)
5. The road renderer, step by step
6. Scheduling: 30 pictures a second, each shown for two frames
7. Where the time goes
8. Driving, rivals, objects, tracks
9. Sound
10. Link play and the web page
11. What was tried, and what happened
12. Where the current design runs out
13. Decisions the owner has made
14. Starting points for a new design
15. How it was tested and measured
16. Glossary

---

## 1. What the game is

fsub2 is a hover-car racer for the Game Boy Color only (CGB mode, double speed), in the manner
of SNES F-Zero: a flat track seen from behind the car, seven rivals, four tracks, a tunnel
short cut, boost pads, dirt, ramps, barriers, a recharge strip, three laps.

It is the sequel to fsub, which runs on the original Game Boy. fsub fakes its corners: the road
picture is slid sideways per scanline, so a bend is a lean of at most a few tens of pixels and
the car never really turns. **fsub2's reason to exist is true corners**: the course has a real
2D shape, the car has a heading, and a 90-degree bend is seen as a road running off across the
screen. That one feature is what costs everything described below.

The target the owner set: "a-grade perf material with smooth play and no weird twitchy hitches
or visual glitches". In numbers: the road redrawn 30 times a second, every picture on screen
for exactly two frames, nothing popping in the distance.

Game content (all of it should survive a rewrite unless the owner says otherwise):

- **Menu:** track (NEO CITY, BLUE DEEP, GOLD WIND, OLD PORT), car (ARROW, HORNET, BISON, COMET),
  rivals (NONE, ROOKIE, EASY, NORMAL, HARD, EXPERT), mode (RACE, PRACTICE, LINK, LEARN), engine
  note on or off.
- **Controls:** Left/Right steer, B accelerate, A or Down brake, Up fires a boost, Select
  toggles the engine note, Start after a race goes again, Select+Start returns to the menu.
- **Race:** a 3-second countdown on the grid, 3 laps, a place needed by the end of each lap
  (as F-Zero's rank-out), an energy gauge that the rail, rivals and barriers drain and the
  recharge strip refills, a wreck when it is empty, one boost a lap plus boosts from pads.
- **Finish:** the places are painted on the road and the car coasts to a stop.

## 2. The platform and its budget

| Fact | Value |
|---|---|
| CPU | SM83 at double speed: 228 machine cycles a scanline, 154 lines, **35,112 cycles a frame** |
| Frame rate | 59.7 Hz |
| A picture (two frames) | **about 70,200 cycles** |
| Screen | 160 x 144, 20 x 18 tiles; background map 32 x 32 tiles (256 x 256 pixels) |
| Tiles | 384 per VRAM bank, two banks on CGB |
| Palettes | 8 background palettes and 8 sprite palettes of 4 colours |
| Sprites | 40, at most 10 on a scanline, 8 x 16 here |
| ROM | MBC5, 256 KB as built (16 banks); it could be many times larger at no cost |
| RAM | 32 KB work RAM on CGB (8 banks of 4 KB), no cartridge RAM |

Things about the hardware that shaped the design and were learned the hard way:

- **A register written in HBlank affects the next line.** SCX, SCY and palette RAM can all be
  changed per line. That is the whole basis of the picture.
- **An HBlank interrupt costs about 59 cycles a line before it does anything useful**, and
  palette writes come on top. With 80 ground lines that is 11.6k cycles a picture, the largest
  single cost in the program.
- **Palette RAM can only be written outside mode 3**, so a line's palette writes must fit in
  HBlank with the scroll writes.
- **The emulator used for timing (binjgb) gives no HBlank interrupt for a line if STAT is
  switched to HBlank mode while that line is being drawn.** The switch from "no line work" (map
  and sky) to "line work" (ground) therefore waits for the HBlank itself.
- **PyBoy does not model double speed.** Its line timings mean nothing for this game. It is
  used only for exact cycle counts with the line interrupt masked, and for checking the road
  against the reference renderer.
- **ROM size is not a constraint, CPU is.** Big tables are welcome wherever they replace
  arithmetic. But a table of whole road pictures is out of reach: a picture depends on
  position along the lap, position across the road, and heading, and each is 80 lines of two
  bytes.

## 3. The screen

Top to bottom, in the `BORDER=2` layout (the owner's pick):

| Lines | What | How |
|---|---|---|
| 0-23 | Course map: the lap as a thin line drawing, between brackets and chevrons. The player is a small arrow sprite; rivals are single pixels. | 60 background tiles drawn once per track. One car's pixel is rewritten per frame. |
| 24-47 | Sky: stars or glow, and the track's skyline, which turns with the car's heading. | Background from the second tilemap; one SCX for the whole band. |
| 48-55 | Far city: a band of distant buildings just above the ground. | Same, its own palette. |
| 56-135 | Ground: 80 lines of road and city in perspective. | Every line gets its own SCX, SCY and palette (section 4). |
| 136-143 | Status bar: place, lap, boosts, a speedometer, a four-cell energy gauge (green, amber, red). | The window layer. |

The horizon is at screen line 48 in this layout. Two other layouts exist as build options
(`BORDER=0`: 88 ground lines and a two-row map; `BORDER=1`: a two-row status bar with a
full-width energy gauge). See `design/screens/` for what each track looks like.

The game is deliberately almost all grey, like fsub. Colour is used for the energy gauge only.

## 4. How the picture is made (the technique)

**One static picture of the ground lives in the tilemap and never changes.** It is a road and
a city drawn in perspective: 256 pixels wide, one row for each ground line, the road narrow at
the top and wide at the bottom (`design/art/ground.png`). Everything that moves is done by
rewriting three things per scanline:

1. **Palette (speed and scenery).** Each line's four colour numbers are repainted so that
   building walls, roofs and streets appear to flow toward the camera. Which shade a colour
   number gets on a line depends on the line's depth and on how far the car has driven. The
   tables are precomputed per scenery (city, underpass, water, fields) and per distance band,
   with darker copies for fades. This is fsub's trick, carried over. On CGB there is no single
   palette register, so each of the 256 possible "DMG palette bytes" is translated through a
   table to eight bytes of colour RAM, and the interrupt only writes them when they differ
   from the line above (about 54 changes a frame on NEO CITY, 20 on GOLD WIND).
2. **SCX (where the road is).** The line is slid sideways so that the picture's road sits
   where the real road crosses this line.
3. **SCY (how wide the road is).** This is fsub2's new idea. Because the picture holds a road
   of every width, any screen line can show **any row** of it. A line where the real road is
   40 pixels wide shows the row whose road is 40 pixels wide. So a road seen at an angle, wide
   on one line and narrow two lines up, can be drawn from the same fixed picture.

So the renderer's whole output is, for each of the 80 ground lines, a left edge and a right
edge of the road (a "span"); from those it derives that line's SCY (by width) and SCX (by
position). Three special rows exist besides the normal ones: a road that fills the screen edge
to edge, ground with no road at all, and a second copy of the top 24 rows drawn from a
different tile block (so the tile-block switch happens once, at the horizon).

What this buys: true corners with no tile or pixel drawing at all.

What it cannot do, by construction:

- **One road span per line.** A hairpin where the far leg runs beside the near leg cannot
  show both on the same line. The nearer one wins.
- **The texture on a line is the texture for that row's depth**, not for the true depth of
  what is shown there. The city either side of a road seen at an angle is wrong; it reads as
  "ground" only because it is moving stripes.
- **Road edges are straight on a line.** There is no way to show a road crossing a line at a
  slant with the right pattern, and a span wider than the widest row (168 pixels) or hanging
  off one side is matched to the nearest row.
- **Near the camera at wide angles it breaks up.** From about 55 degrees off the road, the
  bottom eight or so lines show a black blob on one side and a white streak on the other. The
  Python reference shows the same, so it is the method, not a bug. Likely causes: the near
  clipping plane sits only 9 units in front of the bottom visible line, and the row-matching
  limits above. The car's heading is therefore held within 49 degrees of the road (the "cone").

## 5. The road renderer, step by step

Coordinates. The course is a list of 64 chunks of 256 units; each chunk has a bend level, and
level L turns the road L x 90/16 degrees over the chunk. The car is at a distance along the lap,
an offset across the road, and a facing relative to the road. This road-relative frame is exact
for arcs and was kept because the tracks' ends do not close in true world coordinates. The
camera sits 191 units behind the car, looking where the car points. Projection of a point u
across and z ahead: screen x = 80 + 160 u / z, ground line d = 16640 / z below the horizon. The
road is 84 units either side of its centre line. Nearer than z = 164 is clipped; the walk stops
at 1700 units ahead or 3500 across.

A picture is made in five stages:

1. **Pick the moment.** Every picture shows the car as it was two frames before the picture
   goes up. The car's last four frames are kept. A picture begun early guesses one frame ahead
   and is restarted if the guess turns out wrong by more than would show.
2. **Walk the course.** Starting just behind the car, step along the centre line in camera
   space and emit a **vertex** (centre point, heading, left and right edge points, projected)
   where a corner starts or ends and every 64 units through one. Further away the steps are
   128 units, then a whole chunk. At most 9 vertices. The walk also records up to 15 samples of
   the course for placing sprites later.
3. **Draw the edges into spans.** Between consecutive vertices the road is a quad. Mostly the
   road only runs away from the camera (no vertex turned 80 degrees or more off the view), and
   then each side is one chain of edges crossing every line once: a fast write-only walk per
   side. Otherwise (a hairpin, a corner seen side on) quads are drawn near to far and each line
   keeps the first quad to reach it and those that join on to it. Edges that run off the sides
   of the screen have their own slower loops; these are the heavy tail.
4. **Finish the far end.** Past the last vertex the road has to end somehow. If the last
   heading is within the vanishing-point table's range (87 degrees), it runs on to its
   vanishing point on the horizon. If the walk stopped early for lack of time, one extra coarse
   vertex is placed further along the real course, reached in the biggest steps available and
   turning no more than 45 degrees ("far point", the default since the owner judged it
   substantially better than running straight on).
5. **Finalize.** For each line, turn the span into SCY and SCX through tables, and write them
   into the line buffer the interrupt reads.

A Python program (`tools/render_ref.py`) does the same arithmetic integer for integer. Every
change to the renderer was checked against it over 1500 frames on all four tracks with gentle
and hard steering. That discipline caught several bugs that only showed after frame 800 and is
worth keeping in any rewrite: a reference renderer and a bit-exact comparison.

Sprites (rivals, objects) are placed **through the picture on screen**: the samples recorded
during that picture's walk give a camera-space point and heading near any distance along the
course; the sprite's point is rotated from there and projected. So sprites sit on the road as
drawn, and move with it.

Cost model, measured: a picture costs about **11k cycles + 3.5k per vertex** for the walk and
edges alone, and counting everything a vertex is worth 5-6k. The heaviest 5% of pictures are
7-15k over that, all of it in edges that run off the screen's sides.

## 6. Scheduling: 30 pictures a second, each shown for two frames

A picture does not fit in one frame, so the renderer is a resumable job:

- **Time slicing.** Every piece of work knows roughly how many scanlines it takes and is not
  started unless it will end before the current deadline. Long edges stop part way and resume.
  The renderer is called in the frame's main part and again in the time left after the frame's
  other work.
- **Cadence.** A new picture is shown no sooner than two frames after the last. On a straight
  the renderer could do 60, but 30-then-60 by turns reads as stutter; the owner chose a steady
  30.
- **Hold frames.** In the frame between two pictures nothing about the display is rebuilt; the
  whole frame goes to the road.
- **One moment.** The ground's stripes, the sky's turn, and all seven rivals are drawn from
  the same moment as the road picture. Before this, the road moved at 30 while stripes and
  rivals moved at 60 and ran ahead of it, which felt unpredictable.
- **Show as soon as ready**, timed in "interrupt-free lines" (a ground line gives the main
  program only about two thirds of a line's cycles). If a show would not fit before VBlank it
  goes up at the start of the next frame.
- **Late turn.** When a picture goes up, its lines' SCX are slid by what the car has turned
  and moved sideways since the picture's moment. Steering is seen about one frame after the
  button, not three.
- **A steady vertex cap.** How many vertices a picture may have is a slowly changing number,
  not "whatever fits this time". Short of time: the cap drops by one. Time to spare for two
  more, for 12 pictures running: it rises by one, with back-off if the rise does not hold.
  Before this, the far road flipped between "sweeps round the corner" and "flat stub" on
  alternate pictures, which was the worst visual glitch the game had.
- **A road is never left with one side.** If the last vertex has an edge point behind the near
  plane, the walk continues regardless of time (up to 5 vertices). Otherwise a picture could
  come out with no road at all.

Result over 20 stress runs (five different steering bots on four tracks, 30,000 frames): 0 to 2
pictures late, no missed frames, no frozen road.

## 7. Where the time goes

Per picture (70.2k cycles), OLD PORT, a weaving driver in the pack:

| Part | Cycles | Share |
|---|---|---|
| Line interrupt (80 ground lines, two frames) | 11.2-11.6k | 16% |
| Road: walk, edges, finalize, set-up | about 30k | 43% |
| Rivals: moving 7, projecting those in view, drawing | 8-9.5k | 13% |
| Road objects (two slots) | about 2k | 3% |
| Driving physics, both frames | about 2.6k | 4% |
| Stripes, sky, HUD, map dot, sound, VBlank, link poll | about 10k | 14% |
| Idle | 3-4k | 5% |

What that buys: in bends the vertex cap sits at **4 to 5** (plus the far point), 6 with no
rivals. A bend walked to its full distance wants 9. That gap is 15-20k cycles, a quarter of
the whole budget, and no trimming closes it:

| Lever tried | Saving | Effect on the cap |
|---|---|---|
| All rivals off | about 9k | +1.5 vertices |
| Only three rivals live at a time (branch `fsub2-three-rivals`) | about 2k | +0.3 to +0.5 |
| A true 30 Hz physics step (upper bound, measured with a half-speed build) | about 1.3k | about +0.3 |
| Remaining micro-optimisations, all together | under 5k | under +1 |
| 8 fewer ground lines (`BORDER=1` or `2`) | about 1k interrupt + 1/11 of line work | removed most late pictures |

## 8. Driving, rivals, objects, tracks

**Driving.** The numbers are SNES F-Zero's Blue Falcon, read from its ROM and scaled so that
F-Zero's top speed 8.81 is 8.0 here (`design/data/physics.json`, `FZERO_DYNAMICS.md`). The
handling is the owner's choice for fsub2: the d-pad turns the car (the road does not turn it),
there is no auto-straightening pull while turning, momentum follows facing at a grip rate, not
steering runs the car into the outside rail, a square-on hit costs up to three quarters of the
speed, sideways motion is 1:1 with the picture, braking through a bend charges a short boost.
The owner asked for "a pure 2D sim, displayed as best as possible". Facing is capped at 49
degrees off the road for the picture's sake; the owner's wish was "at least 90 degrees off
course", which the picture cannot show today.

Physics runs every frame (60 Hz). A 30 Hz build was made and measured; it saves almost nothing
and the owner said to keep 60.

**Cars.** Four, differing in top speed, acceleration, turn, grip and armour.

**Rivals.** Seven, each a distance ahead of or behind the camera, a lane (four lanes) and a
skill. Pace comes from a per-chunk table for the track plus the rival's skill plus the level's
offset, with extra pace for rivals behind the player so that the field stays in touch. They
move on alternate frames (half of them each frame). Touching one knocks the player sideways,
costs energy, and stuns the rival and moves it a lane. A rival behind pounces onto the player's
tail when the player makes a mistake. Rivals take ramps. All rivals use the same car tiles at
16, 12, 8 and 4 pixels; a livery is a sprite palette.

**Objects.** Two slots: tunnel mouth, barrier, dirt patch, boost pad, recharge patch, ramp.
Announced three chunks before where they sit. Dirt, pads and recharge patches are the same
three tile pieces; which pixels show is a palette choice.

**Tracks.** `design/data/tracks.json` has all four: the course as straights and turns, the
bend of every chunk, the field's pace, scenery, crosswind, things on the road, the tunnel's
short cut. A lap is 64 chunks of 256 units (16,384 units; about 34 seconds at top speed).

**Course map.** Drawn as a metro map: straights in 8 directions, sharp corners, legs stretched
as little as possible so the lap closes. A table of the lap's 256 steps gives the pixel for a
car at that step.

## 9. Sound

- **Music:** four songs, one per track, written as hUGETracker files and played by hUGEDriver
  (`design/sound/*.uge`). Four channels: lead, chord arpeggio, wave bass, drums.
- **Engine note:** borrows a music channel; pitch follows speed with a rev offset (higher on
  the gas, lower off it) and a slight flutter.
- **Effects:** seven, on the noise channel, each a short list of envelope, pitch and duration
  steps with a priority (`design/sound/sfx.txt`): skid, hit, boost, wreck, low-energy alarm,
  crunch, rail rattle.
- `design/sound/*_ingame.wav` are recordings of the first 25 seconds of a race on each track.

## 10. Link play and the web page

- **Link cable, two players.** Both choose LINK; one presses Start. Each console runs its own
  car and two rivals and sends a 9-byte packet (sync, player, rivals, checksum); the other shows
  them a few frames late. The serial port is polled, never interrupt-driven, so it cannot
  delay the line interrupt.
- **Web page** (`web/`, published to fireflyk64.github.io/fsub2/): the ROM in the binjgb
  emulator with a colour LCD skin, ghost laps and records in local storage, and an online
  lobby that carries the link cable over the network. Storage keys and lobby codes are
  separate from fsub's. `?build=NAME` loads an alternative build for A/B comparison.
- Link play has not been re-tested since the renderer's scheduling changed.

## 11. What was tried, and what happened

Worked, and is in the build:

| Change | Result |
|---|---|
| Cheaper rival placement; edge walks in RAM loops; multiplies inlined | 21-28 to 26-29 pictures a second |
| Line interrupt only for the ground, not the sky | to 27-30 |
| Hold frames, one moment, show-as-ready, deadline-aware walk | 3-frame pictures from 13-30% to under 1% |
| Moment picking and late turn | steering lag from 2-4 frames to about 1; even motion |
| Steady vertex cap, run-on vertex | worst one-picture pop roughly halved |
| Vanishing point out to 87 degrees | "road just ends" cases down 30-40% |
| Far point | far road's error against the full road about 5 times smaller |
| Taller map layout, status bar 8 lines up | 0 late pictures in 20 runs |

Tried and dropped (do not retry without a new reason):

- Drawing the road as strips about its centre line: wrong past about 66 degrees.
- Storing sine and cosine in the walk's samples: the walk got slower.
- Static detail settings (coarser steps, shorter view, 8 vertices at most): 1-5% each, and 8
  vertices leaves gaps at the horizon.
- Trimming the sky's interrupt: about 1%.
- Finalizing into a staging buffer, or only at the frame's start: older pictures, or 10-15%
  slower.
- Updating far rivals less often: they float off the road in turns, because the camera's
  heading moves far things a lot.
- A minimum of 3 vertices: no late pictures at all, but in a tight corner the road ends a few
  lines up the screen.
- Never cutting a walk where the road cannot reach a vanishing point: 19-41 late pictures a run.
- Showing a picture before it is finished: same work, no gain.
- A big lookup table of pictures: the state space is far too large.
- Physics at 30 Hz: no useful saving.
- Three live rivals with the rest "scheduled" out of sight (the owner's idea, built on branch
  `fsub2-three-rivals`): works as designed, never more than three in view after the start, but
  saves only about 2k cycles because projecting, drawing and painting three cars still costs
  nearly what seven did in normal play. The owner chose to go back to seven and rethink.

Bugs worth knowing about, because a rewrite could repeat them:

- A flag that was never initialised hid every rival on real hardware and in binjgb; all early
  measurements were of a game with no rivals on screen. PyBoy zeroes RAM and never showed it.
- The gentle test bot hid a 258-frame freeze of the road. Rough bots found it.
- A fall-through bug only appeared after frame 800 of the reference comparison.

## 12. Where the current design runs out

1. **Draw distance in bends.** The cap of 4-5 vertices means the far road is approximated,
   and it changes when the cap changes (about once every 3.5 seconds). This is the remaining
   visible flaw and the reason for a new strategy.
2. **The cost structure is wrong for the goal.** A fixed 16% goes to the per-line interrupt
   and 43% to geometry that is recomputed from nothing every picture, although consecutive
   pictures differ only slightly.
3. **The 49-degree cone** exists only to hide the near-camera breakup.
4. **One span per line** rules out seeing both legs of a hairpin.
5. **The surroundings are not true.** Only the road's two edges are geometrically right.
6. **Memory layout is tight by accident, not necessity:** ROM bank 0 and the renderer's bank
   are full, and code was moved between banks several times to make room.

## 13. Decisions the owner has made

- Game Boy Color only. A DMG backport is not a goal (on half the CPU the line interrupt alone
  takes about half).
- A steady 30 pictures a second, not 30-to-60.
- 60 Hz physics.
- The taller course map with the one-row status bar and the gauge at bottom right.
- The far point is on.
- Seven rivals, for now.
- The d-pad turns the car; a pure 2D simulation shown as well as it can be.
- The player on the map is an arrow.
- Composable build options for anything whose look is in question, so two versions can be
  played side by side on the web page.
- Ask before changing how the game looks.

## 14. Starting points for a new design

These are observations for whoever designs the next version, not a plan. None has been built.

- **Spend the budget where pictures differ.** Two consecutive pictures share almost all their
  geometry. The current renderer starts from nothing each time. An incremental method (carry
  the previous picture's vertices or spans forward and correct them) is the largest unexplored
  saving.
- **Precompute per track, not per picture.** The course is fixed. Its shape in a local frame at
  each of a few hundred positions along the lap can be a ROM table; what remains at run time is
  a rotation by the car's facing and a shift across the road. ROM is free.
- **Question the per-line interrupt.** It is the largest single cost and it is paid whether or
  not anything changed. Options seen but not tried: palette changes every second line; fewer
  ground lines; the scroll and palette writes moved to a tighter handler with all state
  prepared; or a display method for the ground that does not need a palette write per line.
- **Question the fixed picture.** The SCY trick gives exact road edges and wrong surroundings.
  Other ways to put a true road on screen (drawing spans into tiles, a small set of
  pre-rotated pictures, a hybrid with tile drawing only near the camera) were not explored.
- **Keep what was hard-won:** a reference renderer with bit-exact comparison; rough test
  drivers; one moment for everything on screen; the two-frame cadence with hold frames; the
  late turn; a steady level of detail and no per-picture decisions that can flip.
- **Rivals are a design lever more than a code lever.** Their cost is per car in view. Fewer in
  view at once, by design, is worth more than faster code.

## 15. How it was tested and measured

| Question | Tool | Notes |
|---|---|---|
| Is the road right? | `tools/perf/rtest.py` (PyBoy) against `tools/render_ref.py` | every picture's spans and scroll values; 1500 frames, 4 tracks, 2 steering strengths |
| Is every picture on screen two frames? | `tools/perf/framepro.js` (binjgb, PROF build) | five bots: centre, two weaves, into the wall, random |
| How far is the road drawn? | `tools/perf/nvhist.js` | histogram of the vertex cap and vertices used |
| Where does the time go? | `tools/perf/allprof.js` | program counter sampled every 57 cycles, by routine |
| Does anything pop? | `tools/perf/bshot.js` + `pops.py` | 1200 consecutive frames; pictures unlike both neighbours |
| Are the display registers right at the splits? | `tools/perf/splitchk.js` | registers at three lines every frame |
| How does it look in the browser? | headless Chrome screenshots of the web page | |

Rules that came out of it: measure with rivals in view; measure with rough drivers; never
trust a timing from an emulator without double speed; after a failed link, check the build
output before believing a test (a stale ROM produced misleading mismatches once).

## 16. Glossary

| Term | Meaning |
|---|---|
| Chunk | 256 units of course; 64 to a lap |
| Unit | the course's length unit; top speed is 8 units a frame |
| Picture | one finished set of road lines; shown for two frames |
| Vertex | a point on the course's centre line with its two projected edge points |
| Span | on one screen line, the road's left and right x |
| Cap | how many vertices a picture may currently have |
| Far point | the coarse extra vertex placed along the course when the walk stops early |
| Moment | the frame of car state a picture is drawn from |
| Hold frame | the frame between two pictures, in which the display is not rebuilt |
| Late turn | sliding a picture's lines at show time by what the car has turned since its moment |
| Cone | the limit on the car's facing relative to the road, 49 degrees |
| Line buffer | the per-line table of scroll and palette values the interrupt reads |
