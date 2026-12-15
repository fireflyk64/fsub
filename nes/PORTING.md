# Porting fsub2's game logic to the NES: how the pieces fit

The NES game is a port of the Game Boy game in `../fsub2` (read its `README.md` first: it is
the specification).  The model is the **original Game Boy's build** of fsub2 (`make dmg`:
everything under `IF DEF(DMG)` in `fsub2/src/*.asm`): a new picture every second frame (30 a
second), the game's logic stepped once for every frame gone by.  Where the source has
`IF DEF(DMG) ... ELSE ... ENDC`, the NES follows the DMG side unless the machine forbids it.

The aim is the same game, number for number: the same state from the same keys.  The logic is
checked against the Game Boy's own, run in an emulator (below).

## The tree

    nes/src/main.s      reset, vertical blank, line interrupt, the main loop (fixed bank, $E000)
    nes/src/road.s      the road's renderer (fixed bank)
    nes/src/drive.s rivals.s objects.s hud.s sound.s menu.s
                        the game, a file for each of fsub2's (segment "GAME": three 8 KB banks
                        mapped at $8000-$DFFF whenever game code runs; `MapGame` maps them)
    nes/tools/          generators and test tools (Python 3 with numpy, Pillow; node for gbtrace)

Build: `make -C nes PY=~/dev/fsub/.venv/bin/python3` (cc65 is in `~/dev/nes-tools/cc65/bin`).
The first build draws the road pictures (a minute); to skip that in a new worktree copy
`~/dev/fsub-nes/nes/build/road*` into your `nes/build/` first.  `main.s` includes the other
files, so it is one translation unit: every label is global, no import or export.

## The machine, and the rules that follow

* **ca65.**  Zero page is short: about 100 bytes are free in all.  A module's variables go
  in `.segment "WBSS"` (work RAM at $6200, 7 KB); zero page only for pointers and the few
  bytes a hot loop needs (say what you took in your report).  Keep the Game Boy's names
  (`wSpeed`, `hRailA`): a `w` or `h` name here is that variable there, same size, same
  meaning, so the checks can compare by name.
* **The line interrupt** (`Irq` in `main.s`) sets the scroll of every pair of ground
  scanlines, 66 times a frame, and its writes must land in a horizontal blank: the main
  program must NEVER disable interrupts (`sei`, or `php`/`sei` sections) while the screen is
  on.  Do not touch `$2000-$2007` or `$4014` from game code (the vertical blank does all
  writes to the screen).
* **The MMC5's multiplier** (`MMC5_MULA`, `MMC5_MULB`: write the two numbers, read the 16-bit
  product low byte at `MMC5_MULA`, high at `MMC5_MULB`; 8 x 8 unsigned, about 16 cycles) is for
  the main program only (an interrupt in the middle would spoil it, so interrupts never use
  it).  It replaces the Game Boy's `MulU8` and its square tables.
* **Banks.**  Game code may read its own three banks and RAM.  The track's tables by chunk
  are in RAM (`wCurve3`, `wPaceTab`, `wThings`, `wWind`, `wScenery`, as on the Game Boy).
  Tables of your own go in your module, in the GAME segment (generate them with a script in
  `nes/tools/` that writes an include file into `nes/build/`, and add its rule to the
  `Makefile`; do not edit `tools/gen_nes.py`).
* **Speed.**  A picture's two frames leave the game about 17,000 CPU cycles after the road
  (measure: `python3 tools/prof.py build/fsub.nes 1200 TRACK PAD`), and the whole game has to
  fit: write straight 6502, table lookups over arithmetic, no generic 16-bit helper calls in
  loops.  Report what your module costs.

## The frame

`Main` (in `main.s`): wait for the last picture to go up; `ReadKeys` (`hKeys`, `hNewKeys`:
the Game Boy's bits, `PADF_*` in `defs.inc`); `GameSteps`: `hSteps` times { `Drive`,
`RaceRules`, `MoveRivals`, `UpdateObjects`, `DriveSound` }; then the picture: `RenderRoad`
(the road's two edges on every line), the sprites, `Finalize`.  `hFrame` counts pictures,
`hDriven` steps, `hStepsN` is the number of steps this picture had.

## The picture's numbers (for anything drawn, or read off the road)

* The screen is 256 x 240.  The Game Boy's x times 1.6 is the NES's x: a point u across the
  road and z ahead of the camera is at x = 128 + 256 u / z.
* A ground line is a pair of scanlines.  Line d (6..69: `D_TOP`..`D_END`-1) shows depth
  z = 13312 / d, and its first scanline is `GROUND_Y + 2 * (d - D_TOP)` (`GROUND_Y` = 88).
  The Game Boy's ground line is 1.25 of this one (its 8..87 are these 6..69; its car's line 80
  is 64 here: `CAR_D`), so a table by Game Boy line is made again with H = 13312 for 16640,
  52 for 104 (x = 128 + u d / 52) and 256-wide numbers for 160-wide ones.
