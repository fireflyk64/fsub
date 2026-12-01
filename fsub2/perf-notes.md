# fsub2 performance notes

The goal: the road at a steady 30 pictures a second, every picture on screen for exactly two
frames, with nothing dropped. Below are where the time goes, what was tried (with numbers),
the dead ends, and the options still open.

All numbers come from binjgb unless they say PyBoy.
- **binjgb** is accurate for timing. `framepro.js` and `rate.js` run with the pack on screen,
  1500 frames from the launch, with a simple steering bot.
- **PyBoy** has no double speed, so its line timings mean nothing. It is used only for exact
  cycle counts, with the line interrupt masked.
- Track order is NEO CITY / BLUE DEEP / GOLD WIND / OLD PORT.

## Where the time goes

A frame is 35,112 cycles: 228 a line, 154 lines, CGB double speed. A picture has two frames,
70.2k cycles. This is NEO CITY per picture, on the `fsub2-minimap` branch:

| Part | Cycles per picture | Notes |
|---|---|---|
| Line interrupt (StatISR) | ~15.8k (22%) | 88 lines × (59 + palette changes), ~54 palette changes a frame |
| Game logic | ~7.4k | Drive, rival moves and bumps, road objects, scenery: every frame |
| Showing a picture | 4–8k | stripes and sky lines, 7 rivals, objects, the car: once a picture |
| VBlank, sound, HUD, map dot | ~2.6k | |
| **Road picture** | **~36–40k left** | |

Cost of a road picture (PyBoy, exact; r = 0.9 against the vertex count):

    cycles ≈ 11k + 3.5k × vertices        (walk ~1.3k + edges ~2.4k per vertex; Finalize ~5.8k)

| Vertices | Pictures (NEO CITY) | Mean | Max |
|---|---|---|---|
| 5 | 72 | 28.0k | 34.4k |
| 6 | 147 | 32.3k | 47.4k |
| 7 | 103 | 35.8k | 46.9k |
| 8 | 106 | 39.9k | 47.9k |
| 9 | 194 | 43.8k | 54.8k |

How many lines the edges cover hardly matters (r = 0.5). The heavy outliers sit 7–15k over
the model, and all of the excess is in the edge phase. Sampled in binjgb, the heaviest 5% of
pictures against the median band:

| Routine | Heaviest 5% | Median band |
|---|---|---|
| WalkScreen | 122 | 29 |
| LeanEdge | 72 | 43 |
| Visit | 34 | ~0 |

Units are samples of 57 cycles, per picture. **The heavy tail is WalkScreen and Visit**:
roads that run off the screen's sides, and corners seen side on.

## What was done, in order

| Commit | Change | Pictures a second (finished) | 3-frame pictures |
|---|---|---|---|
| before | the 30 lock | 21.4 / 22.5 / 27.8 / 25.2 | (2–14 repeats) |
| 76ac1b2 | rivals placed ~40% cheaper; wRShown initialised (rivals had never shown on a real console) | 24.6 / 25.6 / 29.1 / 27.4 | |
| 197b1f6 | a picture finished late goes into the next frame's buffer; Project's multiplies inline; road objects placed once a picture | 25.6 / 26.6 / 29.3 / 27.8 | |
| 2796ffa | RamWriteFast: edges well on screen, no clamps, two lines a turn | 25.7 / 26.6 / 29.4 / 27.8 | ~30 / 25 / 5 / 15% |
| c01e0d1 (fork) | far city over the ground's top 8 lines, course map on top; the line interrupt only for the ground (88 lines, not 104) | 27.4 / 28.2 / 29.7 / 28.8 | 19 / 13 / 3 / 10% |
| this round | hold frames, one-moment drawing, deadline-aware walk, show as soon as ready, the 49° cone | — | see below |

### This round
1. **Hold frames.**
   - Before: every frame flipped the line buffers, rebuilt the stripes, copied the road
     picture and re-placed the sprites, even when the 30 lock said the picture could not
     change.
   - Now: a frame between pictures keeps the buffer on screen and does nothing for the
     display, so the road gets the whole frame. RenderCopy and the late Finalize's spin-wait
     for line 136 are gone.
   - A finished picture goes straight into the back buffer (`wRHeld`) and the next one starts
     at once.
