# fsub2: true corners at 60 Hz

The Game Boy Color sequel to fsub (`../fsub1/`), double speed. It began as a from-scratch
rewrite ("fsub2fresh") of the first, 30 Hz fsub2, following `docs/FSUB2-DESIGN.md` and the
assets in `design/`. The 30 Hz game's source was removed when this one replaced it, and is at
the git tag `fsub2-30hz` (its ROMs are still on the page as `?build=old` and the like).

Layout: `src/` the game, `tools/` its generators and test tools, `tools/minimap/` the course-map
generator (from the 30 Hz game, unchanged), `design/` art, tracks, physics and songs, `web/`
the browser player that `./deploy-web.sh` publishes to the fsub2 page, `docs/` the design
write-up the rewrite started from.

The early history, as first written: so far the road renderer, driving on NEO CITY's
real course, the rail, the skyline, the city's stripes, the track's song, seven rivals, the
car's sounds, and three kinds of patch on the road (dirt, recharge, jump pad). Not yet: the
owner's handling, the four cars, the other three tracks, menu, status bar and laps, boost pads,
barriers, the tunnel, link play.
The rest of fsub2 is being layered onto this road one part at a time, the frame's load
measured after each (`tools/profmax.cjs`, `tools/run.cjs`): see "The frame's budget" below.

## What must come over from fsub and fsub2

The owner's instruction (2026-12-02): this game is to have the important features of fsub (and
of fsub2, which was built from it).  The list, in the order the owner gave for layering them in;
tick each when it is in and measured.