* The road's edges this picture: `spanLL`/`spanLH` (left) and `spanRL`/`spanRH` (one past
  the right), indexed by d - `D_TOP` (0..63); the value is x + 768, so an edge is on the
  screen when its high byte is 3.  No road on a line: left $FFFF, right 0.
* The car's state is the Game Boy's own, in its units: `wS` (3 bytes, 16.8), `wA` (8.8
  signed), `wTheta` (3 bytes, 8.16 signed).

## Sprites

Game code does not write the sprite memory.  It calls `PutShape` (fixed bank) for each thing:

    shX (2 bytes, signed)   the screen x of the shape's middle (may be off the screen)
    shY                     the scanline of the shape's bottom row of pixels
    shPal                   0 the player's (white, grey, black), 1..3 the rivals' liveries
                            (3 is also the patches': dirt, light, black)
    shLean                  0, or 1 / 2: its left / right half a scanline pair lower
    A = the shape           SH_* (below)
    -> carry set if it did not fit (64 sprites, 8 on a scanline is the machine's limit)

Shapes (their pictures are made from fsub2's art at 1.5 times the size; the list grows as
the port needs): `SH_HERO` + the car (0..3): 24 x 24; `SH_RIV24`, `SH_RIV18`, `SH_RIV12`,
`SH_RIV6`: a rival at the sizes the Game Boy has as 16, 12, 8 and 4; `SH_SHADOW`;
`SH_DIRT`, `SH_HEAL`, `SH_JUMP`, `SH_PAD` + 0..2: one 8-wide piece of a patch, 12, 18, 24
scanlines deep (the Game Boy's 8, 12, 16 lines); `SH_BAR` + 0..4 and `SH_RAMP` + 0..4: a
barrier and a jump pad at 48, 36, 24, 12 and 6 wide; `SH_WRECK` + 0..7; `SH_MARK`.
A scanline shows 8 sprites: the car is 3 wide, so a row of patch pieces is 4 at most.

## Checking against the Game Boy

`node tools/gbtrace.cjs FRAMES SCRIPT OUT.trace` runs the Game Boy's build headless with a
scripted driver (`auto`, `weave`, `wall`, `rand`, or keys over frames; `TRACK=`, `CAR=`,
`LEVEL=`, `MODE=` the menu's lines) and writes all its RAM after every frame.
`tools/gbtrace.py` reads it: `Trace(path).get(frame, "wSpeed", 2)`, and `.pictures()`: for
each picture the keys its steps saw and how many steps it had.

The ROM has a test mode for the logic: write `tMode` = 2, then for each picture `tKeys`,
`tNew`, `tSteps` and `tReq` = 1; it makes that many steps and counts `tDone` up, drawing
nothing.  `tMode` = 3 is play itself (the status bar, the course map, the steps, the picture
with its sprites, the sky, the scenery, the ice) with the pad's keys and the frames gone by
put in the same way (`tools/check_game.py`).  `tools/nesrun.py` runs the ROM in Mesen from Python: `nes.labels(path)`,
`nes.poke(name, *bytes)`, `nes.peek(name, n)`, `nes.run(frames)`, `nes.pad`, `nes.frame`
(the picture), `nes.save(png)`.  (Variables in work RAM at $6000 are not in `nes.ram`, the
console's own 2 KB: `nesrun.py` gives `nes.wram` for them, and `peek`/`poke` pick by address.)

The whole game is checked by `tools/check_game.py`: the Game Boy's build and the ROM in test
mode 3 from the same keys and steps, every variable the two have by name compared after
every picture (what is left out, and why, is in its EXCLUDE; `--list` prints it).  A module's
own check is a script `tools/check_<module>.py` that drives both from the same keys and
compares your module's variables after every picture, by name.  What the Game Boy gets from
its hardware (a random number from the timer) is put in from the trace.  Zero differences
over a few thousand frames on more than one track and driver is the bar; say exactly what
was left out of the comparison and why.
