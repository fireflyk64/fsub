# fsub2: make            -> both ROMs: build/fsub2.gb (Game Boy Color, 60 pictures a second)
#                           and build/dmg/fsub2.gb (the original Game Boy, 30), from the same
#                           source (src/main.asm's -D DMG); copies named for what they run
#                           on in build/rom: fsub2.gbc, fsub2.gb
#        make gbc, make dmg -> one of them
#        make demo       -> the demo cartridges, build/rom/fsub2-demo.gbc and fsub2-demo.gb: they
#                           drive a planned race themselves (demo/README.md)
#        make link       -> build/link/fsub2.gb (and build/rom/fsub2-link.gbc): the Color game with
#                           the menu's MODE starting at LINK, for two players on a cable
#                           (retro.py runs it in RetroArch's two Game Boys)
#        make road       -> regenerate the road pictures (slow: minutes)
RGBASM  ?= rgbasm
RGBLINK ?= rgblink
RGBFIX  ?= rgbfix
PY      ?= python3
DESIGN  ?= design
BANK_race = 6
BANK_ocean = 7
BANK_wind = 8
BANK_port = 9
BANK_road3e = 10

# Options (changing one rebuilds what it touches):
#   PIC_MAX=36   no road picture stored with more than 36 bytes of vertices (the few that want
#                more are fitted more loosely).  The heaviest frames get about 5,000 cycles
#                lighter; edges are within 1 px of true 95.3% of the time, not 97.6%.
PIC_MAX ?= 40
export PIC_MAX
#   DMG_SPLIT=16 the original Game Boy's build: the ground's lines from this depth down (8 is
#                the horizon's side, 88 the bottom; even) are scrolled two at a time, by a
#                timer interrupt every second line: fewer interrupts, so more time for the
#                picture.  8: all of them (every picture on time in every test run); 16: the
#                eight furthest lines singly, where bends move the road most (3 pictures in
#                10,000 late); 32: 9% late in the heaviest runs.
DMG_SPLIT ?= 8
export DMG_SPLIT

all: gbc dmg
gbc: build/fsub2.gb build/rom/fsub2.gbc
dmg: build/dmg/fsub2.gb build/rom/fsub2.gb
build/rom/fsub2.gbc: build/fsub2.gb
	@mkdir -p build/rom
	cp $< $@
build/rom/fsub2.gb: build/dmg/fsub2.gb
	@mkdir -p build/rom
	cp $< $@

build/options: FORCE
	@mkdir -p build
	@echo "PIC_MAX=$(PIC_MAX)" | cmp -s - $@ || echo "PIC_MAX=$(PIC_MAX)" > $@
FORCE:
build/dmg/options: FORCE
	@mkdir -p build/dmg
	@echo "DMG_SPLIT=$(DMG_SPLIT) $(ASFLAGS)" | cmp -s - $@ || echo "DMG_SPLIT=$(DMG_SPLIT) $(ASFLAGS)" > $@

ROADS = build/road0.bin build/road1.bin build/road2.bin build/road3.bin build/road4.bin
build/road%.bin: tools/gen_road.py tools/roadgen.py tools/common.py build/options $(DESIGN)/data/tracks.json
	$(PY) tools/gen_road.py $*
.PRECIOUS: build/road%.bin

# the tracks are laid out in tools/minimap/gen_tracks.py; the design's file is written from it
$(DESIGN)/data/tracks.json: tools/minimap/gen_tracks.py tools/sync_tracks.py
	$(PY) tools/sync_tracks.py
# RING ROAD's skyline is drawn by a script (the other four are the 30 Hz game's)
$(DESIGN)/art/sky_rings.png: tools/gen_sky_rings.py
	$(PY) tools/gen_sky_rings.py
$(DESIGN)/art/ground_moon.png: tools/gen_ground_moon.py $(DESIGN)/art/ground.png
	$(PY) tools/gen_ground_moon.py

$(DESIGN)/art/ground_grass.png: tools/gen_ground_grass.py $(DESIGN)/art/ground.png
	$(PY) tools/gen_ground_grass.py

build/minimap.bin: tools/minimap/gen_minimap.py tools/minimap/gen_gfx.py tools/minimap/gen_tracks.py tools/minimap/gen_physics.py
	BORDER=2 $(PY) tools/minimap/gen_minimap.py $@

build/data.inc: tools/gen_data.py tools/road.py tools/common.py build/minimap.bin $(wildcard $(DESIGN)/art/car_*.png $(DESIGN)/art/rival_*.png) $(DESIGN)/data/tracks.json $(DESIGN)/art/sky_rings.png $(DESIGN)/art/ground_moon.png $(DESIGN)/art/ground_grass.png
	$(PY) tools/gen_data.py

# the original Game Boy's data: its own tiles, maps and palette tables (the roads are shared)
build/dmg/data.inc: tools/gen_data.py tools/road.py tools/common.py build/minimap.bin build/dmg/options $(wildcard $(DESIGN)/art/car_*.png $(DESIGN)/art/rival_*.png) $(DESIGN)/data/tracks.json $(DESIGN)/art/sky_rings.png $(DESIGN)/art/ground_moon.png $(DESIGN)/art/ground_grass.png
	@mkdir -p build/dmg
	DMG=1 $(PY) tools/gen_data.py

