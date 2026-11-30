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
