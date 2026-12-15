# fsub for the NES

A port of fsub2 (the Game Boy Color game, `../fsub2`) to the Nintendo Entertainment System,
on the MMC5 mapper, as close to the original as the machine allows.  The whole game: the
menu, the five tracks, the four cars, seven rivals, everything on the road (dirt, recharge,
boost pads, jump pads, barriers, OLD PORT's and RING ROAD's gaps), BLUE DEEP's ice, GOLD
WIND's crosswind and grass in the wind, the race's rules, the status bar and course map,
the five songs, the engine note and effects, COLOUR's four hours of the day; and, new on
the NES, two players on a split screen.

The model is the **original Game Boy's build** of fsub2 (`make dmg` there): a new picture
every second frame, 30 a second, the game stepped once for every frame gone by, so it runs
at the same speed whatever the picture costs.

    make PY=python3              # build/fsub.nes (needs cc65: CA65=, LD65=, or TOOLS=dir;
                                 # a python3 with numpy, Pillow; the first build draws the
                                 # road pictures, about a minute)

Controls: B the gas, A or Down the brake, Left and Right steer, Up a boost, Select the
engine note, Select and Start together the menu.  In the menu Up and Down pick a line, Left
and Right change it, Start races.  MODE SPLIT: two players, a controller each.

## The picture

The Game Boy's screen scaled by 1.6 is 256 x 230: the NES's.  So the view is the same view,
the road the same road.

* **The ground** is the Game Boy's picture continued (`tools/nesground.py`): a fan of lanes
  from a vanishing point, one row for each depth; a bigger window on it is more rows (240)
  and more width (512: the console's two nametables side by side; the MMC5 puts its own RAM
  under them as a third, for the sky, the course map, the bar).
* **A ground line is a pair of scanlines** (64 lines); from line 34 down a line of four
  (QUAD_FROM: the edges near the car are all but straight).  The scroll is set by the MMC5's
  line interrupt (`Irq` in `src/main.s`): `$2006` and `$2005` (the row) at once, the tile
  page (`$512B`), `$2005` (x) and `$2006` in the line's horizontal blank.  The scanlines after
  a line's first show the picture's next rows: the next wider road.  In Mesen the picture is
  right for writes 0 to 6 cycles later than the earliest (`tools/sweep.sh`).
* **The stripes** (the city flowing past) are the tiles themselves in other shades: each
  band of the picture's tile rows (256 tiles at most) is in the cartridge once for each pair
  of shades its two kinds of building can have, and a line's `$512B` picks band and pair.
