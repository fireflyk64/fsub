# fsub for the NES

A port of fsub2 (the Game Boy Color game, `../fsub2`) to the Nintendo Entertainment System,
as close to the original as the machine allows.  **So far: the ground.**  `make` builds
`build/fsub.nes`, which plays 400 pictures of a recorded drive of the Color game (NEO CITY,
the driver that leans on the rail) at 30 a second; `tools/check.py` runs it in a
cycle-accurate emulator and compares every ground line with what the Game Boy shows: all
400 pictures are the same, pixel for pixel, inside the Game Boy's 160 columns.

    make                         # build/fsub.nes (needs cc65: CA65=, LD65=, or TOOLS=dir)
    python3 tools/check.py       # the picture against the Game Boy's, in Mesen
    python3 tools/sweep.py 176 196     # how much room the horizontal blank's writes have
    python3 tools/nesrun.py build/fsub.nes 300 shot.png

The tools want numpy and Pillow (`PY=../.venv/bin/python3`), and Mesen's libretro core
(`MESEN_CORE=`; built from github.com/SourMesen/Mesen, `make -C Libretro`).

## What the Color does on a line, and what the NES does instead

| Game Boy Color, in each HBlank | NES | Here |
|---|---|---|
| SCY: which row of the ground's picture the line shows | the second `$2005` write counts only at the top of the frame | the split X/Y scroll: `$2006`, `$2005`, `$2005`, `$2006`; the first two change only `t` and are made mid-line, the last two fall in the horizontal blank |
| SCX: where the row sits | fine x acts at once, the rest when `t` is copied | the same four writes |
| two colours of palette 0: the stripes | the palette cannot be written while the picture is drawn | the tiles 16 times over in CHR ROM, one copy for each pair of shades of the two kinds of building; a line picks its copy with one write (`$512B`, a 4 KB page) |
| 512 background tiles | 256 in a pattern table; the ground has 338 | the picture's 14 rows of tiles in two bands (202 and 139 tiles); the same write picks the band: bank = 16 x band + 4 x shade A + shade B.  128 KB of tiles |
| a line interrupt | none (a mapper's, at best) | one cycle-timed loop for the 80 lines, started by the MMC5's scanline interrupt |
| 160 columns | 256 | the background is switched on for the Game Boy's 160 columns only (`$2001`, twice a line): see below |

A record is four bytes a line (`tools/gen_nes.py`, `records`): the row, the x, the low byte
for `$2006` (`(row & $38) << 2 | x >> 3`), the bank.  The row is absolute (the Color's SCY is
relative to the line, the NES's is not), and the x is the Color's SCX less 48.

The picture is the Game Boy's own, tile for tile, in one nametable which the MMC5 shows in
all four places, so it wraps at 256 as the Game Boy's does and SCX means what it meant.
Nothing of the game's road data or of its spans-to-scroll tables has to change.

## The kernel (`src/main.s`, `Kernel`)

A pass is one scanline, 113 2/3 cycles (114, 114, 113, by a carry).  In it:

| dot (of 341), about | write | |
|---|---|---|
| ~45 | `$2001` | background on: the Game Boy's column 0 is at screen x 48 |
| | `$2006`, `$2005` | the next line's nametable and row, into `t` only |
| ~210 | `$2001` | background off |
| ~258 | `$2005` | x: fine x at once (the picture is off by now) |
| ~270 | `$2006` | `t` to `v`: the next line starts from it |
| ~312 | `$512B` | the next line's tiles, after this line's last fetch and before the next's first |

It takes 76 of the 113 2/3 cycles; the 38 left over are spent in `DELAY`s that fixed-time
work can take the place of (the spans-to-scroll pass of the next picture, a line at a time,
is the first candidate: it is a table lookup or two a line).

**Starting it on the right cycle.**  An interrupt is taken when the instruction it finds is
over, up to 6 cycles late.  So the MMC5's interrupt is asked for four lines above the ground,
and its handler asks for another on the next line and waits for that in two-cycle `nop`s:
the second is a cycle late at most.  From there a counted delay.

**Measured (Mesen), `tools/sweep.py`.**  The kernel started 0, 1, 2... cycles later, 40 frames
each: the picture is right, every line, for 15 starts in a row (180 to 194 cycles of delay;
186 is used), so the two writes that must fall in the horizontal blank, and the tiles' write,
have 6 cycles to spare before and 8 after.  The article's question, whether they fit: they do.

**The window's edges.**  A cycle is three dots, a line is not a whole number of cycles, and
the start is a cycle out at most, so the edge of the window falls on any of 6 columns: the
background comes on at x 41 to 46 and goes off after 208 to 213, never inside the Game Boy's
48 to 207.  The ragged strip either side shows the picture's own next columns.  If that is
not good enough: a column of black sprites either side (5 sprites, but one of the 8 a line
allows), or finding the start's last cycle (by a timed read of the MMC5's interrupt
flag: tried once, not working yet), which would leave 5.

## Why the MMC5

* the stripes and the band are one write of a 4 KB page (the MMC3 needs three writes for its
  two 2 KB pages, all in the same blank);
* its scanline interrupt does not depend on which pattern table the sprites use, and with
  8x16 sprites it keeps the sprites' tiles (8 KB, 512 of them) apart from the background's;
* 1 MB of program ROM, the most a board of the time had; the multiplier (8 x 8 in two
  writes) for the code that is `MulU8` on the Game Boy.

Nothing here needs more than a timed loop, so another mapper could be had for the price of the
bank write.

## What is not decided, or not done

* **The window.**  The game's 160 x 144 is shown one pixel for one in the middle of 256 x 240,
  because that keeps every number of the game what it is.  The road's pictures and the
  scroll tables are made for 160 columns (what is beyond them is whatever the row holds), so a
  wider view is a new set of road data and wider rows in the picture, not a switch.  Scaling
  the picture by 1.5 to fill the screen does not work with the Game Boy's wrap at 256 (the
  NES's is 512).  The 96 lines above and below are free for a taller sky and a bigger status
  bar.
* **30 pictures a second.**  The kernel takes 80 x 113 2/3 = 9,093 of a frame's 29,780 cycles
  whatever is done, and the vertical blank's work some more; the 6502 is about the original
  Game Boy's speed, whose build (`make dmg` in fsub2) is the model: a picture every second
  frame, the car and the rivals stepped once a frame.
* **The road's pictures.**  3.6 MB on the Color; 1 MB is all the MMC5 has.  To be measured
  with `fsub2/tools/check_road.py`: an entry every 32 units and 7.5 degrees (a quarter), or
  fewer headings near the cone's edge, against the edges' error.
* **Colour.**  The demo is the game's COLOUR OFF.  Four shades on a line is all the game
  ever shows, so the recoloured tiles are exact for it; the hours' tints need the palettes
  planned (13 colours in all, the nametable's attributes fixed).
* Everything else: the sky and its scroll, the status bar, sprites, the road's renderer in
  6502 (the chain walk), driving, rivals, sound, the menu.

## Files

| Path | What |
|---|---|
| `src/main.s` | the program: MMC5 set-up, the kernel, the demo's player |
| `tools/gen_nes.py` | the ground's tiles (16 recolourings of 2 bands), its nametable, the demo's records; from fsub2's own art and tables |
| `demo/drive.bin` | the demo: 400 line buffers of the Color game (`make RUN=dir demo` takes another run) |
| `tools/pack.py` | the cartridge file (iNES, mapper 5) |
| `tools/nesrun.py` | Mesen, headless, from Python |
| `tools/check.py`, `tools/sweep.py` | the picture against the Game Boy's; the room the writes have |
