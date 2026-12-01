# fsub2: F-Zero style racer for Game Boy Color (CGB only).  Needs rgbds and python3.
# Options (they may be combined; changing one rebuilds what it touches):
#   BORDER=1   the status bar two rows tall, with an energy gauge across its top row: 8 fewer
#              ground lines to draw, the car 8 lines higher
#   BORDER=2   the course map a tile row taller (23 lines, nearer the course's true shape, with
#              brackets and chevrons beside it), the sky and the ground 8 lines further down,
#              the status bar one row with a four-cell energy gauge at its right; the same 80
#              ground lines as BORDER=1
#   VANISH=87  the road runs on to its vanishing point when turned up to 87 degrees off the
#              view (70: past that it just ends)
#   FARON=0    where a picture has no time to walk the road to the distance, its far end runs
#              straight on from where the walk stopped (1, the default: it is one rough point
#              further along the course, at the cost of one nearer point: render.asm FarOn)
#   PHYS=30    the car is driven 30 times a second, not 60: every other frame, two steps of
#              the same driving at once (it handles the same; the buttons are read half as
#              often).  It saves next to nothing: an experiment in how it feels
BORDER ?= 0
VANISH ?= 70
FARON ?= 1
PHYS ?= 60
export BORDER VANISH FARON PHYS
SONGS = race ocean wind port
OBJS = build/fzero.o build/hUGEDriver.o $(SONGS:%=build/%.o)

fzero.gb: $(OBJS)
	rgblink -o $@ -n fzero.sym $(OBJS)
	rgbfix -v -C -p 0xFF -m MBC5 -t FSUB2 $@

build/options: FORCE
	@mkdir -p build
	@echo "BORDER=$(BORDER) VANISH=$(VANISH) FARON=$(FARON) PHYS=$(PHYS)" | cmp -s - $@ || echo "BORDER=$(BORDER) VANISH=$(VANISH) FARON=$(FARON) PHYS=$(PHYS)" > $@
FORCE:

# tiles, tilemap and per-line lookup tables
build/consts.inc: tools/gen_gfx.py build/options
	@mkdir -p build
	python3 tools/gen_gfx.py build

# Game Boy Color: palette RAM tables for the line interrupt, recoloured road objects
build/cgb.inc: tools/gen_cgb.py build/consts.inc
	python3 tools/gen_cgb.py build

# fsub2's road: the renderer's tables and the extra lines of the picture (render.asm)
build/render.inc: tools/gen_render.py tools/gen_gfx.py build/consts.inc build/options
	python3 tools/gen_render.py build

# the driving: F-Zero's, scaled to fsub (see tools/FZERO_DYNAMICS.md)
build/physics.inc: tools/gen_physics.py
	@mkdir -p build
	python3 tools/gen_physics.py $@

# the course map at the top of the screen: each track's shape, squashed
build/minimap.bin: tools/gen_minimap.py tools/gen_tracks.py tools/gen_gfx.py build/options
	@mkdir -p build
	python3 tools/gen_minimap.py $@

# the tracks themselves
build/tracks.bin: tools/gen_tracks.py fzero.asm
	@mkdir -p build
	python3 tools/gen_tracks.py $@

# the songs are edited in hUGETracker; this is the tracker's own asm export
build/race.asm: music/race.uge tools/uge.py
	@mkdir -p build
	python3 tools/uge.py $< $@ --name race_song --bank 3
build/ocean.asm: music/ocean.uge tools/uge.py
	@mkdir -p build
	python3 tools/uge.py $< $@ --name ocean_song --bank 7
build/wind.asm: music/wind.uge tools/uge.py
	@mkdir -p build
	python3 tools/uge.py $< $@ --name wind_song --bank 8
build/port.asm: music/port.uge tools/uge.py
	@mkdir -p build
	python3 tools/uge.py $< $@ --name port_song --bank 9

build/fzero.o: fzero.asm render.asm build/consts.inc build/cgb.inc build/render.inc build/physics.inc build/tracks.bin build/minimap.bin $(wildcard include/*)
	rgbasm -I include -o $@ fzero.asm

build/%.o: build/%.asm
	rgbasm -I include -o $@ $<

build/hUGEDriver.o: hUGEDriver.asm $(wildcard include/*)
	@mkdir -p build
	rgbasm -o $@ hUGEDriver.asm

clean:
	rm -rf build fzero.gb fzero.sym

.PHONY: clean FORCE

# design/: the art, data, sound and captures a from-scratch rewrite works from (FSUB2-DESIGN.md)
design: FORCE
	$(MAKE) BORDER=2 VANISH=87 fzero.gb
	python3 tools/export_design.py