SONGS = race ocean wind port road3e
OBJS = build/main.o build/hUGEDriver.o $(SONGS:%=build/%.o)
DMG_OBJS = build/dmg/main.o build/hUGEDriver.o $(SONGS:%=build/%.o)
SRC = src/main.asm src/rivals.asm src/sound.asm src/objects.asm src/drive.asm src/hud.asm src/menu.asm src/link.asm src/link.inc
ASFLAGS ?=

build/main.o: $(SRC) build/data.inc $(ROADS)
	$(RGBASM) $(ASFLAGS) -I . -I include -o $@ src/main.asm

build/dmg/main.o: $(SRC) build/dmg/data.inc $(ROADS) build/dmg/options
	$(RGBASM) $(ASFLAGS) -D DMG -D GEN=build/dmg -I . -I include -o $@ src/main.asm

build/hUGEDriver.o: src/hUGEDriver.asm
	$(RGBASM) -I . -I include -o $@ $<

# the songs are hUGETracker files (the design's sound/); this is the tracker's own asm export
build/%.asm: $(DESIGN)/sound/%.uge tools/uge.py
	$(PY) tools/uge.py $< $@ --name $*_song --bank $(BANK_$*)
build/%.o: build/%.asm
	$(RGBASM) -I . -I include -o $@ $<
.PRECIOUS: build/%.asm

build/fsub2.gb: $(OBJS)
	$(RGBLINK) -o build/fsub2.gb -n build/fsub2.sym -m build/fsub2.map $(OBJS)
	$(RGBFIX) -v -C -m MBC5 -p 0xFF -t FSUB2 build/fsub2.gb

build/dmg/fsub2.gb: $(DMG_OBJS)
	$(RGBLINK) -o $@ -n build/dmg/fsub2.sym -m build/dmg/fsub2.map $(DMG_OBJS)
	$(RGBFIX) -v -m MBC5 -p 0xFF -t FSUB2 $@

# the link cartridge: the menu's MODE starts at LINK
link: build/link/fsub2.gb build/rom/fsub2-link.gbc
build/rom/fsub2-link.gbc: build/link/fsub2.gb
	@mkdir -p build/rom
	cp $< $@
build/link/main.o: $(SRC) build/data.inc $(ROADS)
	@mkdir -p build/link
	$(RGBASM) $(ASFLAGS) -D LINK_MENU -I . -I include -o $@ src/main.asm
build/link/fsub2.gb: build/link/main.o build/hUGEDriver.o $(SONGS:%=build/%.o)
	$(RGBLINK) -o $@ -n build/link/fsub2.sym -m build/link/fsub2.map $^
	$(RGBFIX) -v -C -m MBC5 -p 0xFF -t FSUB2 $@

# the demo cartridges: the race a planner drove (demo/*-keys.bin, from makingfsub/video/race.cjs
# keys), played by the cartridge itself; its track, car and rivals are fixed, COLOUR and ENGINE
# are the menu's
DEMO_SET = -D DEMO -D DEMO_TRACK=0 -D DEMO_CAR=0 -D DEMO_LEVEL=2
demo: build/rom/fsub2-demo.gbc build/rom/fsub2-demo.gb
build/rom/fsub2-demo.gbc: build/demo/fsub2.gb
	@mkdir -p build/rom
	cp $< $@
build/rom/fsub2-demo.gb: build/dmg-demo/fsub2.gb
	@mkdir -p build/rom
	cp $< $@
build/demo/main.o: $(SRC) build/data.inc $(ROADS) demo/gbc-keys.bin
	@mkdir -p build/demo
	$(RGBASM) $(ASFLAGS) $(DEMO_SET) -D DEMO_KEYS=demo/gbc-keys.bin -I . -I include -o $@ src/main.asm
build/dmg-demo/main.o: $(SRC) build/dmg/data.inc $(ROADS) build/dmg/options demo/dmg-keys.bin
	@mkdir -p build/dmg-demo
	$(RGBASM) $(ASFLAGS) $(DEMO_SET) -D DEMO_KEYS=demo/dmg-keys.bin -D DMG -D GEN=build/dmg -I . -I include -o $@ src/main.asm
build/demo/fsub2.gb: build/demo/main.o build/hUGEDriver.o $(SONGS:%=build/%.o)
	$(RGBLINK) -o $@ -n build/demo/fsub2.sym -m build/demo/fsub2.map $^
	$(RGBFIX) -v -C -m MBC5 -p 0xFF -t FSUB2DEMO $@
build/dmg-demo/fsub2.gb: build/dmg-demo/main.o build/hUGEDriver.o $(SONGS:%=build/%.o)
	$(RGBLINK) -o $@ -n build/dmg-demo/fsub2.sym -m build/dmg-demo/fsub2.map $^
	$(RGBFIX) -v -m MBC5 -p 0xFF -t FSUB2DEMO $@

road: $(ROADS)

.PHONY: all gbc dmg demo link road FORCE
