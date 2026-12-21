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

## Battery-free single player

Run `make solo` (or `make SOLO`) here or `make -C nes solo` from the repository root. The result
is `nes/build/solo/fsub.nes`. It uses the same build tools as the default game
and generates its own road data. Plain `make` still builds the MMC5 game.

For a cartridge, use an NTSC MMC3 board (mapper 4) with vertical mirroring,
256 KiB PRG ROM, 64 KiB CHR ROM and **one 8 KiB volatile PRG RAM** at
`$6000–$7FFF`. The game clears that RAM on power-up. There is no battery,
save memory or RAM bank switching. The 16-byte NES 2.0 header is for the
ROM file only. For separate chips use the headerless images
`build/solo/prg.bin` and `build/solo/chr.bin`.

Race and Practice keep the five courses, four cars and up to seven rivals.
The road has a fixed width at each depth. The skyline stays still and all
courses share the same roadside tiles. The grass animation is omitted.
The rivals fly the car after the player's (the MMC5 cartridge has every hull).
The songs use the NES APU. When the engine is audible it takes the second
pulse channel. Select toggles the engine.

`src/solo.s` uses one MMC3 interrupt per video frame to start a timed loop.
The loop interpolates 17 projected road centres and writes horizontal scroll
on all 128 road scanlines. Three lines take 341 CPU cycles. The timing assumes
NTSC and no DMC sample playback. Fine scroll changes can disturb a few pixels
at the right edge. This build has been tested in Mesen only.

With Mesen's libretro core installed, run the following from `nes/` to check
the release ROM with controller input. Add `--expert` for the highest difficulty.

    for track in 0 1 2 3 4; do
        python3 tools/check_solo.py --track "$track" --frames 3600 || exit 1
    done

The check verifies the cartridge header, track selection, motion, a new
picture every two video frames after warm-up, and return to the menu.

## The MMC5 picture

The Game Boy's screen scaled by 1.6 is 256 x 230: the NES's.  So the view is the same view,
the road the same road.

* **The ground** is the Game Boy's picture continued (`tools/nesground.py`): a fan of lanes
  from a vanishing point, one row for each depth; a bigger window on it is more rows (240)
  and more width (512: the console's two nametables side by side; the MMC5 puts its own RAM
  under them as a third, for the sky, the course map, the bar).
* **Solo ground** has 64 scroll records of two scanlines each, all the way to the car.
  The MMC5 line interrupt selects the picture row and tile bank, and computes the low
  address byte from X and Y while waiting for horizontal blank. The handler runs in
  internal RAM. At buffer swap, SetFront patches absolute indexed reads to point at
  the new buffer. Keeping those reads on the same page makes the timing predictable.
* **The stripes** (the city flowing past) are the tiles themselves in other shades: each
  band of the picture's tile rows (256 tiles at most) is in the cartridge once for each pair
  of shades its two kinds of building can have, and a line's `$512B` picks band and pair.
* **The solo road** (`tools/nesroad.py`, `src/road.s`): pictures every 64 units along the lap and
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
  the game draws by shape (`PutShape`). The 24-pixel cars use a fixed checkerboard
  on the glass. Alternating body and shade pixels gives the two-colour
  liveries tinted windows without extra sprites, palette entries or flicker.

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

Beyond the Game Boy's four voices (`src/music.s`, the NES's arrangement): the songs' Hat,
Snare and Kick are NES drums, the noise by a table a frame and the kick a short sweep down
the triangle (on the Game Boy the hat and the snare were silent: the noise's first bit came
out after the note had ended); where the bass is on the MMC5's pulse, the triangle plays it
an octave down; where the bass is on the triangle, the MMC5's pulse echoes the lead three
rows late at half the volume.  `make solo` has the drums.  The driver takes 620 to 750
cycles a frame on average: the envelopes count down inline, the engine's timer is worked out
only when its pitch changes, the echo's delay only when the tempo does (register writes the
same as before, frame for frame: checked on all five songs with the engine's pitch moving).

