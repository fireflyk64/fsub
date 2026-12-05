# fsub2: make            -> build/fsub2.gb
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

# Options (changing one rebuilds what it touches):
#   PIC_MAX=36   no road picture stored with more than 36 bytes of vertices (the few that want
#                more are fitted more loosely).  The heaviest frames get about 5,000 cycles
#                lighter; edges are within 1 px of true 95.3% of the time, not 97.6%.
PIC_MAX ?= 40
export PIC_MAX
#   LOOK=violet / amber   Neo City's colours with COLOUR ON (the menu); blue is the default.
LOOK ?= blue
export LOOK

all: build/fsub2.gb

build/options: FORCE
	@mkdir -p build
	@echo "PIC_MAX=$(PIC_MAX)" | cmp -s - $@ || echo "PIC_MAX=$(PIC_MAX)" > $@
FORCE:

ROADS = build/road0.bin build/road1.bin build/road2.bin build/road3.bin
build/road%.bin: tools/gen_road.py tools/roadgen.py tools/common.py build/options
	$(PY) tools/gen_road.py $*
.PRECIOUS: build/road%.bin

build/minimap.bin: tools/minimap/gen_minimap.py tools/minimap/gen_gfx.py tools/minimap/gen_tracks.py tools/minimap/gen_physics.py
	BORDER=2 $(PY) tools/minimap/gen_minimap.py $@

build/look: FORCE
	@mkdir -p build
	@echo "LOOK=$(LOOK)" | cmp -s - $@ || echo "LOOK=$(LOOK)" > $@

build/data.inc: tools/gen_data.py tools/road.py tools/common.py build/minimap.bin build/look
	$(PY) tools/gen_data.py

SONGS = race ocean wind port
OBJS = build/main.o build/hUGEDriver.o $(SONGS:%=build/%.o)

build/main.o: src/main.asm src/rivals.asm src/sound.asm src/objects.asm src/drive.asm src/hud.asm src/menu.asm build/data.inc $(ROADS)
	$(RGBASM) -I . -I include -o $@ src/main.asm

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

road: $(ROADS)

.PHONY: all road FORCE
