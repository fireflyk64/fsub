# fsub2 design assets

Everything here was generated from the 30 Hz fsub2 by its `tools/export_design.py` (layout `BORDER=2 VANISH=87`; that game and the script are at the git tag `fsub2-30hz`). The current game builds its art, tracks, physics and songs from these files. No code: art, data, sound and captures of the game, for a from-scratch rewrite to work from. The written design is `../docs/FSUB2-DESIGN.md`.

Art is stored as **colour numbers 0-3** (shown here as white / light grey / dark grey / black). The game paints them per scanline (ground) or per palette (sprites, sky): see the design document.

In the game, COLOUR mode paints these greys in each track's colours for the hour of day (MORNING, AFTERNOON, SUNSET, EVENING): the palettes are `tools/gen_data.py`'s `SCHEMES`, `SKIES` and `LIGHT`, not files here (see "Colour: the hours" in `../README.md`).

| Path | What |
|---|---|
| `art/ground.png` | the ground picture: 256 wide, one row per ground line d = 1.. (a road of every width, in perspective); colour numbers: 0 street/void, 1 road, 2 buildings A + bumpers + centre dashes, 3 buildings B |
| `art/ground_x3.png` | the same, x3 |
| `art/sky_future.png` | skyline 'future': 256 wide, lines 0..SKY_END-1 of its picture (course-map lines blank, then stars/glow, skyline, far city band) |
| `art/sky_oldtown.png` | skyline 'oldtown': 256 wide, lines 0..SKY_END-1 of its picture (course-map lines blank, then stars/glow, skyline, far city band) |
| `art/sky_ocean.png` | skyline 'ocean': 256 wide, lines 0..SKY_END-1 of its picture (course-map lines blank, then stars/glow, skyline, far city band) |
| `art/sky_plains.png` | skyline 'plains': 256 wide, lines 0..SKY_END-1 of its picture (course-map lines blank, then stars/glow, skyline, far city band) |
| `art/sky_rings.png` | skyline 'rings' (RING ROAD, the 60 Hz game's own): drawn by `../tools/gen_sky_rings.py`, the same layout |
| `art/ground_moon.png` | RING ROAD's ground: `ground.png`'s road with crater lanes beside it; drawn by `../tools/gen_ground_moon.py` |
| `art/ground_grass.png` | GOLD WIND's ground: `ground.png`'s road with tall grass beside it; drawn by `../tools/gen_ground_grass.py` |
| `art/car_arrow.png` | ARROW: 16x16 (stored as its left half, mirrored); colours 1 white, 2 dark grey, 3 black, 0 clear |
| `art/car_hornet.png` | HORNET: 16x16 (stored as its left half, mirrored); colours 1 white, 2 dark grey, 3 black, 0 clear |
| `art/car_bison.png` | BISON: 16x16 (stored as its left half, mirrored); colours 1 white, 2 dark grey, 3 black, 0 clear |
| `art/car_comet.png` | COMET: 16x16, the owner's hover car (made by `../tools/hover_car.py` from `art/hover_car_sheet.png`, as are `rival_{12,8,4}px_comet.png`); colours 1 white, 2 dark grey, 3 black, 0 clear |
| `art/hover_car_sheet.png` | the owner's sheet of the hover car: five 16x16 views from behind, the camera highest first |
| `art/rival_12px.png` | the car shrunk to 12 px for rivals up the road (an 8x16 object; 12 px is a left half) |
| `art/rival_8px.png` | the car shrunk to 8 px for rivals up the road (an 8x16 object; 12 px is a left half) |
| `art/rival_4px.png` | the car shrunk to 4 px for rivals up the road (an 8x16 object; 12 px is a left half) |
| `art/patch_8.png` | ground patch piece 8 lines deep (dirt / boost pad / recharge: colour numbers are roles, see data/notes) |
| `art/patch_12.png` | ground patch piece 12 lines deep (dirt / boost pad / recharge: colour numbers are roles, see data/notes) |
| `art/patch_16.png` | ground patch piece 16 lines deep (dirt / boost pad / recharge: colour numbers are roles, see data/notes) |
| `art/tunnel_mouth_8.png` | tunnel mouth (a dark ramp into the road) |
| `art/tunnel_mouth_16.png` | tunnel mouth (a dark ramp into the road) |
| `art/barrier_16.png` | roadblock, 16 wide: left half (mirrored in the game) |
| `art/barrier_32.png` | roadblock, 32 wide: left half (mirrored in the game) |
| `art/menu_font.png` | menu letters, in order: ' ABCDEFGHIKLMNOPRSTUVWXY>-' |
| `art/hud_tiles.png` | status bar tiles, in order: BLANK 1 2 3 4 5 6 7 8 P L SLASH O U T A FULL HALF EMPTY BARL BAR0 BAR1 BAR2 BAR3 BAR4 BARR (colour numbers through HUD_BGP: 2 white, 3 light grey, 1 dark grey, 0 black) |
| `art/tiles/*.png` | every tile block of the ROM as a sheet, 16 tiles across, x3 (file names as art/raw) |
| `art/raw/*.bin` | the generated binaries themselves: tiles (2bpp), tilemaps (map.bin: ground rows; sky_*_map.bin), per-line palette tables (pal_*.bin, sky_*_bgp.bin: one DMG-style BGP byte per ground line/phase), palpages.bin (BGP byte -> CGB colours), bend/shear/dist/lane tables, minimap.bin, tracks.bin |
| `art/course_maps.png` | the four course maps as drawn in the top strip (BORDER=2 layout), x4 |
| `data/tracks.json` | the tracks (the design's four, and RING ROAD): course, bends, pace, scenery, wind, things on the road, tunnel short cut, ice (BLUE DEEP's `ice_per_chunk`).  Written by `../tools/sync_tracks.py` from `../tools/minimap/gen_tracks.py` since RING ROAD |
| `data/physics.json` | driving constants and the acceleration / brake / turn tables |
| `data/FZERO_DYNAMICS.md` | background notes copied from tools/ |
| `data/RACING.md` | background notes copied from tools/ |
| `data/consts.inc` | the layout's numbers as built (BORDER=2): horizon, lines, tile numbers |
| `sound/*.uge` | the four songs as hUGETracker files (race = NEO CITY, ocean = BLUE DEEP, wind = GOLD WIND, port = OLD PORT; check SongBank in fzero.asm for the mapping), and *.huge.asm: the same as hUGEDriver data |
| `sound/sfx.txt` | the sound effects' data, verbatim |
| `screens/*.png` | the game as it is (binjgb, x3): menu, the grid, and moments of a lap on each track |
| `sound/road1..4.uge` | level 5's four songs (not yet in the game): Game Boy reinterpretations of the recording road.opus (road1 47:07-48:32, road2 44:30-47:07, road3 4:53-7:44, road4 7:44-9:50), seeded by `tools/compose_road.py` (road1: `tools/compose_road1.py`, a transcription of the recording; road3a-e: variations on road3); hear one with `tools/jukebox/play.py SONG.uge OUT.wav SECONDS [--mute 2]` (--mute 2 = as in a race, the engine on channel 2) |
| `sound/*_ingame.wav` | the first 25 seconds of a race on each track as heard (music + engine + effects), 22 kHz mono 8-bit |