- [x] Road at 60 Hz, the car sprite, simple driving
- [x] Music (hUGEDriver, the track's song)
- [x] Seven rivals: pace by chunk and skill, catch-up, bumps, stun, liveries
- [x] The car's sounds: engine note, brake scrub, rail rattle, crunch
- [x] Patches: dirt, jump pad (air, shadow), recharge
- [x] The four tracks: NEO CITY, BLUE DEEP, GOLD WIND, OLD PORT (road, pace, things, skyline, song);
      Select goes to the next track until there is a menu.  The ROM is 8 MB (MBC5's limit)
- [x] The four cars: ARROW, HORNET, BISON, COMET (top speed, acceleration, turn, grip, armour);
      Start goes to the next car until there is a menu
- [x] The owner's handling (`src/drive.asm`): the wheel's lock and F-Zero's turning by speed,
      momentum follows facing at the car's grip, the rail glances the car off and costs speed
      by the angle of the hit, braking before a bend charges a boost.  Two things differ from
      fsub2: off the rail the car comes round to its new course over a few frames (fsub2
      snapped the view in one), and the throttle table never rounds to nothing short of the
      car's top less a half (by the code, fsub2's COMET, "the fastest", stalled below the ARROW;
      not checked by running fsub2)
- [x] Status bar (`src/hud.asm`): place, lap, speedometer, energy cells.  Not yet: the
      low-energy alarm, boosts left
- [x] The race: 3-second countdown on the grid (a digit in the bar, a pip a second), 3 laps,
      the place needed each lap (7th, then 5th: OUT otherwise), OUT at no energy, past the flag
      the car rolls to a stop.  Not yet: the wreck's explosion, the places painted on the
      road, Start to go again (Start is still "next car")
- [x] Boost: one in hand at the start and one more a lap (Up; the count is in the status
      bar), boost pads; the low-energy alarm; the energy cells green, amber, red; Start goes
      again once a race is over; the pit's two recharge patches after the line
- [x] Barriers (a rival's lane each; a hit costs energy and knocks the car aside); the pounce
      (into dirt or a barrier, the last rival turns up on your tail); crosswind (GOLD WIND)
- [x] The jump after SNES F-Zero's (build O; see "The jump"): the nose in the air, the bounce
- [x] Rivals take the jump pads in their lane (their sprites rise by the flight's arc);
      scenery by chunk (city, underpass, water, fields: the ground's palettes change one colour
      every fourth frame, about four seconds for the whole picture; `SceneStep`)
- [x] Something of its own for each track: the crosswind (GOLD WIND), the gap in the road
      (OLD PORT), ice (BLUE DEEP; see "Ice"), and a fifth track made for this game, RING ROAD
      (see "RING ROAD"), with the song `road3e`
- [ ] The tunnel short cut (NEO CITY): parked at the owner's word, as link play is
- [ ] Signs and scenery announcements (left out for now at the owner's word)
- [x] Menu: track, car, rivals (NONE..EXPERT, their pace; five laps against HARD and
      EXPERT), mode (RACE, PRACTICE, LINK, LEARN: fsub's numbers), engine note, and
      COLOUR: OFF (the default) is all grey, as fsub and fsub2 were, or an hour: MORNING,
      AFTERNOON, SUNSET, EVENING (build U; see "Colour: the hours").  In colour each track's
      city and sky take the hour's colours, the rivals their liveries, the patches and the
      energy cells theirs; starting a race again moves the hour on.  GAS or Start races.
      In a race Select toggles the engine note, Select+Start is the menu
- [x] Course map (fsub2's own generator, its 24-line layout): the lap at the top of the
      screen, rivals as pixels on it, the player a small mark (a sprite; not yet an arrow that
      turns).  The sky scrolls under it from line 23 by the line interrupt
- [x] Link cable play for two (`src/link.asm`, build Q; see "Link play"): fsub's link code and packet, so fsub's
      web page links two browsers unchanged.  Both set MODE to LINK; on the race screen
      ("2P", driving alone) Start calls the other; both start again from the grid side by side.
      Each Game Boy races its own car and one rival and sends both, so four race: the two
      players and a rival each.  The caller's TRACK and RIVALS count; RIVALS NONE is the two
      players alone.  The other console's cars glide between packets: each packet carries the
      sender's frame count (3 spare bits), so the receiver knows the pace each car went at, and
      moves a quarter of the way to each new place.  Starting again after the flag starts the
      other console's race too (on their race changing, not differing: no ping-pong).  Never
      ranked out in LINK.  Solo costs about 50 cycles a frame more (the pump checks)
- [ ] The web page: `./deploy-web.sh` publishes the ROM and the player as the fsub2 page's
      default (and `?build=fresh`).  Lobby and link play work (the page finds wInMenu, wMode,
      wMenuDirty); ghost laps, records, the guide and rumble need the first fsub2's symbols
      (hTrackNo, hState, ...) and stay off for this build until it has them
- [x] The wreck: the car goes up in churning noise (fsub's), dense then thin, where it stood, and is gone
- [ ] The places painted on the road at the finish

## Build and run

    make                 # both ROMs (needs rgbds 1.0, python3 with numpy + Pillow):
                         #   build/fsub2.gb      Game Boy Color, 60 pictures a second
                         #   build/dmg/fsub2.gb  the original Game Boy, 30 (see the last section)
                         #   build/rom/fsub2.gbc, build/rom/fsub2.gb: the two named for what they run on
    make gbc             # or make dmg: one of them
    make road            # only when tools/roadgen.py changes: regenerates the road data (minutes)
    make PIC_MAX=40      # no road picture over 40 bytes of vertices: see the Makefile

Controls: Left/Right steer, B accelerate, A or Down brake.

## How the picture is made

The ground is the design's one static tilemap (`art/ground.png`): a road of every
width, one row per depth. Per scanline, in HBlank, the interrupt rewrites SCY (which row the
line shows = how wide the road is there), SCX (where the road is) and two palette colours
(the city flowing past).

Nothing is projected at run time. `tools/gen_road.py` renders, for every 16 units along the
lap and every 3.75 degrees of heading, the exact left and right edge of the road on every
line, and stores them as two short chains of (line, x) vertices (about 38 bytes a picture,
1.2 MB for a lap). Each frame the game takes one picture and moves its vertices with table
lookups only:

| Step | What | Exact? |
|---|---|---|
| forward | the camera moved ahead by the distance past the picture's position | yes, for a move along the view |
| turn | the view turned by the heading left over inside the 3.75 degree cell (16 sub-steps) | to rounding |
| slide | x moved in proportion to the line, for the car's offset across the road | yes, for any sideways move |
| walk | an integer line walk between vertices (y in quarter lines) gives one x per line | |

The car's state is kept in the picture's own terms, which is why no geometry is needed:
`wS` is where the line through the car, square to its heading, crosses the centre line; `wA`
how far along that line the car is; `wTheta` its heading against the road there. Driving
forward by u moves `wS` by u/cos(theta) and `wA` by u*tan(theta); a bend turns theta by its
curvature times the change in `wS`. The rail is read off the picture itself, on the car's line.

## Files

| Path | What |
|---|---|
| `src/main.asm` | the frame, the road renderer, the line interrupt, RAM; includes the rest: |
| `src/drive.asm`, `src/rivals.asm`, `src/objects.asm` | the car and its handling, the rivals, what lies on the road |
| `src/hud.asm`, `src/menu.asm`, `src/sound.asm` | the race's rules and status bar and course map, the menu, the car's sounds |
| `src/link.asm`, `src/link.inc` | link play: fsub's cable code and packet, and its numbers (MODE_*, LINK_*) |
| `tools/common.py` | shared numbers, the course's geometry |
| `tools/roadgen.py` | offline: exact road spans, fitting and encoding the chains |
| `tools/road.py` | the tables, and the run-time renderer integer for integer (the reference) |
| `tools/gen_road.py`, `tools/gen_data.py` | build the ROM's road data, graphics and tables |
| `tools/minimap/gen_tracks.py`, `tools/sync_tracks.py` | the tracks' layouts (courses, things, scenery, ice), and `design/data/tracks.json` written from them |
| `tools/gen_sky_rings.py` | draws RING ROAD's skyline, `design/art/sky_rings.png` |
| `tools/gen_ground_moon.py` | draws RING ROAD's ground, `design/art/ground_moon.png` |
| `tools/gen_ground_grass.py` | draws GOLD WIND's ground, `design/art/ground_grass.png` |
| `tools/run.cjs` | run the ROM headless in binjgb with a scripted or automatic driver |
| `tools/ref.py` | check a run against the reference: spans and SCY/SCX of every line, bit for bit |
| `tools/check_road.py` | accuracy of the reference against exact geometry on random car states |
| `tools/pops.py`, `tools/prof.cjs`, `tools/shots.py` | twitch detector, profiler, screenshot sheets |
| `tools/profmax.cjs` | per-frame profile: the average frame and the heaviest ones, by routine |
| `src/hUGEDriver.asm`, `tools/uge.py` | the music driver and the song converter, as in the 30 Hz fsub2 |
| `tools/minimap/` | the course map's generator (`gen_minimap.py`, with the 30 Hz game's `gen_gfx`, `gen_tracks`, `gen_physics` it reads constants and tracks from) |
| `web/` | the browser player published with the ROM by `./deploy-web.sh` (lobby, `link.js` the cable) |
| `tools/netlink-test.mjs`, `tools/web-link-test.sh` (`.mjs`) | link play: two Game Boys through `web/link.js` in Node; two pages in headless Chrome |

## Testing

    node tools/run.cjs 2400 "auto:0-2400" build/run     # also: weave, wall, rand; or "B:0-600,R:100-140"
    python3 tools/ref.py build/run
    python3 tools/check_road.py 0 600

`run.cjs` expects a binjgb wasm build (`BINJGB=dir`, default `../../binjgb/out/Wasm`).

Link play, two Game Boys through `web/link.js` (the page's own cable code):

    node tools/netlink-test.mjs           # in Node, a simulated network (LATENCY, JITTER, LOSS);
                                          # SHOTS=dir saves both screens, DUMP=1 the records
    tools/web-link-test.sh                # two pages in headless Chrome through a local lobby server

Measured on NEO CITY (binjgb, which models double speed), four drivers (centre line, weaving,
leaning on the rail, random), 2,400 frames each:

* every frame is a new picture (60 Hz); a frame's work ends on line 90 to 100 of 154 on
  average, 144 at worst
* 0 lines differ from the reference in 9,584 frames
* against exact geometry, on random car states: 97.6% of visible edges within 1 px, 99.3%
  within 2 px

## The frame's budget

A frame is 35,112 cycles (154 lines) and every frame is a picture, so the heaviest frame is
what counts. `node tools/run.cjs 2400 "wall:0-2400" build/run` prints the line each frame's
work ended on; drivers `auto`, `weave`, `wall`, `rand`, `left`, `right`.

| Build | Average frame ends on line | Heaviest |
|---|---|---|
| road alone, pictures uncapped | 90-100 | 144 |
| road alone, `PIC_MAX=40` (now the default) | 89-97 | 123 |
| + song, 7 rivals, the car's sounds, patches | 112-115 | 142-148 |
| + four tracks, the owner's handling, status bar, race rules | 103-121 | 138-150 |
| + boosts, barriers, menu, course map; `PIC_MAX=36` (the default now) | 106-123 | 139-152 |
| the same at `PIC_MAX=40` (the default again: the owner saw the road wobble at 36) | 110-125 | 142-153 |

What was done to fit: no road picture stored with more than 40 bytes of vertices
(`PIC_MAX`); the 16 x 8 multiplies by table (`MulU8`); the spans-to-scroll pass unrolled, one
copy per line; rivals kept in distance order by one comparison a frame; a rival's ground line
worked out every other frame unless it is beside the player, its x every frame; the road
ahead summed only as far as some rival is; a frame that reaches the rivals late (line 77)
places one in four afresh and leaves the rest where they were (`wLateCount` counts those
frames: 0.5 to 4% of them then; 3 to 16% since the handling and status bar went in, GOLD
WIND the lightest and the weaving driver the heaviest: room has to be found here next).

The other tracks have busier pictures than NEO CITY (a hairpin seen at a wide angle shows the
road in several pieces).  Two changes to the generator keep them in budget: a jump of an edge
from one place off the screen to another spends no vertices, and a picture still over the cap
at the loosest fit is fitted more loosely toward the horizon.  Longest picture: 50, 56, 44, 62
bytes on the four tracks; all four tracks, six drivers, 2,400 frames each: every frame on time.

Where it goes in an average frame of about 27.7k: chain walk 10.4k, line interrupt 5.9k,
spans to scroll 3.2k, road set-up 1.8k, rivals about 2.6k, driving 0.8k, stripes 0.7k, music
and sounds about 0.9k, patches about 0.5k.

## The rail

The car is kept on the road by geometry, not by the picture (`RailTest`, `src/drive.asm`): its
offset square to the road is worked out exactly from (a, theta) and the bend, taking the bend
both where its across-axis crosses the centre line and at the foot of its own perpendicular,
and counting it at the rail if either says so.  `python3 tools/railcheck.py RUNDIR TRACK`
measures a run against the course itself: the rail is 72 units out, the road's edge 84, and in
13 scripted runs over the four tracks the car's furthest was 79.  (Before: the test read the
drawn edge, which runs off the screen on the right in a bend, and the offset is one signed
byte, which wrapped at 128 and put the car on the other side of the road.)

At `PIC_MAX=40` one frame in 31,200 of those runs was late (a picture shown twice).

## Seven in the race, five in sight

Two of the seven rivals are backmarkers (`RivalStart`, `R_SLOW`): slower than the player at
every level, never hurried along and never pouncing, so they are soon behind and can be lapped
(a rival is kept within half a lap of the player either way, with `R_LAPS` counting laps up or
down, so one a lap behind shows again on the road ahead).  No more than five rivals are drawn
at once (`MAX_SHOWN`).

`make` with `-D PROF` (see `tools/phases.cjs`) marks which part of the frame is running.  In
the heaviest 1% of frames: road chains 14.4k, line interrupt 6.2k, place rivals 3.8k, finalize
3.8k, driving 2.0k, moving rivals 1.1k, palettes 0.7k, music 0.6k.  Drawing five rivals rather
than seven did not lower those frames; cutting the driving's four 16 x 8 multiplies to 8 x 8
did, by about 400 cycles: 15 scripted runs (36,000 frames) have every frame on time, the
heaviest ending on line 145-152 of 154.

## A pass over the key loops (build M)

Measured before and after with the same 14 scripted runs; average frame about 3 lines
lighter, heaviest 142-151 of 154 (was 147-153).

- Line interrupt: a palette's flag is stored already pointing at its colours 2 and 3 (no
  `or 4`), and the palette path ends with its own copy of the scroll (no jump back): about 5
  cycles on each of the ~45 lines a frame that load a palette.
- Chain walk: the general line loops store the x straight from its register (one instruction
  fewer a line); the picture is copied out of its bank two bytes a turn.
- Driving: the slip's two multiplies are 8 x 8 like the rest; the rail test is skipped when
  the car is within 30 of the centre line, where no angle or bend can put it at a rail.

Looked at and left: the vertex transform, the under-4-px slope set-up and the under-1-px line
loop in `DrawChain` (already table-driven, nothing to take out), the unrolled `FIN_LINE` (its
common path could lose the jump to `.store` only by moving every other path out of line), the
shear table's fill (7 cycles a line, 112 lines), `BuildPal`'s copy (7 cycles a line).

## The jump (build O)

The owner found build N's jump "a bit too high and too far" (28 px up, 80 frames, about 640
units: two and a half chunks, so from a pad with two chunks of straight after it the car came
down in the bend).  SNES F-Zero's was measured for the feel (the bot driven to Mute City I's
plate, then flown with different buttons held):

| SNES F-Zero, in at 7.5 | first touch | whole flight | distance | speed after |
|---|---|---|---|---|
| nothing held but the throttle | 64 frames | 80, with one bounce | 647 (2.5 road widths) | loses about 1.0 of 8.5 |
| nose up (Down) | 80 | 82, no bounce | 681 | keeps it all |
| nose down (Up) | 52 | 65, with one bounce | 522 | loses about 1.0 |
| in at 5.6 | 49 | 63 | 401 | |

It goes up at half its speed (in its own height units) and falls 33/256 a frame; 25 with the
nose up and 41 with it down.  A flat landing bounces back up at about a quarter of the speed
it came down at.  Its car rises 65 of the screen's 224 lines.

Here (`UpdateObjects`, `src/objects.asm`), the same shape to this road's scale (168 wide to
F-Zero's 258):

| fsub2, ARROW in at 7.5 | first touch | whole flight | height | distance | speed after |
|---|---|---|---|---|---|
| nothing held | 46 frames | 57, with one bounce | 18 px | 421 units | 6.96 |
| Down (nose up) | 60 | 60 | 23 px | 450 | 7.50 |
| Up (nose down) | 36 | 44, with one bounce | 14 px | 325 | 6.94 |

- Up at 7/32 of the speed (pixels, 8.8); gravity 18, 14 nose up, 23 nose down.
- Nose up at the touch it lands clean; otherwise one bounce and 0.63 of speed gone
  (`LAND_COST`).  Leaving the ground costs nothing now.
- In the air Down is the nose and does not brake, and Up does not fire a boost.
- **The wheel in the air** (the owner, 2026-12-13: "make it possible to steer ever slightly in
  air to correct an overcorrection") brings the car's path round itself, to the side it is
  held to, by 21/256 of a step a frame right over (`AirPath`, `src/drive.asm`: 3/2 of the
  lock), and turns the nose no more than a step past the path (`AIR_LEAD`).  Hands off, the
  path follows the nose as slowly as before (`GRIP_AIR`).  Before, the path followed the nose
  at 8/256 whatever was held, and the nose swung broadside, 26 steps in a flight: steering
  back against a drift hardly moved the car, and over a gap it dropped it in.  Off a gap's
  pad 4 steps askew (the road's edge is at 42): hands off it comes down 43 to the side; the
  wheel held back for 24 frames of the 71, at 25 (before, 35).  A tap from dead straight
  moves the car a little less than it did.
- The car's sprite rises by its true height (before: three times it).
- Rivals' flights are 44 frames and as high as the player's (`HopArc`).
- `NOSE=D node tools/run.cjs ...` holds a key while the car is in the air.

### Higher, with a bounce that shows, and more wheel in the air (build AA, 2026-12-20)

The owner: "we need to be able to steer a bit better mid-jump", and "I think the jump was a
bit higher in the original measurement of f-zero and had a bounce on land".

- **Higher.**  The flights are as long and as far as build O's; they are drawn 12/7 as high
  (`GRAVITY` 31, 24 nose up, 39 nose down; up at 3/8 of the speed; the gap's pad the same:
  `GAP_G` 17, 14, 22).  The ARROW in at 6.9: 26 px up for 15, 34 with the nose up (20), and
  32 off a gap's pad (19).  F-Zero's car rises 65 of its 224 lines, which is 42 of this
  screen's 144; build N's 28 px was "a bit too high and too far", but that flight was also
  half as long again.  Rivals' flights are as high (`HopArc`).
- **The bounce** was F-Zero's quarter of the speed down, which on this screen was under a
  pixel for 10 frames: nobody saw it.  Now 3/8 (`UpdateObjects`): 3 px and 15 frames after a
  plain jump, 2 px and 12 frames off a gap's pad.  It carries the car about 25 units further
  than before; landing nose up is still clean.
- **The wheel in the air** turns the path twice as fast as build Z's (`AirPath`: three times
  the lock, 42/256 of a step a frame right over).  Held over for a whole plain jump from
  dead straight the car comes down 31 units to the side (before, 13; the road's edge is at
  42); for a whole flight off a gap's pad, 59 (25).  The nose still leads the path by a step
  at most.

## The rail's flash (build AA)

The owner: "it would be good if there was some indication that you were hitting the edge,
maybe a flash of some kind".  While the car is on the rail, and for 10 frames after a knock
that hurt, it is drawn every other pair of frames in another palette (`.player`,
`src/rivals.asm`, `hHeroPal`): in colour the red livery's, with COLOUR OFF the patches' (a
dark body with a light shade), on the original Game Boy the rivals' grey.  With the rattle
and the rail's sound that were there.

## The COMET is a hover car, and the cars' liveries (build AA)

The owner drew a sheet of a hover car seen from behind at five heights of the camera
(`design/art/hover_car_sheet.png`), "since the comet looks too much like a spaceship and not
enough like a hover car", and picked the second from the top ("it shouldn't be the top view
but the one down from that I think looks best").  `tools/hover_car.py` makes the COMET's
four pictures from it: the 16 px car is the second view as drawn; the 12, 8 and 4 px cars up
the road are shrunk from the third, fourth and fifth, as a car further off is seen from
lower (the camera looks down at the player's car by 26 degrees, at a car on ground line 40
by 14 and on line 20 by 7), with an outline put back round each.  Both builds, and the NES
reads the same files.

On the Color the player's car has its hull's livery, as the rival that flies that hull has
it (`HeroLivery`, `src/rivals.asm`; the owner: "ideally when the player plays this car it is
also green on the color", "same when player chooses the arrow--it should be red like the red
car"): the ARROW red, the COMET green, the HORNET and the BISON white as before.  Not with
COLOUR OFF, not linked (white and red are the two players there), and not on the original
Game Boy ("it should remain white as per usual").  A red car's flash on the rail is the
white one.  With the player in the red ARROW the two red rivals are white
(`InitRivals`; the owner: "it's weird to have 2 red cars.... maybe the rival one should be
white if the player chose red"); with the green COMET the green rival stays green ("I like
the green").

## NEO CITY's second jump pad (build AE)

The owner, 2026-12-21: "for the Neo City first track it would be nice to move the jump pad
from just behind the rough road/bush to on the long straightaway that just has a sign.  In
fact we could move the sign to where the bush was and the bush to where the jump pad was
...then the player has a nice long straightaway to jump on in the first level".  So
(`thing_table`, `tools/gen_data.py`) the pad that was on the left at chunk 43 is at chunk 30,
in the middle of the road ("can we move it to the center of the track too?"), in
the seven chunks of straight from 27 (three before it to see it coming, three after to come
down on); the sign that stood at 31 is at 41, on the left; and the dirt of 41 is at 43 (the
dirt at 45 stays).  The NES has the same table.

## The jump's surge (build AF)

(The owner, 2026-12-21: "strategically it doesn't seem to make much sense to take the jump pads
if they slow you down... how did f-zero make it beneficial".)

SNES F-Zero, Mute City I's plate at 8.0 with the gas held, against the same stretch driven
past the plate's side (the bot's saved state; the speed read every frame): the plate takes 0.5
off, then puts 1/16 a frame on for 16 frames, only with the gas held.  So 8.5 in the air, where
the car beside the plate has 8.05.  Landing nose up keeps it; flat costs 1.0.  This game had
the landing's cost and not the surge, so a pad only ever lost time.

Now a jump pad (not a chasm's: `wFloat`; the gaps are as hard as they were) sets `wLift`, and
`Handle` puts on 1/16 a step for 16 steps in the air with the gas held; the top is 1 higher
for the flight.  After a clean landing the speed bleeds down as after a boost.  No 0.5 off,
and the flat landing's cost is as it was (0.625).  NEO CITY's middle pad, frames over the
four chunks from it (ARROW / COMET): beside no pad 139 / 146; flat 133 / 137 (was 145 / 153);
nose up 129 / 130 (was 139 / 146); a boost pad there would be 106.  `LIFT_TIME`, `LIFT_STEP`.

## Which rival flies which hull (build AD)

Not drawn by lot: a rival's speed is its record's skill (`RivalStart`: two backmarkers and
five who race, the last the fastest) and the level's pace, and its hull is set by its
record and the player's car (`HullGrid`, `src/rivals.asm`).  The owner, 2026-12-21: "I'd
prefer the other Arrow and Comets to be the faster cars and have the other car shapes be 3
and 4 respectively ... the wasp/hornet should be third and finally the bison should
generally be fourth...though we can repeat the next set for the last 3 rivals".  So the
fastest rival is an ARROW (red), the next a COMET (green), then a HORNET (purple), then a
BISON (orange); the fifth racer and the two backmarkers are the three hulls that are not
the player's, in that order again.  Two of every hull on the grid, the player's included, as
since build W.  (Before, the slowest backmarker had the player's hull and the others went
round in turn from it.)  Linked, each player's own rival still has that player's hull.  The
original Game Boy's rivals all have the one shape, as before.

## The engine's note (build AC: build Z's again; the NES keeps build AB's)

The owner, having heard the notes side by side (F-Zero's alone, build Z's, build AA's, build
AB's alone and in each game): "put 2 into the gameboys and 6 into the NES".  So from build
AC both Game Boy builds have build Z's note again (`DriveSound`, `src/sound.asm`: the
register is $2C0 + speed / 4 + the rev, 97 Hz standing and about 150 at 7.5), and the NES
keeps the note after F-Zero's that is described below (`nes/src/sound.s`, `music.s`).  What
follows is build AB, as the Game Boys had it for a day and the NES has it; its Game Boy
code is `git show 57e1cbf:fsub2/src/sound.asm`.


The owner, of build Z: "the whine of the engines was more high pitched in the original
f-zero giving the sense of increased speed, could we try that?"; of build AA, which doubled
the note's climb: "the whine of the engine doesn't sound quite right.... can you examine the
tones that somehow F-Zero uses and see what is different about the engine hum and how we can
give a similar feel on the limited NES and Gameboy hardware".

**What F-Zero does** (read out of the SNES's sound chip a frame at a time while the bot drove
Mute City I: the emulator's saved state has the DSP's registers and the sound memory):

- The player's engine is one voice (the last of the eight) playing one looped sample, number
  $28: 448 samples of eight levels, some 31 uneven cycles (14.5 samples each on average,
  with strong second, third, fifth and sixth harmonics).  So it is a buzz, not a tone: a
  band of pitches about an eighth either side of its middle, and under it the loop itself
  coming round (9 times a second standing, 70 at speed).  The other cars' engines are the
  same sample on the voice before it.
- Its pitch is the speed, in a straight line: off the gas the voice's pitch register is
  about 500 + 300 x the speed (the same 8.8 speed as here), which is 271 Hz standing, 890 Hz
  at 4, 1,490 at 7.5.  On the gas it is about 1.4 times that (2,150 Hz at 7.5 to 8), but it
  gets there slowly: off the line the note is the coasting one and catches up over the next
  second.  Let go of the gas and it is the coasting note at once.  2,490 Hz is its ceiling.
- Every time the gas goes on there is a kick: 12 frames at 152 Hz, three times as loud
  (87 of 127 for the usual 27), and then the note.

**What was different here.**  Build Z's note went from 97 Hz to 150 at 7.5; build AA's to
340, and along a curve (the register is a period: it crawled at low speeds and shot up near
the top).  Both were a clean pulse, a beep, with nothing happening as the gas went on or
off but a small step.

**Now** (`DriveSound`, `src/sound.asm`; the NES: `src/sound.s` and, for the roughness,
`src/music.s`), still the one pulse channel:

- The note is in units of 10.8 Hz and goes through a table to the register (`EngTab`), so
  it is F-Zero's straight line: 25 + 15 x the speed off the gas (271 Hz, 1,490 at 7.5).
- On the gas the rev is added: it climbs a unit a frame toward 3/8 of the note, is dropped
  when the gas is let go, and is kept (falling a unit every four frames) for when it is
  pressed again: about 2,000 Hz at 7.5.  `ENGINE_MAX`: 2,490 Hz.
- The kick: 12 frames at 152 Hz at volume 11 as the gas goes on; the note is at 4 on the gas
  and 3 off it (`EngVoices`).
- The roughness: every frame the note is moved by -3..3 thirty-seconds of itself, 16 values
  in turn (`EngRough`), which smears the pulse into a band as wide as the sample's.  (The
  original Game Boy and the NES's game step twice a picture: the table's even and odd places
  each add up to nothing; the NES puts the roughness on in its music driver, every frame.)

Not F-Zero's: the buzz within a cycle (a pulse channel has one shape), and the hum of the
loop coming round.  The old notes: build Z's is `git show 3a3fc47^:fsub2/src/sound.asm`,
build AA's `git show 3a3fc47:fsub2/src/sound.asm`.

## The gap (OLD PORT)

The owner's ask: a stretch of OLD PORT's long straight with no road and a jump pad before it;
miss the pad and the car blows up; rivals all leap it; the player crosses by speed ("Speed",
of energy cells or speed), with a speed in the top two thirds of the car's range.

- **Where**: OLD PORT's middle jump pad (chunk 51, three chunks into the last straight) is the
  gap's pad (`thing_table` in `tools/gen_data.py`, kind 6); the road is not there from 96
  units into that chunk for most of the next (`GAP_FROM`, `GAP_LEN` 374).  The barrier a chunk before, in line with the pad, is gone.  (First it was 128
  units, cleared at a third of top speed; the owner: "I just sail right past it... make the
  gap longer so that the slowest car has to get up to maybe 90% of its usual speed and the
  faster ones can still sail a bit lower by": 416.  Then, 2026-12-13, "the jumps are a bit
  too long on the last 2 levels ... reduce them by 10%": 374, there and on RING ROAD, and the
  flight shorter with it.)
- **The pad** throws every car the same, whatever its speed or the car, and the fall is slow
  (`GAP_G` 10 for the jump's 18; the nose works as in any jump), so a flight is 63 frames at
  any speed (69 at 416 units), 19 px high, and as far as the speed takes it.  The take-off (`GAP_VZ`) is set so
  that 6.75 a frame all the way (`GAP_NEED`, nine tenths of the ARROW's 7.5) just clears it
  from the pad's near end.  Measured, the throttle held (the car still gains a little in the
  air): the first three cars are across leaving the pad at 6.4, the fourth at 6.7, the same
  as at 416 units; steering back against a drift on the way costs up to 0.25 more.
- **Anywhere across** (build AA; the owner, 2026-12-20: "only in the old town ... you could
  jump anywhere in the wide gap, not just in the middle area"): OLD PORT's pad has bit 3 set
  in the things' table (`GAP_WIDE`; `thing_table` code 16) and throws the car wherever it is
  across the road; RING ROAD's chasm pad is still the middle of the road.  It is drawn as
  three ramps: the middle one, and a smaller one either side 5/8 of the way to the road's
  edge on that line (`PlaceObjects`: eight sprites at the most).
- **Gone**: on the ground in the gap (on RING ROAD: the pad missed), or coming down in it (too slow, or the
  nose held down at a low speed), `wHealth` is set to nothing, as for a landing off the road
  (`InGap`, `UpdateObjects`), in PRACTICE too.
- **Rivals** all fly it, whatever their lane: each takes off at its first look from the
  pad's near end, and while over the gap does not come down past the top of its flight
  (`MoveRivals`, `.gap`).
- **The picture**: the ground's map has its first 11 rows again from row 14 with no road
  (`GapRows`, at a track's loading: no new tiles; the city's tiles of each side are moved in
  to the middle, so its lines run in toward the horizon as beside the road; the owner: "they
  should angle in rather than angle out").  `GapLines` works out which ground lines the gap
  is on (its two ends' depths from the car's distance and heading: the road is straight from
  three chunks before), and after `Finalize`, `GapScroll` gives those lines one SCY and an SCX
  that puts the rows' middle where the road's would be.  Both builds; on the original Game Boy
  a pair's second line shows the next row, which is the next depth's.
- `tools/ref.py` has the same sums (`gap_lines`, `gap_scroll` in `tools/gen_data.py`): 0 lines
  differ.  The frame: every one on time in the same runs as before, about half a line heavier
  on average.  `MORTAL=1 TRACK=3 POKE=wS+2=48@250 node tools/run.cjs 520 "auto:0-520" DIR 4`
  drives it (without `MORTAL` the test drivers' energy is topped up every frame and they
  cross the gap on the ground).

- **The course map** leaves the gap out of the course's line (`gap` in
  `tools/minimap/gen_minimap.py`: two pixels, the least that shows), and a car's dot over
  it is drawn at the gap's nearer end, so the dot jumps it (a dot's pixel is given back as
  course when it moves on).

Not done: the edge of the gap is level across the screen whatever the view's angle (it is
right at the middle of the road).

## Ice (BLUE DEEP)

The owner (2026-12-10): "the ice could cover the whole road and change dynamics", "require
more braking", "whole road for a few seconds, like in fzero level 2".  Three stretches of
BLUE DEEP are ice from edge to edge (`tools/minimap/gen_tracks.py` `ice=`: chunks 9-14 through
the first left, 26-33 through two of the Waves, 53-58 through the last sweeper; about three
seconds each at speed; bit 7 of the chunk's scenery byte in the ROM).

- **Driving** (`src/drive.asm` `GRIP_ICE`): on ice the car's path comes round to where its
  nose points at 56/256 of a step a frame (off ice: the car's own grip, 160 once it slides),
  and at 120 under a speed of 6 (four fifths of the slower cars' top speed).  So a bend in
  ice taken flat out puts the car on the outside rail, and braking for it does not.  On the
  rail the ice counts for nothing.  Measured with `tools/run.cjs`'s drivers over a lap in the
  ARROW: `auto` (flat out, aims for the middle) is on the rail in all three stretches (energy
  64 -> 58, 58 -> 46, 35 -> 29); `icy` (the same, braking to 5.7 for a bend in ice) touches
  none, for 140 frames more on the lap (2,704 against 2,564).  Rivals take no notice of ice.
- **The picture** (`IceStep`, `src/main.asm`): the road is drawn as ice from a chunk before
  it begins.  The Color's road is one colour of the ground's palette that no line changes:
  it fades to a pale blue (near white with COLOUR OFF) over 16 frames, written in the
  vertical blank, and back after.  The original Game Boy's lines each bring a BGP: the
  road's two bits of every one are turned white, a palette a frame.
- Not on the hairpins: no speed gets the test driver round one on ice without the rail.
- The original Game Boy's build: on BLUE DEEP the `wall` driver (leaning on a rail all the
  way) had one picture in 1,879 late (three frames, not two), off the ice; with no ice in the
  build the same run had none in 1,380 but came within 3% of the limit.  The other drivers:
  none late.

## RING ROAD

The fifth track, made for this game (the owner, 2026-12-10: "a very creative new level with
the music road3e ... a special new location that harkens back to the fzero series but has a
unique and creative look ... a very long section that curves back and forth a lot ...
multiple jumps in a row").  A moon's crust under a ringed giant.

- **The course** (`tools/minimap/gen_tracks.py`, the last of `TRACKS`; 64 chunks as every
  lap is).  The Serpent, chunks 10-29: ten bends of 45 degrees one after another, left and
  right, a boost pad inside five of them and dirt outside the other five (build AF, below).  The hairpin.
  The Leap, 35-41: a boost pad (a jump pad until build AE), a chasm (a gap in the road with
  its pad, as OLD PORT's) and a jump pad down one straight.  The Steps, 44-48: three square corners, a barrier between
  each.  A second hairpin, and a second chasm (its pad at 58) on the way home.
- **Two gaps**: a track has two at most, eight chunks apart or more, so that one is in sight
  at a time; each frame goes by the one near the car (`PickGap`, `wGaps`).  All four cars,
  flat out down the middle, clear the Leap and the last chasm (the slowest leaves the
  Leap's chasm pad at 6.75 units a frame and the last one's at 6.80; on OLD PORT's gap, the
  same length, the ARROW crossed at 6.54 and not at 6.33).
- **The Leap's boost pad** (build AE; the owner, 2026-12-21, in the COMET: "I keep getting
  wrecked when I have just too little velocity on the long jump and fall short.  Maybe
  instead of the double jump pads we should have a boost earlier on in that section of
  road?").  Measured: out of the hairpin the COMET, the slowest to gather speed, left the
  chasm's pad at 6.65 on a clean line, where it wants 6.75 (the jump pad three chunks before
  cost it its landing, and more since build AA's bounce; the other three cars got across at
  7.0).  With the first pad a boost pad in the middle of the road (`thing_table`) every car
  leaves the chasm's pad at 9.0.  The last chasm is as it was: the COMET leaves its pad at
  6.95 to 7.2, the others at 7.3 to 7.5.
- **The Serpent's things** (build AF; the owner, 2026-12-21: "it's a bit weird to have the
  boost on every corner cus I can effectively just go to a straight line to get the best
  speed... I'd rather have to twist and turn").  The pads were left, left, right, right,
  right, each with dirt after it on its own side, so a line along the pads' inner edge took
  every pad and missed the dirt.  Now, by chunk from 10: pad L, pad R, dirt R, dirt L, pad R,
  pad L, dirt L, dirt R, pad R, dirt R: the inside of every bend is the way.  Frames from
  chunk 9 to 30, the mean of the four cars: down the middle 728 (touching nothing);
  along one side 758 to 880 (before: 724 to 815, the best car 659); weaving 608 to 643 (before 646).  With
  nothing on the road every line takes the same time (a bend does not slow a car here), and
  with a pad inside every bend one side still gets half of them (590 to 655).
- **The Leap without its boost pad**, tried again with the jump's surge (build AF), the COMET,
  135 runs of a driver with 0 to 6 frames' lag and sloppy lines through the hairpin: across
  in 123 with the boost pad, 91 with nothing there, 103 with the old jump pad, and all 135
  with the jump pad and the nose held up over both.  The owner: "keep the boost pad for now".
- **The look**: its scenery set is the crust, the underpass and lava (`tools/gen_data.py`
  `SCENERY_SETS` 2): lava is the city's shades the other way up, so what was street and wall
  glows and what was lit roof is dark crust; it is under the Leap and the last chasm, and in
  grey and on the original Game Boy it is the picture in negative.  The skyline is drawn by
  `tools/gen_sky_rings.py` (`design/art/sky_rings.png`): the giant half risen, its rings,
  a crescent moon, volcano cones with plumes.  Its four hours (`SCHEMES`) have skies of
  their own: the sky's "buildings" shade is the giant, its "lights" the rings and stars.
- **The song** is `design/sound/road3e.uge` (bank 10; the track's hours beside it).
- **The ROM**: its road pictures are 60 banks (0.94 MB); the ROM has 314 of its 512 banks in
  use.  A block of road pictures the same as one anywhere before it on the lap is stored
  once (`tools/gen_road.py` `pack`; before, only one the same as the block just before):
  3 banks less for RING ROAD, 6 for GOLD WIND, 3 for BLUE DEEP.  The lap is not longer than
  the others': a lap is 64 chunks everywhere in the game (positions, the link's packet, the
  course map).
- The link's packet has three bits for the track (it had two).  `web/ghost.js` knows its name.
- Laying out a track: edit `gen_tracks.py`; `make` writes `design/data/tracks.json` from it
  (`tools/sync_tracks.py`), and draws the road pictures again if the course changed (a few
  minutes).

### RING ROAD's ground: craters, not a city

(The owner, 2026-12-10: "an entirely different background picture instead of a city one...
like mooncraters".)  A track's ground was always its own picture and tiles; what was shared
was the city's rhythm, the palette flags.  Now a track has a ground style (`GROUND_OF` in
`tools/gen_data.py`, by skyline): its picture (`design/art/ground_moon.png`, drawn by
`tools/gen_ground_moon.py`: the road, kerb and dashes are `ground.png`'s pixel for pixel), its
strips (`depth_strip("moon")`), its palettes and its flags, in two banks of their own
(`BANK_PALF1`, `BANK_PALN1`; `BuildPal` takes the banks from `wPalF`, `wPalN`, set from
`TrackTab`).

The technique is the city's, so the picture still cannot move: lanes run to the horizon and a
line's palette says what each lane is at that depth.  A crater is three lanes: the middle one
(colour number 3) a pit for its whole length, the two beside it (colour number 2) for the
middle of it, which cuts the corners off; a lane alone gives small pits.  From near to far a
pit is a lit lip, floor in the light, the far wall's shadow, a lip.  Colour number 0 is the
dust (not black, as the city's streets), and a lane out of a pit has the dust's shade, so it
is not seen.  All pits lie at the same few depths in every lane (two strips are all there
are), so they come in rows.  On the lava stretches the lanes run with lava and the pits are
pools; in grey and on the original Game Boy the lanes stay dim there, so the road is still
told from them.  Not judged by the owner yet.

### GOLD WIND's ground: grass and wheat in the wind

(The owner, 2026-12-10: "a green tall grassy appearance where the grass waves a bit.  Maybe by
changing tile map best effort for the grass tile", then "in some times of day it should be
waving fields of gold: wheat".)  A third ground style, `grass` (`design/art/ground_grass.png`,
drawn by `tools/gen_ground_grass.py`).  It is not lanes run to the horizon: every cell of a
tile row is one of two tiles of blades leaning right, finer the farther off, so the whole
field is a few dozen tiles.  The palettes cut the blades into tufts (`grass_strip`: dark
between two, stem, leaf, lit tip).  Green in the morning only; gold wheat at every other hour, dark gold in the evening
(`WHEAT_HOURS`, the owner: "night should also be dark gold.  Only morning as green"); grey and the original Game Boy: dark, with pale tips.

The wind (`grass_script` in `tools/gen_data.py`, `GrassStep` in `src/main.asm`): 198 cells of
the map are grass and nothing else.  Mirrored, a cell's blades lean left; left alone half are
mirrored.  A script of (address, value) writes, a step a frame in the vertical blank, sends
a band across the map with the wind, far rows first: in it the blades lean with the wind and,
on the Color, are lit (the cell takes the background's palette 1, whose colours 2 and 3 are
free: it is the black above the sky); behind it they spring back the other way.  Between gusts
a cell here and there stirs.  The Color writes the cell's attribute; the original Game Boy,
which has none, the cell's tile or its mirror image (the mirrored tiles are in its set), with
a narrower band and no lit blades.  The script goes round with the car's own gusts
(`hGameFrame`, as `src/drive.asm`), and each round is picked for the wind where the car is: the
band is seen coming over the far field just before the car is pushed, the same way.  At most
20 cells a step (14 on the original Game Boy: all the writes are over 3,556 dots into the
blank's 4,560 there, 1,738 on the Color).  Not judged by the owner yet.

## The lean (build P)

fsub's car leans into a turn for nothing: its sprite is two halves, and the half on the
inside sits a pixel lower.  The same here (`PlaceRivals`, `Project`, `src/rivals.asm`):

- The player's car leans when the wheel's lock is 7 or more of its 14 (not in the air).
- The two nearest rivals drawn (`LEAN_SHOWN`), at the 16 and 12 pixel sizes, lean toward the
  lane they are moving over to; otherwise by their heading against the view (their chunk's
  heading at its start plus its curve for as far as they are into it) plus half the chunk's
  curve, so a car in a bend leans into it.  4 steps (7.5 degrees) or more leans (`LEAN_AT`).
- A frame whose rivals start on line 76 or later leaves the leans as they were (`LEAN_LY`).

Cost, same 12 runs as build O (four tracks; centre line, weaving, racing among ROOKIE
rivals): the heaviest frame ends about a line later (139-152 of 154, was 137-151), every frame
on time, the road still bit for bit the reference.

There is no drawing of a car turned anywhere in fsub or fsub2: every car is one symmetric
picture.  Drawn turned frames (rotations of the 16, 12 and 8 pixel cars, four a side, about 40
sprite tiles of the 46 free) were tried on paper only.

## Link play (build Q)

The owner's ask: "get link play working again.  Ok to have only 2 rivals with link play
active for a total of four racers... borrow the link play code wholesale from the fsub1",
and a mode with just the two players (that is RIVALS NONE).

- **The protocol is fsub's** (`fsub1/fzero.asm`, "Link cable"), byte for byte, so fsub's web
  page and its lobby link two browsers unchanged (`web/link.js` plays the other console for
  each page).  Both pick MODE LINK; on the race screen ("2P": racing alone, waiting) Start
  calls ($AA), a waiting console answers ($55), both start again from the grid, the caller
  on the left.  The caller then clocks 9-byte packets a byte at a time: sync (track, race),
  position (laps done x 16384 + wS), x, state, one rival's distance and lane, the level,
  a checksum.  The caller's TRACK and RIVALS count: the other follows.
- **Four racers**: each console races its own car and one rival (record 0) and sends both;
  record 1 is the other's rival, record 2 the other player (`RF_REMOTE` in the record's new
  flag byte, `R_FLAG`); records 3-6 are parked (`RF_PARKED`: not moved, mapped or pounced).
  `MoveRivals` is built twice from one macro (`RIVAL_LOOP`), so solo play checks no flags.
- **Gliding**: a car from a packet would stand still for a frame or two and jump.  The
  packet's three spare bits carry the sender's count of frames driven (`hDriven`), so the
  receiver knows exactly how far each car went in how many frames: that pace moves it on
  between packets (`MoveRivals`), and each new packet moves it a quarter of the way to where
  it says (`.glide`), so a packet a little later than the last is no jolt.  Big gaps (a
  first sight, a restart) go all the way.
- **Restarts**: Start after the flag flips our race bit (`wGen`) and the other console
  starts again when it sees their bit *change* (`wTheirGen`); fsub starts again when the bit
  *differs* from its own, which with a network's latency sends both back and forth.  The link
  is kept through Start (`wLinked`, `wGen` beside the menu's bytes, which Start does not
  clear); the menu drops it.
- **The port is polled** (`LinkPump`, seven times through the frame and on every line's wake
  while waiting for VBlank), never interrupt driven, so the line interrupt is never late.
- **The page** finds the menu and mode at `wInMenu`, `wMode` (the first fsub2's `hMenu`,
  `hMode` still work) and writes `wMenuDirty` to make the menu show MODE set to LINK.  The
  render's own `hMode` was renamed `hRMode` so the page could never read it by mistake.

Measured: solo about 50 cycles a frame more (the pump checks), no frame dropped in the
weave/wall/rand drivers, the road bit for bit.  Linked in Node (`tools/netlink-test.mjs`,
60 ms latency, 25 ms jitter, 3% loss): about 28 packets a second each way, no frame dropped,
the frame's work ends by line 146, the other car's step on screen within 4 units of its true
step in 99% of frames (96% at 150 ms, 80 ms jitter, 10% loss).  Two pages through a local
lobby server in headless Chrome (`tools/web-link-test.sh`): all ok.

Not done: each player sees the other a packet's age late (both may see themselves ahead
side by side; fsub is the same); two consoles on a real cable are untested (the answering
console polls at the frame's pace and may miss bytes the caller clocks 1 ms apart).

Found on the way: since build P's lean, `.player` left its lean in `c`, so the first car at
or beyond the player's line was drawn as a dot on the horizon (1151 of 1500 frames in a solo
run); fixed.

## Colour: the hours (builds R-U)

The owner found COLOUR "a bit muted... can we make them more mute city-like".  COLOUR ON had
been each track's tint over the greys.  The way there: build R gave NEO CITY colours of its
own (three schemes to compare: blue, violet, amber); the owner liked all of them, so builds
S and T chose NEO CITY's by RIVALS; then the owner: "instead of toggling difficulty have
several different menu options color off, morning, afternoon, sunset, evening... every time
you hit start if you're in color it bumps the time of day by one... but you can reselect
from the main menu" (an old game they remember where the sun set as you played).

- **COLOUR** is OFF, MORNING, AFTERNOON, SUNSET or EVENING (`wColour` 0..4).  Start after a
  race moves it on an hour (morning, afternoon, sunset, evening, morning ...); the menu shows
  the hour it has got to and sets it back.  RIVALS has nothing to do with it.
- **Each track has its own colours for each hour** (`tools/gen_data.py` `SCHEMES`): the
  city's four shades (the grey's 31, 21, 10, 0: lit roofs, the second set's roofs and seams,
  walls, streets) and the sky's palettes (sky, silhouettes, buildings, stars; the glow under
  the skyline; the far city band), from the hour's sky (`SKIES`) unless the scheme has its
  own.  Water and fields take the hour's light (`LIGHT`); an underpass is the city at 35%.
- Kept from what the owner liked: NEO CITY afternoon is the old muted tint with its lit roofs
  yellow ("the original muted colors but with the yellow stripes"), sunset crimson, evening
  blue, morning emerald; OLD PORT sunset is amber ("the right most one for the old city"),
  evening violet.  BLUE DEEP, GOLD WIND and OLD PORT's morning and afternoon are mine, not
  yet judged.
- **Where it lives**: a track's four hours sit in its song's bank (banks 6-9 from $6000,
  `COLOUR_PAGES`): three scenery pages an hour (city or fields, underpass, water: what
  `SceneStep` fades between), then each hour's eight background palettes (`COLOUR_PALS`),
  3.3 KB a track.  Start picks the bank (`wSceneBank`: bank 3's grey pages with COLOUR OFF)
  and `ScenePage` the page.  The rivals' liveries are as they were (sprite palettes are
  their own); COLOUR OFF is byte for byte as before.

## The original Game Boy's build (`make dmg`)

The same game from the same source for the original Game Boy: `src/main.asm` assembled with
`-D DMG`, everything that differs under `IF DEF(DMG)`.  All four tracks (the cartridge is the
same 8 MB MBC5, which the original Game Boy runs), the four cars, seven rivals, the course
map, link play.  No COLOUR line in the menu.  A new picture every second frame: 30 a second.

What the machine does not have, and what was done about each:

| Game Boy Color | The original Game Boy | Here |
|---|---|---|
| double speed: 35,112 cycles a frame | 17,556 | a picture takes two frames; the car, the rivals and the race are stepped once for each frame gone by, so the game runs at the same speed |
| 512 background tiles (two banks) + 128 sprite | 384 in all | the ground's 338 tiles merged down to what is left (183 to 204 by track): `ground_merges` in `tools/gen_data.py` merges the two most alike, never changing a pixel of the road or its kerb; the sky and the course map take the 46 tiles after the sprites' at $8000 (LCDC bit 4 is set above the ground and clear on it) |
| 8 palettes, two colours of one reloaded on a line | one BGP | the same stripes: a line's palette is one byte of BGP, looked up from the same flag tables (`BuildPal`) |
| attribute maps | none | the sky's tiles are drawn in the shades their palettes had; the night sky dark grey |
| 8 sprite palettes | two | OBP0 the player, the patches, barriers and ramps (their tiles' colours 1 and 2 changed over), OBP1 every rival |

**The frame.**  `VBlankISR` counts frames (`hTicks`) and puts a finished picture up at the
first vertical blank two frames after the last went up; the main loop starts the next picture
then with `hSteps` = frames gone by (two; three after a late picture).  `Drive`, `RaceRules`,
`UpdateObjects` and `DriveSound` run once a step; the rivals are moved once a picture by as
many frames' pace as it had (`RIVAL_LOOP`, `wDsAcc`).  The song is played from the vertical
blank's interrupt (`PlaySong`: the ROM bank in is noted by `BANK_A` and put back), except at
the blank the main loop was waiting for, where it has video memory to write first.  Things
timed in frames read `hGameFrame` (the frames driven here, the pictures on the Color).

**The line interrupt was a quarter of the machine.**  A record is SCY, SCX, BGP, about 54
cycles with the interrupt's own, 80 lines, both frames of a picture.  So the ground's lines
from `D_SPLIT` down are set two at a time: the second line of a pair keeps the first's scroll,
which shows it the next row of the ground's picture, and the next row is the next wider road:
right for a road seen straight on, and out by the edge's slant otherwise.  Near the car that
is under a pixel (the edges are all but straight lines there); at the horizon a bend moves
the road several pixels a line, which eight single lines there would spare
(`make DMG_SPLIT=16`; the default, `8`, pairs every line and pays for the frame between,
below; `32` keeps 24 single).

A pair wants an interrupt every second line, which the screen cannot give; the timer can:
57 ticks of 4 cycles is two lines exactly.  It is started at the last sky line's interrupt
(LY=LYC comes at the top of a line, whatever the sprites on it), aimed at the HBlank two
lines on (`TIMER_FIRST`), and its interrupt is let through when the pairs begin; the picture
is the same for every `TIMER_FIRST` from 193 to 205 (binjgb), and 197 is used.  Every
interrupt runs the same few instructions (`LineBody`); records end at the end of a page, so
"the last record of this part" costs the interrupt nothing to find (`inc l` is zero), and what
comes next is there (`.special`: the sky, the ground, the pairs, the status bar's shades, the
timer off).  A buffer is the ends of two pages (`wLineA` and `wPairA`).

The scroll tables go with it (`finalize_tables`, DMG): no line is given the last row of the
road, the last road-less row, or the row that is all road, because the row after is not what
a pair's second line should show.

**The frame between two pictures.**  A press was seen two to four frames later (the Color:
one to two), and the road moved 30 times a second.  The game's two steps are made at a
picture's start, so by the frame between, where the car is one step on is known: the picture
on the screen is moved to it (`MidNote` in `src/drive.asm`, applied by `VBlankISR`).  A turn of
dT steps swings the ground about the car's line, 5.76 px a step at the horizon; a move of dA
across slides it in proportion to depth, 7/512 px a line a unit (both fitted to the reference
renderer): line d moves by g (d - 80) - cA d.  The interrupt subtracts that from the scroll of
every record of the buffer on the screen, adds it to the x of every sprite on the road (in
OAM itself, by a table of 20 entries; not the player's car or its shadow), and gives the sky
its scroll.  So steering is seen at every frame and a frame sooner; the road's coming toward
the car is still 30 a second.  Against the reference for the state one step on, a road line
is out by 0.56 px on average in place of 1.12 (the furthest twenty lines: 2.1 in place of
4.7; `tools/mid-dmg.py`).  It costs about 1,200 cycles, so it is left out when the last
picture ended past 132 of its 154 half lines (`MID_LOAD`; 124 linked, where the cable's work
made a picture late in `netlink-test`): about a quarter of the frames
between in the roughest runs.  The wheel also goes over in four steps there, not six
(`TURN_ACC0`, `TURN_ACC_STEP`).

Link play: the master timed the gap between bytes with the timer; here it reads DIV
(`hLinkDiv`).  `node tools/netlink-test.mjs build/dmg/fsub2.gb` passes as the Color's does.

**Only the lines that are shown (2026-12-10).**  With every line in a pair (`DMG_SPLIT=8`)
only the even lines' edges reach the screen, so `DrawChain` works out only those (`HALF`): a
step of its walk is two lines, with twice the slope and the same error term, which gives the
very numbers every second line of the one-line walk gave (the picture is bit for bit what it
was; `tools/ref.py` checks the even lines).  Rivals and things read an even line's edges.
The road's part of a picture went from 11.5k to 9.8k cycles; the heaviest picture in 15 runs
(five tracks; wall, rand, weave; 4,800 frames) is 32.9k of 35.1k, where BLUE DEEP's had gone
over (the owner: "the framedrop is not ideal").

Measured (binjgb as an original Game Boy; four tracks, drivers racer, weave, wall, rand, 2,400
frames each): every picture two frames in all 16 runs; the heaviest ends at 90 to 97% of its
two frames; spans and scroll records are the reference's, 0 differ
(`DMG=1 node tools/run.cjs ...`, `DMG=1 python3 tools/ref.py ...`).  An average picture is
26.8k cycles of work in 35.1k: road chains 11.3k, the interrupts 4.1k, driving (two steps)
3.2k, spans to scroll 1.9k, placing rivals 1.9k, moving them 1.4k
(`make ASFLAGS="-D PROF" dmg`, `node tools/phases-dmg.cjs 1500 wall`, `tools/prof-dmg.cjs`).
With `DMG_SPLIT=32`, 9% of pictures were late in the heaviest runs, and a late picture makes
the next one heavier (three steps), so they come in runs.

Not done: checked on the machine itself (the timer's aim and the sprite-heavy lines are
measured in an emulator); the ground's merged tiles are a little blotchier far off than the
Color's picture.