* **The road** (`tools/nesroad.py`, `src/road.s`): pictures every 64 units along the lap and
  every 11.25 degrees of heading (the Color's are 16 units and 3.75: its cartridge is 8 MB,
  this one 1 MB), 608 KB for the five tracks.  The bigger gap between a stored picture and
  the car is closed by three exact maps of the ground plane (forward, sideways, a turn),
  with the MMC5's multiplier.  An edge is within 1 px of exact 85% of the time, 2 px 95%
  (`tools/check_road.py`; a pixel here is 0.63 of the Game Boy's).
* **The gap** in the road: the third nametable holds the ground's first 18 tile rows again
  with no road (the city of each side moved in to the middle, as the Game Boy's GapRows), and
  the gap's lines show them, slid to where the road's middle would be.
* **Colour**: each track's four hours, from the Color's schemes, in the NES's colours
  (`tools/gen_screen.py`); the road shares its palette entry with the second set of
  buildings' shade, so it stays grey.  The scenery by chunk fades its two colours over four
  seconds; the energy cells are sprites, so that they can be green, amber, red.
* **The frame between two pictures** (`src/mid.s`, the original Game Boy's MidNote): the
  picture on the screen is slid and turned by the car's first step of the next, so steering
  shows every frame: the sky always, the ground and the road's sprites when the last picture
  left room (it costs some 5,400 cycles).
* **Sprites** (`tools/gen_sprites.py`): fsub2's art at one and a half times the size, 8x16;
  the game draws by shape (`PutShape`).

## The game

`src/drive.s` (the car), `rivals.s`, `objects.s` (what lies on the road, the jump), `hud.s`
(the race's rules), `sound.s` and `music.s` are fsub2's `drive.asm`, `rivals.asm`,
`objects.asm`, `hud.asm`, `sound.asm` and hUGEDriver ported to the 6502, each checked
against the Game Boy's build run in an emulator, step by step and variable by variable,
before they were put together; and the whole game is checked against it the same way
(`tools/check_game.py`: the NES and the original Game Boy's build from the same keys, every
game variable after every picture; some 2,100 runs over every track, car, level and mode,
races to the flag and past it, energy run out, the gaps: 0 differences).  Where the Game
Boy's numbers are its screen's (where a car is drawn, the course map), they are this
screen's.  `PORTING.md` is how the pieces fit.

The songs: the Game Boy's two pulses on the NES's, its wave channel on the triangle or an
MMC5 pulse (chosen per song by the wave's harmonics), its noise on the noise channel; the
engine note on the MMC5's other pulse, so the song keeps all its voices.

## Two players: the split screen

MODE SPLIT (where the Game Boy's menu has LINK) is two players on one console, the screen
split across: 8 scanlines of far city band and 96 of ground for each, one status bar between
them, each player's half.  Each player's game is the one-player game in a bank of its own of
the work RAM (the MMC5's two 8 KB chips: one write switches player), and, as on the Game
Boy's link cable, each sees the other player and the other's rival as remote rival records
(`src/split.s` SplitSync, after LinkApply).  So four race: the two players and a rival each
(RIVALS NONE: the two alone).  A view is 22 records: three scanlines for each of the far 24
lines, six for each four of the rest, 1.5 scanlines a line all down.

Two frames a picture when there is time, three when not: about 29 pictures a second on
tracks 0 and 3, 27 on track 4 (two drivers on autopilot).  A view is moved on from its last
picture (`SplitOld`): slid and turned by that car's move since (the frame-between's sums,
`SlideParams`), its stripes (the city going by) for where the car is now, its cars and what
lies on the road placed afresh and slid at their foot.  A view drawn in full takes two
pictures, the two views in turn: in the first, after it is moved on, the road's numbers and
its left edge (`SplitLeft`: RenderSetup, ChainLeft; the numbers kept); in the second, its
right edge (`SplitRight`), its shapes, both edges slid by the car's move since the first
(`SlideSpans`) and its records made from them.  So each view's bends are worked out afresh
about 7.5 times a second, slid in between.  The first half is begun only if it fits the
time left (the clock is the line interrupt's place, `Clock`; the time it took last time),
or after five pictures moved on.

Known: where the road covers a near line edge to edge (`FULL_ROW`), that line's six
scanlines run two rows past the ground picture's four rows of road.

## Checks

    python3 tools/check_game.py --tracks 0,4 -j 3   # the game against the Game Boy's
    python3 tools/check.py build/fsub.nes 150 0     # the road: 150 car states on track 0,
                                                     # every span, record and pixel
    python3 tools/check_split.py build/fsub.nes 900 0   # a two-player race: both views
    python3 tools/check_grass.py build/fsub.nes 3000    # GOLD WIND's wind
    python3 tools/check_road.py 0 400               # the road pictures against geometry
    python3 tools/prof.py build/fsub.nes 1200 0     # time to spare, pictures late
    python3 tools/profrace.py build/fsub.nes 4 3    # a race's pictures by routine (sim.py)
    tools/sweep.sh                                   # the line interrupt's room

The tools want Mesen's libretro core (`MESEN_CORE=`; github.com/SourMesen/Mesen,
`make -C Libretro`), one per process; `py65` for `sim.py`; `node` and binjgb for the Game
Boy side of the checks (`tools/gbtrace.cjs`).

Measured (Mesen, `tools/prof.py`: 1,800 frames, the gas held, ROOKIE rivals): every picture
in its two frames on four tracks (5,800 to 8,200 cycles to spare on average), 12 of 890 a
frame late on RING ROAD (its Serpent, where the road shows in several pieces).  With a
steering autopilot the race goes differently from build to build (a picture a frame late at
another moment changes the pilot's next press), and the late ones are 0 to 41 in 900.

## Not done

* A run on the real console (everything is measured in Mesen, which is cycle-accurate).
* The places painted on the road at the finish, the tunnel short cut, signs: as fsub2.
* A split screen at 30 pictures a second: a picture costs some 49,000 cycles on average
  (54,000 at most) of the 45,000 two frames leave.

## Files

| Path | What |
|---|---|
| `src/main.s` | reset, the vertical blank, the line interrupt, the main loop, a race's start |
| `src/road.s` | the road's renderer and the spans-to-scroll passes |
| `src/drive.s` `rivals.s` `objects.s` `hud.s` `sound.s` `music.s` | the game |
| `src/bar.s` `scene.s` `grass.s` `mid.s` `sprites.s` `menu.s` | the bar and course map; the ground's colours; the wind; the frame between; sprites; the menu |
| `src/split.s` | two players |
| `tools/gen_*.py`, `nes*.py`, `pack.py` | the cartridge's data and the references |
| `tools/check*.py`, `prof*.py`, `sim.py`, `nesrun.py`, `gbtrace.*` | the checks and measures |