The rivals fly hulls of their own at every size (fsub2's builds W and X, on the Color): the
fastest an ARROW, the next a COMET, then a HORNET, then a BISON, the other three the hulls
that are not the player's (`HullGrid`, as fsub2's build AD).  On the MMC5
every hull's sprites are in a second sprite page (`build/hulls.chr`, the tiles with an odd
number); `make solo` has room for one other hull: its rivals all fly the car after the
player's.  Past the flag the player's car keeps its own hull at every size.

fsub2's build AA (2026-12-20) is here too, number for number: the jump drawn 12/7 as high
with a bounce of 3/8 of the speed down, the wheel in the air turning the path twice as fast
(`AirPath`), the engine's note climbing with half the speed and not a quarter (`ENGINE_TOP`
its ceiling), and OLD PORT's gap taken from anywhere across the road (`GAP_WIDE`).  That
pad is three ramps: the middle one no wider than 32 px and a 12 px one either side (`GAP_SIDE`
across; `ObjSidePut`, in the fixed bank, as the game's is full), which is the eight sprites
a scanline has.  On the rail, and for a moment after a knock that hurt, the player's car is
drawn every other picture in another palette (`rvFlash`: the red livery's; the patches' with
COLOUR OFF; the white one for a split screen's second player, who is red).

The player's car has its hull's livery here too (`HeroLivery`, `src/rivals.s`: the ARROW
red, the COMET green, drawn with the rival's shapes of that hull; not with COLOUR OFF, on a
split screen or in `make solo`), and the COMET is the owner's hover car
(`fsub2/tools/hover_car.py`).  That car is mostly shade, which a rival's livery has as
black: here all of its shade alternates with the body, and its far sizes are the body's
colour (`tools/gen_sprites.py`; the user: "needs to be lightened a bit on NES").  The green
is the palette's that the energy cells and the recharge patch share, so it is not the
olive asked for.

The engine's note is not the Game Boys' (the user, 2026-12-21, of the two heard side by
side: the old note "into the gameboys" and this one "into the NES"; `tools/check_game.py`
leaves `wRev` out, and `tools/check_music.py car`'s comparison of the note no longer
holds).  It is fsub2's build AB's, after SNES F-Zero's (`fsub2/README.md` "The engine's
note"): a note in units of 10.8 Hz that is the speed in a straight line, a rev on the gas, a
low loud kick as the gas goes on (`DriveSound`), and a roughness put on every frame by the
music driver, which looks the timer up in a table (`EngTL`, `EngTH`, `EngRough`:
`tools/gen_music.py`).  `tools/check_music.py car` has the new note's comparison, but its
test step did not run when tried ("the NES did not make the step"): not looked into.

## Two players: the split screen

Select MODE SPLIT and connect a controller to each port. Port 1 drives the
top view and starts on the left. Port 2 drives the bottom view and starts on
the right. Each driver sees their own car in white and the other in orange.
RIVALS NONE gives a head-to-head race. Other levels add two AI cars, one red
and one blue. They start 128 units ahead so all four cars fit the NES limit
of eight sprites per scanline on the grid. Cars can still overlap during play.

The NES 2.0 header specifies the MMC5 ETROM memory layout. Byte 10 is
`$77`, encoding 8 KiB each of battery-backed PRG-NVRAM (player 1, bank 0)
and volatile PRG-RAM (player 2, bank 4). Each bank holds that player's
physics, rivals, HUD and projected road edges. The game initializes both
at race start. The battery does not provide a race resume feature.

Register `$5113` selects the active bank at `$6000–$7FFF`. After both players
step, SplitSync uses `$5114` to map the other bank at `$8000–$9FFF`
and reads the other driver and their AI directly.
It converts their positions to distances relative to this driver, including
lap differences. Both views draw every picture. Each has eight scanlines of
sky and 96 of ground, with one status bar between them. Each view uses
32 scroll records of three scanlines each.

`tools/strips.py` projects both edges at 32-unit intervals along the course, facing
along the track. It splits each view into four ranges of depths so different turns
can share identical foreground data. The five courses share ten 8 KB banks. Each
track keeps its four pointer tables in unused space in its existing bank.

`src/strips.s` uses the MMC5 multiplier to interpolate the edges as the car advances.
It moves both edges by the same amount at each depth for the driver's steering and
lateral position. This approximates a camera rotation. Large heading changes can
give a different width or visibility at tight bends, particularly at the horizon.
Edge jumps of 128 pixels or more are held until the next sample. Sprites use the
same spans as the displayed road. Split views estimate sprite depth from distance
along the track, so sprites may shift in depth on tight bends. They omit the
solo rival lean calculation. The race simulation still advances every frame.

In both modes the CPU can start projecting the next road while a completed
picture waits for vblank. Only the edge arrays are written early. The visible
scroll records and sprite buffers stay separate. A solo view shares the road
depth calculations between cars and objects. Each player caches HUD values
so unchanged digits and bars need no new writes.
The energy cells and the course map's dots are written by unrolled copies, one for each
sprite buffer, in the fixed bank; a split view reads its four strips' directory entries
once (STRIP_DIR) instead of walking a pointer for each.

Finalize leaves out the lines a gap in the road covers (the gap's own pass
writes them). The edge walk's slope takes a short path when the edge moves
under 256 half pixels. A split view's strips mark an edge that does not
move between samples in its high byte, and the directory marks strips whose
nearest 8, 14 or 20 lines are exactly the opening straight's: those lines
are the camera's term plus a constant.

### The time a picture has

Two NTSC frames are 59,561 CPU cycles. The MMC5's line interrupt comes at
the start of a scanline and the scroll has to be written in that line's
horizontal blank, 84 cycles later, so each of the 67 interrupts a frame
costs about 118 cycles whatever it does: a third of the processor while
the ground is on the screen. With the vertical blank's work the main
program has about 41,000 cycles for a picture. A two-player picture (two
steps of both games, both roads, both views' records and sprites) takes
37,000 on average and 45,000 to 48,000 through a bend with cars in sight.
A picture that is not ready stands a third frame and the games take a
third step.

Measured in Mesen at stock speed, 3,600 frames a course, steered, two
rivals (`tools/bench_scroll.py`): pictures that stood three frames

    course       one player   two players
    NEO CITY          0            0
    BLUE DEEP         1            3
    GOLD WIND         0            1
    OLD PORT          0            2
    RING ROAD        10            4

of 1,800 each. `make solo`'s MMC3 game: none on any course.

## Stock NTSC timing experiment

`make burst` builds `build/burst/fsub.nes`. In solo play the MMC5 synchronizes
three short sections starting at ground records 40, 43 and 46. Each section
interpolates X on two intervening scanlines and returns to normal interrupts
at the third record. This adds six scroll writes per picture. Each timed
pair occupies 227 CPU cycles, including time otherwise available to the game.
The default build leaves this experiment off. Both builds run at stock speed.

## In the browser

`web/index.html` plays the MMC5 game in a page (https://fireflyk64.github.io/fsub/nes/):
one player, or two with MODE SPLIT. The MMC3 one plays only at `?cart=solo`: its switch at
the top was taken off on 2026-12-17 (the user: "remove the button for now"), as its road
breaks up whenever the car is not along it. The console is Mesen's libretro core, unchanged, compiled to WebAssembly
(`web/mesen.js`, `web/mesen.wasm`) with a small front end, `tools/mesenweb/front.cpp`.
Its pictures are the same bytes as the native core's (`tools/mesenweb/same.py`).

The keys are the Game Boy page's. Player 1 has the arrows: in a race ↑ (or Space, X) is the
gas, ↓ (or Z) the brake, Enter the boost, left Shift Select, Enter + left Shift the menu.
Player 2 has W A S D, with Tab the boost and Q Select. In the menu and after a race, Enter
(Tab) is Start. The page changes a key's meaning by where the game is (`inMenu`, and each
player's `wState`: player 1's in the MMC5's battery chip, banks 0-3; player 2's in its other
chip, banks 4-7). The first gamepad is player 1's and the second player 2's. A touch screen
gets a steering pad and GAS, BRAKE and BOOST buttons. The picture is CRT by default where the
browser has WebGL 2: Mesen's composite NTSC filter drawn on an 80s tube by a shader in the
page (curved glass, a beam for each of the 240 lines, an aperture grille and slot mask, glow,
convergence, hum bar, noise). SKIN (or L) cycles CRT, TV (the same filter, flat, the pixels
8:7) and sharp pixels, remembered in the browser. page-test runs its speed checks on the TV
picture when Chrome's WebGL is software (SwiftShader, as headless).

    tools/mesenweb/build.sh          # web/mesen.js + .wasm (Emscripten; Mesen at e118095)
    python3 tools/mesenweb/same.py   # the page's emulator against native Mesen, both ROMs
    tools/mesenweb/page-test.sh      # the page in headless Chrome (playwright)
    ./deploy-web.sh                  # make, make solo, publish to the Pages repo's fsub/nes/

## Checks

    python3 tools/check_game.py --tracks 0,4 -j 3   # the game against the Game Boy's
    python3 tools/check.py build/fsub.nes 150 0     # the road: 150 car states on track 0,
                                                     # every span, record and pixel
    python3 tools/check_split.py build/fsub.nes 900 0   # a two-player race: both views
    python3 tools/check_duel.py build/fsub.nes --first 1
    python3 tools/check_duel.py build/fsub.nes --first 2 --level 0
    python3 tools/check_grass.py build/fsub.nes 3000    # GOLD WIND's wind
    python3 tools/check_road.py 0 400               # the road pictures against geometry
    python3 tools/prof.py build/fsub.nes 1200 0     # time to spare, pictures late
    python3 tools/profrace.py build/fsub.nes 4 3    # a race's pictures by routine (sim.py)
    tools/sweep.sh                                   # the line interrupt's room

The tools want Mesen's libretro core (`MESEN_CORE=`; github.com/SourMesen/Mesen,
`make -C Libretro`), one per process; `py65` for `sim.py`; `node` and binjgb for the Game
Boy side of the checks (`tools/gbtrace.cjs`).

For steered runs with stock Mesen timing, count buffer swaps over 1,200 frames
after a 150-frame warm-up. The split reference checks records against the strip
algorithm and pixels outside sprite bounds against the tile map. It skips pixel
comparisons during palette changes and on moving grass.

    python3 tools/bench_scroll.py build/fsub.nes --track 4
    python3 tools/bench_scroll.py build/fsub.nes --track 4 --split
    python3 tools/bench_scroll.py build/fsub.nes --track 2 --split --driver stagger
    python3 tools/bench_scroll.py build/burst/fsub.nes --track 4

Mesen libretro exposes only battery-backed cartridge RAM. Split tests that
read both banks directly (including automatic steering) use an in-memory
legacy header to expose Mesen's 64 KiB MMC5 RAM layout. The ROM on disk
stays unchanged. Use `--split --driver gas` to benchmark the NES 2.0
header directly without inspecting the second player's memory.

The benchmark counts NTSC frames per presented picture. Two frames meet the
30 Hz target and three mean a missed deadline. Check the histogram even when
the average rounds to 30. The default driver steers toward separate lanes.
`--driver stagger` delays the second player and `--driver gas` holds B without
steering. Use `--level 0` for a race without AI.

## Not done

* A run on the real console (everything is measured in Mesen, which is cycle-accurate).
* The places painted on the road at the finish, the tunnel short cut, signs: as fsub2.
* A split screen has no frame-between slide.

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
| `web/`, `tools/mesenweb/`, `deploy-web.sh` | the page: Mesen in WebAssembly, its front end, build, checks, publishing |
