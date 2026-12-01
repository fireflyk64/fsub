#!/usr/bin/env python3
"""Fill design/ with everything a from-scratch rewrite of fsub2 needs that is not code: the art
as PNGs (and the exact tile data), the tracks and the driving numbers as JSON, the songs, and
screenshots and sound of the game as it is.  See design/README.md (written here too).

usage: python tools/export_design.py     (from fsub2/, after `make BORDER=2 VANISH=87`; needs
       Pillow; with node on the path it also takes the screenshots and records the songs)
"""
import json, os, pathlib, shutil, subprocess, sys, wave
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
os.environ.setdefault("BORDER", "2"); os.environ.setdefault("VANISH", "87")
sys.path.insert(0, str(HERE))
from PIL import Image
import gen_gfx as G
import gen_tracks as T
import gen_minimap as MM

OUT = ROOT / "design"
ART, DATA, SOUND, SHOTS = OUT / "art", OUT / "data", OUT / "sound", OUT / "screens"
for d in (ART, ART / "tiles", ART / "raw", DATA, SOUND, SHOTS):
    d.mkdir(parents=True, exist_ok=True)
GREY = [(255, 255, 255), (170, 170, 170), (85, 85, 85), (0, 0, 0)]   # colour numbers 0..3, as a DMG shows them unpainted
index = []


def save(img, name, scale=1, note=""):
    if scale > 1:
        img = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
    img.save(ART / name)
    index.append((f"art/{name}", note))


def from_rows(rows, pal=GREY):
    h, w = len(rows), len(rows[0])
    im = Image.new("RGB", (w, h))
    im.putdata([pal[v & 3] for r in rows for v in r])
    return im


