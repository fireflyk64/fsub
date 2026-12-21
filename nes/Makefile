# fsub for the NES: make -> build/fsub.nes, the MMC5 game with the two-player split screen;
# make solo (or make SOLO) -> build/solo/fsub.nes, one player on an MMC3 (see README.md)
#   CA65, LD65  the cc65 assembler and linker;  PY  a python3 with numpy and Pillow
#   make roads  the road pictures again (after tools/nesroad.py or nesroadgen.py change)
TOOLS ?= $(HOME)/dev/nes-tools
CA65  ?= $(TOOLS)/cc65/bin/ca65
LD65  ?= $(TOOLS)/cc65/bin/ld65
PY    ?= python3
OUT   ?= build
SRC   = $(wildcard src/*.s) $(wildcard src/*.inc)
GEN   = tools/strips.py tools/gen_nes.py tools/gen_grass.py tools/gen_screen.py tools/nesfin.py tools/nesground.py tools/nesroad.py
ROADS = build/road0.bin build/road1.bin build/road2.bin build/road3.bin build/road4.bin

all: $(OUT)/fsub.nes
build/road%.bin: tools/gen_road.py tools/nesroad.py tools/nesroadgen.py
	@mkdir -p build
	$(PY) tools/gen_road.py $*
.PRECIOUS: build/road%.bin
roads: $(ROADS)
build/gen.inc: $(GEN) $(ROADS) build/shapes.inc ../fsub2/tools/gen_data.py ../fsub2/design/data/tracks.json
	$(PY) tools/gen_nes.py
build/shapes.inc: tools/gen_sprites.py tools/nesfin.py $(wildcard ../fsub2/design/art/car_*.png ../fsub2/design/art/rival_*.png)
	@mkdir -p build
	$(PY) tools/gen_sprites.py build
build/drive_tabs.inc: tools/gen_drive.py ../fsub2/tools/common.py ../fsub2/tools/road.py ../fsub2/design/data/physics.json
	@mkdir -p build
	$(PY) tools/gen_drive.py $@
build/rival_tabs.inc: tools/gen_rivals.py tools/nesroad.py ../fsub2/src/rivals.asm
	@mkdir -p build
	$(PY) tools/gen_rivals.py $@
# the songs (the Game Boy game's .uge files) and the sound's tables: build/music.inc and
# what follows the driver in each of the music's banks; then the banks themselves
MUSIC = tools/gen_music.py ../fsub2/tools/uge.py ../fsub2/include/hUGE_note_table.inc \
        $(wildcard ../fsub2/design/sound/*.uge)
build/music.inc: $(MUSIC)
	@mkdir -p build
	$(PY) tools/gen_music.py
$(OUT)/music.bin: $(OUT)/fixed.bin build/music.inc
	$(PY) tools/gen_music.py --bank $(OUT)/fixed.bin.music $@
build/object_tabs.inc: tools/gen_objects.py tools/nesroad.py
	@mkdir -p build
	$(PY) tools/gen_objects.py $@
$(OUT)/main.o: $(SRC) build/gen.inc build/shapes.inc build/drive_tabs.inc build/rival_tabs.inc build/music.inc build/object_tabs.inc
	@mkdir -p $(OUT)
	$(CA65) -g $(AFLAGS) -I build -I src -o $@ -l $(OUT)/main.lst src/main.s
$(OUT)/fixed.bin: $(OUT)/main.o nes.cfg
	$(LD65) -C nes.cfg -o $@ -m $(OUT)/fsub.map -Ln $(OUT)/fsub.lbl --dbgfile $(OUT)/fsub.dbg $(OUT)/main.o
$(OUT)/fsub.nes: $(OUT)/fixed.bin $(OUT)/music.bin build/gen.inc tools/pack.py
	$(PY) tools/pack.py $@ build/data.prg build/chr.bin $(OUT)/fixed.bin $(OUT)/fixed.bin.game $(OUT)/fixed.bin.rend $(OUT)/music.bin
clean:
	rm -rf build
.PHONY: all roads clean

# Stock NTSC timing experiment, limited to a section of the solo road.
burst:
	$(MAKE) OUT=build/burst AFLAGS="$(AFLAGS) -D BURST" all
.PHONY: burst

# Battery-free MMC3 edition. Independent of the MMC5 road cache and its ROM layout.
SOLO = build/solo
.PHONY: solo SOLO
solo: $(SOLO)/fsub.nes
SOLO: solo

$(SOLO)/shapes.inc: tools/gen_sprites.py tools/nesfin.py
	@mkdir -p $(SOLO)
	$(PY) tools/gen_sprites.py $(SOLO) --solo
$(SOLO)/gen.inc: tools/gen_solo.py $(SOLO)/shapes.inc tools/gen_screen.py tools/nesfin.py tools/nesground.py tools/nesroad.py tools/nesroadgen.py
	$(PY) tools/gen_solo.py $(SOLO)
$(SOLO)/main.o: $(SRC) $(SOLO)/gen.inc build/drive_tabs.inc build/rival_tabs.inc build/music.inc build/object_tabs.inc
	$(CA65) -g -D SOLO -I $(SOLO) -I build -I src -o $@ -l $(SOLO)/main.lst src/main.s
$(SOLO)/fixed.bin: $(SOLO)/main.o solo.cfg
	$(LD65) -C solo.cfg -o $@ -m $(SOLO)/fsub.map -Ln $(SOLO)/fsub.lbl $<
$(SOLO)/music.bin: $(SOLO)/fixed.bin build/music.inc
	$(PY) tools/gen_music.py --bank $<.music $@
$(SOLO)/fsub.nes: $(SOLO)/fixed.bin $(SOLO)/music.bin tools/pack_solo.py
	$(PY) tools/pack_solo.py $@