2. **One moment.**
   - The ground's stripes, what is painted across the road, and the sky's turn are drawn from
     the picture's own moment. Setup snapshots hPos, hPosCoarse and hSkyX, and BuildLines
     borrows them.
   - All 7 rivals are placed together with the picture. They used to be staggered, half on
     each frame, so half were always placed against the previous picture.
   - Rivals sit their current distance ahead of the car in the picture. Everything now moves
     together at 30. Before, the road moved at 30 (20 when late) while the stripes and rivals
     moved at 60 and ran ahead of it: the "unpredictable" feel.
3. **Deadline-aware walk** (TimeForVertex).
   - Past 5 vertices, each further vertex is walked only if it, every vertex's edges, and
     Finalize fit before the deadline of the frame the picture is due in. Otherwise the road
     runs on straight from the last vertex to the horizon.
   - The reference renderer takes the vertex count used, so the road stays bit-exact.
   - Constants: R_V_STEP 12, R_V_EDGES 22, R_V_FIXED 60 (screen lines).
4. **Show as soon as ready.**
   - In a frame that may show a picture, Render returns the moment it finishes one, and the
     show happens then, not at the deadline.
   - What showing takes is remembered as a slowly falling maximum, with a 4-line margin. If it
     won't fit before VBlank, the picture goes up at the start of the next frame.
   - This fixed "3 frames then 1" stutters, where a handover landed just after VBlank.
5. **Facing cone**: 49° (FACING_CONE 26 steps). From about 55° the bottom lines break up (see
   below).

Result (binjgb, 1500 frames each; frames each picture stayed on screen, read from the buffer
shown at mid-frame):

| Track | 2 frames | 3 frames | 4 frames | main loop missed a frame |
|---|---|---|---|---|
| NEO CITY | 731 | 12 | 0 | 0 |
| BLUE DEEP | 749 | 0 | 0 | 0 |
| GOLD WIND | 749 | 0 | 0 | 0 |
| OLD PORT | 748 | 1 | 0 | 0 |

Final checks of this build, all on four tracks:
- The road is bit-exact with render_ref.py.
- splitchk.js finds no register problems in 1500 frames.

What the deadline-aware walk costs in detail. This is the vertex count sampled every frame
(walks still in progress are counted too), before and after:

| Track | Mean, before | Mean, after | At 9 vertices, before | At 9 vertices, after |
|---|---|---|---|---|
| NEO CITY | 5.97 | 5.86 | 16% | 4% |
| BLUE DEEP | 6.94 | 6.72 | 30% | 16% |
| GOLD WIND | 5.25 | 5.26 | 9% | 8% |
| OLD PORT | 6.87 | 6.76 | 16% | 7% |

So it mostly trims the 9th vertex, near the horizon.

NEO CITY's remaining late pictures are almost all at the 5-vertex floor with heavy edges
(WalkScreen/Visit), finished in their show frame between lines 77 and 101. Showing them would
take up to ~63 lines, which no longer fits before VBlank.

## Round 3: stalls, even motion, steering lag

The gentle test bot hid most of the trouble, so the timing runs now use five drivers (`DRV=` in
tools/perf/framepro.js): `center` (the old one), `weave2` (swings to the cone both ways about
the middle), `weave` and `left` (into the wall and along it), `rand` (random key holds).
1500 frames each on four tracks: 20 runs, 30,000 frames.

| | Before this round | After |
|---|---|---|
| Late pictures (3 frames or more on screen), all 20 runs | 38 | 5 (NEO CITY 2 + 2, GOLD WIND 1) |
| Road frozen | once, 258 frames (BLUE DEEP, weaving) | never |
| "3 frames then 1" | twice | never |
| Pictures that move on by 1 or 3 frames' travel, not 2 | 5-8% (NEO CITY, BLUE DEEP) | none but the late ones |
| A picture's age when it goes up | 2, 3 or 4 frames, by turns | 3, always |
| Steering seen | with the picture: 2-4 frames on | 1 frame on (LateTurn) |

What was wrong, and what was done:

1. **The road could freeze.** RenderLate took any line under 60 for the next frame, so a frame
   whose work ended early gave it no time. An off-screen edge that had to fit whole before a show
   frame's short deadline then never ran, until hFrame wrapped. Now hVBlank tells the frame's
   own lines from the next frame's, and no piece of an edge has to fit whole.
