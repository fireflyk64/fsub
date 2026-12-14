# fsub for the NES

A port of fsub2 (the Game Boy Color game, `../fsub2`) to the Nintendo Entertainment System
(MMC5), as close to the original as the machine allows.  **In progress.**  What is in so far:
the road, drawn by the console itself from road pictures made for it, across the whole
256-pixel screen, checked bit for bit against a reference (`tools/check.py`: 750 car states
over the five tracks, every span, every scroll record and every pixel of the ground).

    make PY=python3              # build/fsub.nes (needs cc65: CA65=, LD65=, or TOOLS=dir;
                                 # a python3 with numpy and Pillow; the first build draws the
                                 # road pictures, about a minute)
    python3 tools/check.py build/fsub.nes 150 0     # 150 random car states on track 0
    tools/sweep.sh               # the room the line interrupt's writes have
    python3 tools/check_road.py 0 400               # the road pictures against exact geometry

The tools want Mesen's libretro core (`MESEN_CORE=`; github.com/SourMesen/Mesen,
`make -C Libretro`).

## The picture

The Game Boy's screen scaled by 1.6 is 256 x 230: the NES's.  So the view is the same view.

* **The ground** is the Game Boy's picture continued (`tools/nesground.py`): it is a fan of
  lanes from a vanishing point, one row for each depth, and a bigger window on the same fan
  is the same fan with more rows (238) and more width (512: the console's two nametables side
  by side, which the MMC5 allows by putting its own RAM under them as the third).
* **A ground line is a pair of scanlines** (64 pairs, 128 scanlines).  The scroll is set
  every second scanline; the second shows the next row of the picture, which is the next
  wider road, as on the original Game Boy's build.
* **The scroll** is set by the MMC5's line interrupt (`Irq` in `src/main.s`): it comes at
  the start of a scanline; `$2006` and `$2005` (the row) are written at once, and the bank of
  tiles (`$512B`), `$2005` (x) and `$2006` in that line's horizontal blank.  In Mesen the
  picture is right for nine starts of those writes a cycle apart; the middle is used.
* **The stripes** (the city flowing past) are the tiles themselves in other shades: each
  band of the picture's tile rows (256 tiles at most) is in the cartridge once for each pair
  of shades its two kinds of building can have, and a line's `$512B` picks band and pair.
  131 pages of 4 KB for the three grounds (city, moon, grass).

## The road

The Color's cartridge is 8 MB and its road pictures 4.9 MB; the MMC5 has 1 MB of program.
So the pictures are on a coarser grid: every 64 units along the lap (16 on the Game Boy) and
every 11.25 degrees of heading (3.75), 608 KB for the five tracks.  What stands between a
stored picture and the frame's view is larger, so the three moves are exact maps of the
ground plane made in the picture's own frame (`tools/nesroad.py`): forward (a table for the
line, a multiply for x), sideways (two multiplies), a turn about the camera (tables by x).
The MMC5's multiplier does the multiplies.  Against exact geometry on random car states an
edge is 0.6 to 0.9 pixels out on average on the nearer three quarters of the lines (a pixel
here is 0.63 of the Game Boy's), as the Game Boy's is.

## Files

| Path | What |
|---|---|
| `src/main.s` | the frame: reset, the vertical blank, the line interrupt, the main loop |
| `src/road.s` | the road's renderer and the spans-to-scroll pass |
| `tools/nesroad.py` | the road's numbers, tables and the reference renderer, integer for integer |
| `tools/nesroadgen.py`, `tools/gen_road.py` | the road pictures: exact spans, fitting, packing |
| `tools/nesground.py`, `tools/nesfin.py` | the ground's picture, its tiles and bands, the scroll tables and the reference for them |
| `tools/gen_nes.py`, `tools/pack.py` | the cartridge's data banks and tile pages; the cartridge file |
| `tools/nesrun.py`, `tools/check.py`, `tools/sweep.sh` | Mesen from Python; the ROM against the reference; the interrupt's timing |