def tile_sheet(data, cols=16):
    n = len(data) // 16
    rows = (n + cols - 1) // cols
    im = Image.new("RGB", (cols * 8, max(1, rows) * 8), (255, 0, 255))
    for t in range(n):
        for y in range(8):
            lo, hi = data[t * 16 + y * 2], data[t * 16 + y * 2 + 1]
            for x in range(8):
                v = ((lo >> (7 - x)) & 1) | (((hi >> (7 - x)) & 1) << 1)
                im.putpixel((t % cols * 8 + x, t // cols * 8 + y), GREY[v])
    return im


# ---- the pictures, as the generator draws them (colour numbers 0..3; the game paints them per line)
ground = [G.ground_row(d) for d in range(1, G.GROUND + 1)]
save(from_rows(ground), "ground.png", 1, "the ground picture: 256 wide, one row per ground line d = 1.. (a road of every width, in perspective); colour numbers: 0 street/void, 1 road, 2 buildings A + bumpers + centre dashes, 3 buildings B")
save(from_rows(ground), "ground_x3.png", 3, "the same, x3")
for name in G.SKYLINE_NAMES:
    save(from_rows(G.sky_pixels(name)), f"sky_{name}.png", 1, f"skyline '{name}': 256 wide, lines 0..SKY_END-1 of its picture (course-map lines blank, then stars/glow, skyline, far city band)")
for cname, art in zip(G.CAR_NAMES, G.CARS):
    save(from_rows(G.car_image(art)), f"car_{cname.lower()}.png", 8, f"{cname}: 16x16 (stored as its left half, mirrored); colours 1 white, 2 dark grey, 3 black, 0 clear")
for n, obj in zip(G.RIVAL_SIZES, G.small_car_objects()):
    save(from_rows(obj), f"rival_{n}px.png", 8, f"the car shrunk to {n} px for rivals up the road (an 8x16 object; 12 px is a left half)")
for hgt, obj in zip(G.DIRT_HEIGHTS, G.dirt_objects()):
    save(from_rows(obj), f"patch_{hgt}.png", 8, f"ground patch piece {hgt} lines deep (dirt / boost pad / recharge: colour numbers are roles, see data/notes)")
for h_ in (8, 16):
    try:
        save(from_rows(G.mouth_image(16, h_)), f"tunnel_mouth_{h_}.png", 8, "tunnel mouth (a dark ramp into the road)")
    except Exception as ex:
        print("mouth", h_, ex)
for w_, s_ in ((16, 2), (32, 4)):
    try:
        save(from_rows(G.barrier_image(w_ // 2, 16, s_)), f"barrier_{w_}.png", 8, f"roadblock, {w_} wide: left half (mirrored in the game)")
    except Exception as ex:
        print("barrier", w_, ex)
# lettering
glyphs = b"".join(bytes(G.menu_glyph(c)) for c in G.MENU_CHARS)
save(tile_sheet(glyphs, 13), "menu_font.png", 4, "menu letters, in order: '" + G.MENU_CHARS + "'")
art = G.build()
hud_tiles = {}
blk8000, blk9000, blk8800 = art["blocks"]
for nm, tid in art["hud"].items():
    hud_tiles[nm] = blk8800[tid - 128] if tid >= 128 else blk9000[tid]
save(tile_sheet(b"".join(hud_tiles[n] for n in G.HUD_ORDER), 16), "hud_tiles.png", 4, "status bar tiles, in order: " + " ".join(G.HUD_ORDER) + " (colour numbers through HUD_BGP: 2 white, 3 light grey, 1 dark grey, 0 black)")

# ---- every tile block exactly as it is in the ROM (2bpp, 16 bytes a tile) and as a sheet
B = ROOT / "build"
for f in sorted(B.glob("*.bin")):
    nm = f.name
    if nm.startswith(("tiles", "car", "heroes", "font_", "objvar", "r_bank1", "r_duptiles", "r_fulltile")) or (nm.startswith("sky_") and ("_8000" in nm or "_8800" in nm or "_band" in nm)):
        data = f.read_bytes()
        tile_sheet(data).resize((16 * 8 * 3, max(1, (len(data) // 16 + 15) // 16) * 8 * 3), Image.NEAREST).save(ART / "tiles" / (f.stem + ".png"))
    if not nm.startswith("r_") or nm in ("r_bank1.bin", "r_dupmap.bin", "r_dupattr.bin"):
        shutil.copy(f, ART / "raw" / nm)
index.append(("art/tiles/*.png", "every tile block of the ROM as a sheet, 16 tiles across, x3 (file names as art/raw)"))
index.append(("art/raw/*.bin", "the generated binaries themselves: tiles (2bpp), tilemaps (map.bin: ground rows; sky_*_map.bin), per-line palette tables (pal_*.bin, sky_*_bgp.bin: one DMG-style BGP byte per ground line/phase), palpages.bin (BGP byte -> CGB colours), bend/shear/dist/lane tables, minimap.bin, tracks.bin"))

# ---- course maps
mm = B / "minimap.bin"
try:
    subprocess.run([sys.executable, str(HERE / "gen_minimap.py"), str(OUT / "_mm.bin"), str(ART / "course_maps.png")], check=True, env=dict(os.environ), capture_output=True)
    (OUT / "_mm.bin").unlink()
    index.append(("art/course_maps.png", "the four course maps as drawn in the top strip (BORDER=2 layout), x4"))
except Exception as ex:
    print("minimap preview:", ex)

# ---- data: tracks, physics, cars, colours
NAMES = ["NEO CITY", "BLUE DEEP", "GOLD WIND", "OLD PORT"]
tracks = []
for i, t in enumerate(T.TRACKS):
    blk = T.block(t)
    tracks.append(dict(
        name=NAMES[i], skyline=G.SKYLINE_NAMES[t["skyline"]], palette_set=t["palset"],
        course_sections=[list(s) for s in t["course"]],
        bend_per_chunk=list(blk[0:64]), pace_per_chunk=list(blk[128:192]),
        thing_announced_per_chunk=list(blk[192:256]), scenery_per_chunk=list(blk[256:320]),
        wind_per_chunk=[b - 256 if b > 127 else b for b in blk[320:384]],
        tunnel_exit_chunk=t["exit"], tunnel_skips_chunks=t["skip"],
        things={str(k): v for k, v in t["things"].items()}, painted_bands=[list(b) for b in t["bands"]]))
json.dump(dict(
    notes=dict(lap="64 chunks of 256 units", bend="0 hard left .. 32 straight .. 64 hard right; level L turns the road L*90/16 degrees in the chunk; +128 = 'special tight'",
               pace="the field's pace through the chunk, 1/16 unit a frame; each rival adds its skill",
               course_sections="('S', chunks) straight; ('L'|'R', level-chunks of turn (16 = 90 degrees), chunks it is spread over)",
               thing_codes={k: getattr(T, k) for k in dir(T) if k.isupper() and isinstance(getattr(T, k), int) and k not in ("TIGHT", "LEAD", "QUARTER", "SET_CITY", "SET_FIELD", "STEP")},
               lead="a thing is announced LEAD=%d chunks before the chunk it sits in" % T.LEAD),
    tracks=tracks), open(DATA / "tracks.json", "w"), indent=1)
index.append(("data/tracks.json", "the four tracks: course, bends, pace, scenery, wind, things on the road, tunnel short cut"))
phys = {}
for line in open(B / "physics.inc"):
    p = line.split()
    if len(p) >= 4 and p[0] == "DEF" and p[2] == "EQU":
        phys[p[1]] = int(p[3], 0) if not p[3].startswith("$") else int(p[3][1:], 16)
import gen_physics as P
json.dump(dict(notes="see tools/FZERO_DYNAMICS.md (copied to data/FZERO_DYNAMICS.md). Angles: 192 steps a turn, 8.8. Speeds: units a frame, 8.8; top speed 8.0. Tables are by speed in quarter units (64 entries).",
               constants=phys,
               accel_per_frame_256ths=[max(0, min(255, round(a * P.S * 256))) for a in P.by_quarter(P.accel_f)],
               brake_per_frame_256ths=[round(b * P.S * 256) for b in P.by_quarter(P.brake_f)],
               turn_factor=[round(t) for t in P.by_quarter(P.turn_factor)],
               cars=[dict(name=n) for n in G.CAR_NAMES]), open(DATA / "physics.json", "w"), indent=1)
index.append(("data/physics.json", "driving constants and the acceleration / brake / turn tables"))
for f in ("FZERO_DYNAMICS.md", "RACING.md"):
    shutil.copy(HERE / f, DATA / f)
    index.append((f"data/{f}", "background notes copied from tools/"))
shutil.copy(B / "consts.inc", DATA / "consts.inc"); index.append(("data/consts.inc", "the layout's numbers as built (BORDER=2): horizon, lines, tile numbers"))
shutil.copy(B / "tracks.bin", DATA / "tracks.bin")

# ---- sound: the songs (hUGETracker), their exported data, the effects
for f in sorted((ROOT / "music").glob("*.uge")):
    shutil.copy(f, SOUND / f.name)
for f in sorted(B.glob("*.asm")):
    shutil.copy(f, SOUND / (f.stem + ".huge.asm"))
index.append(("sound/*.uge", "the four songs as hUGETracker files (race = NEO CITY, ocean = BLUE DEEP, wind = GOLD WIND, port = OLD PORT; check SongBank in fzero.asm for the mapping), and *.huge.asm: the same as hUGEDriver data"))
src = open(ROOT / "fzero.asm").read()
a = src.index("SfxPriority:"); b = src.index("; Paint a stretch of the road.", a)
(SOUND / "sfx.txt").write_text(
    "Sound effects (noise channel 4).  Each is a list of steps: NR42 (volume envelope), NR43 (noise\n"
    "frequency/shape), frames to hold; $FF ends.  A step whose first byte is 0 is a gap.  SfxPriority: a\n"
    "more important one is not cut short by a lesser.  Order: skid, hit, boost, boom, alarm, crunch, rock.\n"
    "The engine note is channel 3 (wave), pitch from the speed plus a rev offset; see FSUB2-DESIGN.md.\n\n" + src[a:b])
index.append(("sound/sfx.txt", "the sound effects' data, verbatim"))

# ---- screenshots and recordings from the built ROM (binjgb under node)
js = HERE / "export_design.js"
if shutil.which("node") and js.exists() and (ROOT / "fzero.gb").exists():
    r = subprocess.run(["node", str(js), str(ROOT), str(OUT / "_cap")], capture_output=True, text=True)
    print(r.stdout[-600:], r.stderr[-600:])
    cap = OUT / "_cap"
    for f in sorted(cap.glob("*.raw")):
        raw = f.read_bytes()
        n = len(raw) // (160 * 144 * 4)
        for k in range(n):
            im = Image.frombytes("RGBA", (160, 144), raw[k * 92160:(k + 1) * 92160]).convert("RGB")
            im.resize((480, 432), Image.NEAREST).save(SHOTS / f"{f.stem}_{k}.png")
    for f in sorted(cap.glob("*.pcm")):
        pcm = f.read_bytes()
        with wave.open(str(SOUND / (f.stem + ".wav")), "wb") as w:
            mono = bytes((pcm[i] + pcm[i + 1]) // 2 for i in range(0, min(len(pcm), 44100 * 2 * 25) - 3, 4))   # 25 s, mono, 22 kHz
            w.setnchannels(1); w.setsampwidth(1); w.setframerate(22050); w.writeframes(mono)
    shutil.rmtree(cap, ignore_errors=True)
    index.append(("screens/*.png", "the game as it is (binjgb, x3): menu, the grid, and moments of a lap on each track"))
    index.append(("sound/*_ingame.wav", "the first 25 seconds of a race on each track as heard (music + engine + effects), 22 kHz mono 8-bit"))

with open(OUT / "README.md", "w") as f:
    f.write("# fsub2 design assets\n\nEverything here is generated from the working tree by `tools/export_design.py` "
            "(layout `BORDER=2 VANISH=87`). No code: art, data, sound and captures of the game, for a from-scratch "
            "rewrite to work from. The written design is `../FSUB2-DESIGN.md`.\n\n"
            "Art is stored as **colour numbers 0-3** (shown here as white / light grey / dark grey / black). The game "
            "paints them per scanline (ground) or per palette (sprites, sky): see the design document.\n\n| Path | What |\n|---|---|\n")
    for p, note in index:
        f.write(f"| `{p}` | {note} |\n")
print("design/:", sum(1 for _ in OUT.rglob("*") if _.is_file()), "files")
