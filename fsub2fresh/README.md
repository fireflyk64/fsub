# fsub2 (fresh): true corners at 60 Hz

A from-scratch rewrite of fsub2's road, following `FSUB2-DESIGN.md` and using the assets in
`design/` (both in `../fsub2/` in this repository). Game Boy Color, double speed. So far: the road renderer, driving on NEO CITY's
real course, the rail, the skyline, the city's stripes, the track's song, seven rivals, the
car's sounds, and three kinds of patch on the road (dirt, recharge, jump pad). Not yet: the
owner's handling, the four cars, the other three tracks, menu, status bar and laps, boost pads,
barriers, the tunnel, link play.
The rest of fsub2 is being layered onto this road one part at a time, the frame's load
measured after each (`tools/profmax.cjs`, `tools/run.cjs`): see "The frame's budget" below.

## Build and run

    make                 # build/fsub2.gb  (needs rgbds 1.0, python3 with numpy + Pillow)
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
| `src/main.asm` | the whole game |
| `tools/common.py` | shared numbers, the course's geometry |
| `tools/roadgen.py` | offline: exact road spans, fitting and encoding the chains |
| `tools/road.py` | the tables, and the run-time renderer integer for integer (the reference) |
| `tools/gen_road.py`, `tools/gen_data.py` | build the ROM's road data, graphics and tables |
| `tools/run.cjs` | run the ROM headless in binjgb with a scripted or automatic driver |
| `tools/ref.py` | check a run against the reference: spans and SCY/SCX of every line, bit for bit |
| `tools/check_road.py` | accuracy of the reference against exact geometry on random car states |
| `tools/pops.py`, `tools/prof.cjs`, `tools/shots.py` | twitch detector, profiler, screenshot sheets |
| `tools/profmax.cjs` | per-frame profile: the average frame and the heaviest ones, by routine |
| `src/hUGEDriver.asm`, `tools/uge.py` | the music driver and the song converter, as in `../fsub2` |

## Testing

    node tools/run.cjs 2400 "auto:0-2400" build/run     # also: weave, wall, rand; or "B:0-600,R:100-140"
    python3 tools/ref.py build/run
    python3 tools/check_road.py 0 600

`run.cjs` expects a binjgb wasm build (`BINJGB=dir`, default `../../binjgb/out/Wasm`).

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

What was done to fit: no road picture stored with more than 40 bytes of vertices
(`PIC_MAX`); the 16 x 8 multiplies by table (`MulU8`); the spans-to-scroll pass unrolled, one
copy per line; rivals kept in distance order by one comparison a frame; a rival's ground line
worked out every other frame unless it is beside the player, its x every frame; the road
ahead summed only as far as some rival is; a frame that reaches the rivals late (line 77)
places one in four afresh and leaves the rest where they were (`wLateCount` counts those
frames: 0.5 to 4% of them).

Where it goes in an average frame of about 27.7k: chain walk 10.4k, line interrupt 5.9k,
spans to scroll 3.2k, road set-up 1.8k, rivals about 2.6k, driving 0.8k, stripes 0.7k, music
and sounds about 0.9k, patches about 0.5k.