2. **The off-screen edge walk** (an end beyond -88..391 pixels; the heavy tail's WalkScreen and
   Visit) is two RAM loops with x in registers (RamSlowQ, RamSlowS): about 45 cycles a line,
   from about 100. It stops part way like the quick walks. An edge that is off the same side of
   the screen on its first and last line takes that side's x on every line with no x worked out
   (decided from the walk's own numbers, so the lines are the same). Edges wholly above the
   ground are dropped before their set-up.
3. **Every picture is of the car two frames before it goes up** (PickMoment, RecordMoment).
   A picture used to be of the car whenever its work began, which was 2 to 4 frames before it
   showed. The car's last four frames are kept; a picture begun in its moment's frame takes the
   car as it is, one begun late takes it a frame back, one begun a frame early takes a guess
   (this frame + its change), checked when that frame comes and the picture begun again if the
   guess is out (SPEC_POS / SPEC_X / SPEC_FACING). About a quarter to a half of guesses are out
   with these bang-bang bots.
4. **LateTurn: the steering shows without waiting for a picture.** As a picture goes up, its
   lines' SCX are slid by what the car has turned and moved across since its moment: line d
   below the horizon by A - d * step pixels (a turn slides the far road, not the road under the
   car; a move across slides the near road). Up to 3 steps of turn and 8 pixels across. Against
   a true redraw (tools/perf/warp.py, render_ref.py): 3.5 -> 0.8 pixels after a turn, 1.2 -> 0.4
   after a move across; in the game under PyBoy (warptest.py) about half the error. The sky is
   now drawn as it is at the show, to match. About 1k cycles a picture when turning.
5. **Shows are timed in interrupt-free lines** (EffLine: a ground line counts 2/3). A show timed
   up in the sky took far more lines down the ground, ran past VBlank, and gave 3-then-1. Should
   one ever run past VBlank again, the next picture follows the frame it really went up in.
6. **A show frame's road work runs to the hold deadline.** It used to stop where a show would
   still fit, and a piece that did not fit before that ran after the frame's tail instead, with
   no show after it.
7. **The vertex estimate counts each frame's own work** (R_V_FRAME 18 lines a frame on the way).

Tried and dropped this round:
- *R_MINV 3* (a picture short of time with as few as 3 vertices): no late pictures at all, but
  a walk cut that near, in a corner too far round for a vanishing point, ends the road a few
  lines up the screen for a picture. Back to 5.
- *Never cutting a walk where the road cannot run on to a vanishing point:* 19-41 late pictures
  a run on NEO CITY.
- *Showing before the picture is finished* (stripes and sprites first, then the road to line
  136): the same work in the same two frames, no gain.

**What is left is capacity, not scheduling.** On NEO CITY and BLUE DEEP more than half the walks
are cut short for time (wRTrimN), and in about 60% of those the last heading is past 70 degrees,
so the far road ends there rather than running on (wRCutN). That was so before this round too.
The cures are the open options below: the border (1), and two new ones:
- **A vanishing point out to ~87 degrees** (RTan has 70): a cut walk's road would run on in most
  of those cases. The off-screen walk can take it now. It changes uncut pictures too (roads that
  end at 70-87 degrees today), so it wants looking at.
- **Bigger steps when short of time** (the LOD distances brought in for that picture), so the
  walk reaches the road's end with fewer vertices instead of stopping.

Tools are now in tools/perf/ (they were in a scratchpad): framepro.js, even.js (moments, lag,
guesses, cut walks; `LATE=1` lists late pictures), edgeprof.js, splitchk.js, bshot.js, rtest.py,
warptest.py, warp.py. PROF build: `rgbasm -I include -D PROF`.

## Two build options: `make BORDER=0|1 VANISH=70|87`

They combine; the default (0, 70) is the game as it was. Each build matches render_ref.py run
with the same BORDER and VANISH in the environment (rtest.py also takes ROOT).

- **BORDER=1**: the status bar two rows tall. Its top row is an energy gauge the width of the
  screen (2 pixels a point of energy; green, amber under half, red and blinking when low: BG
  palette 4), the row below is place, lap, boosts and a speedometer track twice as long. 8 fewer
  ground lines; the car, PLAYER_Z (191), PLAYER_D and CAR_D move up 8 lines.
- **VANISH=87**: the road runs on to its vanishing point when its last heading is up to 87
  degrees off the view (RTan 248 entries a side, not 200).

Three drivers x four tracks, 1500 frames each (late pictures), and the cut walks of eight runs:

| Build | Late pictures, 12 runs | Walks cut short | ...of them the road ends |
|---|---|---|---|
| plain | 5 | 3288 | 1845 |
| BORDER=1 | 0 | 2667 | 1544 |
| VANISH=87 | 4 | 3340 | 1335 |
| BORDER=1 VANISH=87 | 0 | 2766 | 1114 |

Also fixed for every build: the energy bar's low blink only happened when something else on the
bar changed, so it could stay dark.

## Round 4: the far road no longer comes and goes

Found by capturing 1200 consecutive frames a track (bshot.js) and looking for pictures unlike
both neighbours while those are like each other (scratch pops.py; worth keeping as a tool).
The worst were all the far road flipping between "sweeps on round the corner" and "ends in a
flat stub": each picture drew as far as its own time allowed (about a quarter of pictures cut),
and a cut walk turned past the vanishing limit just ended.

- **wRCap**: how many vertices a walk may have is a steady number. Short of time under the
  cap, the picture stops there and the cap comes down one; at the cap with time for two more,
  wRRiseNeed pictures running (12; doubled, up to 8 times, when a rise does not hold), it goes
  up one. In render_ref.py a fixed cap gives no one-picture pops at all (2 in 28,000).
- **RunOn**: a walk that stops short of the distance with no vanishing point to run on to gets
  one vertex more, 512 units straight on, always drawn as a quad (as part of the run-away
  prefix a road running across the screen is not filled). render_ref.py has it; rtest.py takes
  the walked count as wRNV - wRRunOn.
- R_MINV 4 (a road cut that near now runs on, so it is safe), R_V_FIXED 78.
- Worst one-picture pop, pixels of the ground changed beyond its neighbours' difference:
  NEO CITY 3517 -> 1754, BLUE DEEP 2458 -> 1313, OLD PORT 3424 -> 1356. Late pictures: 0 in
  20 runs (BORDER=1 VANISH=87).
- ROM0 and bank 11 are full: UpdateHud's body is in CGB_BANK, PickMoment in ROM0.
- The player on the course map is an arrow (a sprite, OAM 38, tiles 124.. of VRAM bank 1)
  pointing the way it last moved; the rivals stay dots.

## Round 5: a third layout, where the time goes, and the far point (`BORDER=2`, `FARON=1`)

**`make BORDER=2`** (the layout on the page): the course map is three tile rows (23 lines), each
course drawn at most 1.8 times as wide for its height as it is, between brackets with chevrons
beside it; the sky and the ground are shown 8 lines lower (only the screen's line numbers move:
`HORIZON` 48; the pictures stay where they are in VRAM); the status bar is one row and its four
energy cells are the gauge's tiles in the gauge's light. 80 ground lines, as `BORDER=1`. Flags
in consts.inc: `SHORT` (80 lines), `BAR2` (two-row bar), `TALLMAP`. The road is bit-exact in all
three layouts and no picture is late in 20 runs of each.

**Would a big lookup table buy full detail? No.** Measured (tools/perf/allprof.js,
tools/perf/nvhist.js):

- A picture has about 70k cycles. The line interrupt takes 11.6k, the rivals and objects 9.5k,
  the road about 30k, the rest of a frame's work twice over about 15k; 3.7k is idle.
- With the rivals switched off altogether (9k saved), the cap on the road's vertices rises by
  about one and a half (5-6 to 7). A vertex costs 5-6k all told, and a road walked to the
  distance in a bend wants 9: 15-20k more than there is. No trimming finds that.
- The rivals already move on alternate frames (each one once a picture), so "half the rivals a
  frame" is not there to take.
- What is left to trim, a few hundred cycles each: the log and exponent shifts, the deadline
  bookkeeping, far rivals. All of it together is under one vertex.

So the cap stays at 5-6 in bends, and it changes about once every 3.5 seconds (it used to be
every other picture, before round 4).

**A picture with no road at all (fixed).** With few vertices and the car turned well across the
road, the last vertex could have one edge point still behind the near plane: that side then has
nowhere to run on from, and with one side there is no road. The walk now goes on (up to
`R_INFRONT`, 5 vertices) until the last vertex is wholly in front. It showed as a one-picture
flash of bare ground.

**`make FARON=1`, an experiment.** Where the walk stops short of the distance, the road used to
carry straight on from there (the vanishing point, or `RunOn`), and that guess swings whenever
the next vertex comes into reach. `FarOn` instead adds one vertex further along the course,
reached in the biggest steps there are (no vertices on the way), turning no more than 45
degrees. Against the fully walked road, in render_ref.py over recorded driving, the mean error
of the road's edges falls from about 2300 px to 350-500 px a picture for the same number of
vertices. In the game it costs a vertex, so the cap sits one lower; measured pops: BLUE DEEP 11
to 1, OLD PORT 5 to 3, NEO CITY 7 to 9, GOLD WIND 8 to 11, and one late picture in about 30,000
frames. Mixed, so it is an option and not the default.

## Round 6: the far point is the default; the car driven 30 times a second (`PHYS=30`)

`FARON=1` is the default now (the user's verdict playing both: substantially better).

`make PHYS=30`: the car is driven every other frame, two steps of the same driving at once, on
the frame a picture is due to go up (where the next is begun: MainLoop, wOwed). The handling and
the clock are the same; the buttons are read 30 times a second; a picture begun a frame early
guesses a whole step ahead (PickMoment). The road is still bit-exact against render_ref.py.

- It saves nothing as built (two steps cost what two steps cost), and its two-step frames are
  heavier: the cap sits a little lower with rivals on (GOLD WIND mostly 4, not 5).
- What a true 30 Hz step (one step of twice the size) could save was measured with a build that
  took one step every other frame (a game at half speed), rivals off in both: the cap rose by
  about a third of a vertex. Drive and Steer are about 1.3k cycles a step, of a picture's 70k.
  Rescaling every rate and timer in Drive for that is not worth it.
- So 30 Hz driving is not a lever for draw distance. The rivals are (off: cap 6 where it is 4-5).

## Round 7: three rivals raced at a time (fzero.asm UpdateRivals, SCHED)

The user's idea: outside the start there are never more than three rivals worth seeing, so only
three are raced against (at most two ahead of the player, one on its tail). The other four are
on their schedule: moved every fourth frame, never drawn or hit, and held out of sight (ahead:
no nearer than 2304 units; behind: 257 or more behind the camera) until a place opens. Passing
one of the two ahead brings the next over the horizon. On the grid all seven show; the back
three pull away on the player's own acceleration curve (wRampCap), the front four race off
(LEAVE_PACE) and are on their schedule within about 5 seconds.

- The weaving test driver used to sit in the pack with all 7 in sight on OLD PORT; now 3.
- Per picture: ProjectOnRoad 3.5k -> 1.9k; UpdateRivals about the same (4k: three cars moved,
  drawn and painted, and the loop over seven). About 2k saved in all.
- Cap, 1500 pictures a track, before -> after: BLUE DEEP mostly 4 -> mostly 5; OLD PORT 4-5 ->
  mostly 5, 6 more often; GOLD WIND and NEO CITY about the same. 0 late pictures in 20 runs.
- What is left of the rivals is three cars' worth: with none at all the cap is 6.

## Dead ends: tried and dropped

**Rendering:**
- Centre-line strip edges: wrong past about 66°.
- Storing sin/cos in the samples: the walk got slower.
- Static detail settings: LOD 400/800 +1%, ZFAR 1400 +1%, MAXV 8 +3–5% but gaps at the horizon.
- Sky interrupt trimming: ~1%.
- Single-colour palette writes: ~170 cycles a frame.

**Scheduling:**
- Letting the next walk start while Finalize waited, before hold frames: the late window
  idled anyway.
- Finalize to a staging buffer, committed at the frame start: pictures got older, more
  rivals counted as visible, slower.
- Finalize only at the frame start, sprites first: 0 repeats, but 10–15% slower.
- Separate sprite allowances for even and odd frames: +1%, but more repeats.
- Updating far rivals less often: they float off the road on turns.

**Earlier tracking bug:** wRShown was never initialised, so before 76ac1b2 every binjgb
measurement had no rivals on screen.

**This round:**
- *A more conservative vertex estimate* (R_V_EDGES 24, R_V_FIXED 80): NEO CITY's late
  pictures went from 12 to 8 (plus one at 4 frames), but frames at 9 vertices fell to 1%
  (4% with 22/60, 16% with no cap). Reverted.
- *Showing at the deadline, after Render:* the show takes 30–63 lines with the line interrupt
  running. The time estimate fell a line every show, so it was usually too low, and the
  handover sometimes landed after VBlank (a 3-then-1 stutter). Fixed by item 4 above.
- *Hoping hold frames would save rival time:* they didn't. Rivals were already moved and drawn
  every other frame (staggered), so drawing them all once a picture costs the same; the gain
  is consistency.
- *A switch to HBlank interrupts from the line-47 LY=LYC call:* binjgb gives no HBlank
  interrupt for a line when STAT is switched to HBlank mode while that line is drawn. The
  first one was line 48's, too late to switch to the ground. The handler now waits for line
  47's HBlank itself.

## Is the wide-angle breakup "the math"?

Partly, and not fully diagnosed. The breakup appears from about 55°: a black blob on the
left and a white streak on the right, in the bottom ~8 lines. It is the same in render_ref.py
(the asm is bit-exact with it), so it is the method, not a bug in the asm.

Two likely causes:
- **The near plane.** The bottom visible line is depth 96 (z 173), only 9 units in front of
  the near plane (ZNEAR 164, depth 101). At wide angles the near road's edges cross the near
  plane right there, so those lines come from clipped edges.
- **The road picture's limits.** Every screen line shows one line of a fixed picture: roads
  up to 168 px wide, each with its own texture for its depth. A span that is wider than that,
  or runs off one side, is matched to the nearest line, not exactly.

The cone (49°) keeps the car out of it. A proper fix would need either extra picture lines
(VRAM) or a different method near the camera. A border over the bottom lines would hide it.

## Options still open, best first

1. **Status bar border, 8 lines taller, with a build switch** (`make BORDER=0|1`): the
   bar would start at line 128, not 136.
   - It hides depths 89–96, exactly where wide angles break up, so the cone could perhaps
     widen to ~60°.
   - It saves 8 interrupt lines a frame (~0.5–0.9k) and 1/11 of the per-line road work.
   - The second row can hold stats: a long health bar (160 px of resolution, not 4 cells),
     speed, lap time.
   - Cost: the car sits at lines ~118–133, so it must move up 8 lines (PLAYER_Z ~175 → ~191,
     with CAR_D, PLAYER_D and the car sprite's y), or it overlaps the bar.
   - The switch: the Makefile passes BORDER to gen_gfx.py (VISIBLE 96 or 88, so HUD_LINE 136
     or 128) and to rgbasm (`-D BORDER`) for PLAYER_Z and the car's y.
2. **Speed up WalkScreen/Visit**, the heavy tail's edges. This is exact, with no visual
   change, and aims straight at the late pictures. Their excess, 7–15k, is almost all in these
   routines.
3. **Prepare the show early.**
   - A picture finished in a hold frame could have its stripes, rivals and objects staged at
     once: wOam is not copied until the handover, and the back buffer is free. The show frame
     would then only flip.
   - This doesn't help a picture that finishes in its own show frame, which is NEO CITY's
     case.
4. **Lower R_MINV** (5 → 4) for the worst pictures: the road would be shortened on those.
5. **Coarser ground stripes** (a palette change every 2 lines): about half the interrupt's
   palette writes, a few % more road time, chunkier stripes.
6. **Extrapolate the car at Setup** (position + speed × 2 frames, facing + turn × 2). Pictures
   are shown ~2.2 frames after their moment, and predicting cuts the felt lag. Steering
   changes would mispredict briefly.
7. **A deeper pipeline** (two pictures held, a third line buffer): smoother still, but one
   more frame of lag.

## Tools (scratchpad: prof/, p3/)

| Tool | What it does |
|---|---|
| `framepro.js ROOT FRAMES TRACK [json]` | PROF build (`rgbasm -D PROF`: wLoopPart marks the main loop's part). Every frame's cycles by part and road phase; frames each picture stays on screen; road work per picture; main-loop misses. |
| `showtrace.js` | every finalize, handover and flip with its line, around the late pictures |
| `edgeprof.js` | which routines a picture's edge phase spends its time in, heavy against median |
| `splitchk.js` | registers at lines 5, 20 and 60 every frame (course map unturned, sky turned, ground switched in) |
| `p3/pmodel.py` (PyBoy) | exact render cycles per picture by phase, with vertices, prefix and lines |
| `p3/rtest.py` (PyBoy) | every picture's spans and SCX/SCY against tools/render_ref.py |
| `rate.js` | its "repeats" no longer mean dropped frames: hold frames keep the buffer on purpose. Use framepro's frames-per-picture and main-loop misses. |
