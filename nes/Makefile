# fsub for the NES: make -> build/fsub.nes (see README.md)
#   CA65, LD65  the cc65 assembler and linker;  PY  a python3 with numpy and Pillow
#   make roads  the road pictures again (after tools/nesroad.py or nesroadgen.py change)
TOOLS ?= $(HOME)/dev/nes-tools
CA65  ?= $(TOOLS)/cc65/bin/ca65
LD65  ?= $(TOOLS)/cc65/bin/ld65
PY    ?= python3
OUT   ?= build
SRC   = $(wildcard src/*.s) $(wildcard src/*.inc)
GEN   = tools/gen_nes.py tools/gen_grass.py tools/gen_screen.py tools/nesfin.py tools/nesground.py tools/nesroad.py
ROADS = build/road0.bin build/road1.bin build/road2.bin build/road3.bin build/road4.bin

all: $(OUT)/fsub.nes
build/road%.bin: tools/gen_road.py tools/nesroad.py tools/nesroadgen.py
	@mkdir -p build
	$(PY) tools/gen_road.py $*
.PRECIOUS: build/road%.bin
roads: $(ROADS)
build/gen.inc: $(GEN) $(ROADS) build/shapes.inc
	$(PY) tools/gen_nes.py
build/shapes.inc: tools/gen_sprites.py tools/nesfin.py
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
# (the bank before the music's, BANK_GAME + 3, is the renderer's on nes-port: an empty one
# stands in for it here; with the real one, drop build/rend.bin from the pack line)
build/rend.bin:
	@mkdir -p build
	head -c 8192 /dev/zero | tr '\0' '\377' > $@
$(OUT)/music.bin: $(OUT)/fixed.bin build/music.inc
	$(PY) tools/gen_music.py --bank $(OUT)/fixed.bin.music $@
build/object_tabs.inc: tools/gen_objects.py tools/nesroad.py
	@mkdir -p build
	$(PY) tools/gen_objects.py $@
$(OUT)/main.o: $(SRC) build/gen.inc build/shapes.inc build/drive_tabs.inc build/rival_tabs.inc build/music.inc build/object_tabs.inc
	@mkdir -p $(OUT)
	$(CA65) -g $(AFLAGS) -I build -I src -o $@ -l $(OUT)/main.lst src/main.s
$(OUT)/fixed.bin: $(OUT)/main.o nes.cfg
	$(LD65) -C nes.cfg -o $@ -m $(OUT)/fsub.map -Ln $(OUT)/fsub.lbl $(OUT)/main.o
$(OUT)/fsub.nes: $(OUT)/fixed.bin $(OUT)/music.bin build/rend.bin build/gen.inc tools/pack.py
	$(PY) tools/pack.py $@ build/data.prg build/chr.bin $(OUT)/fixed.bin $(OUT)/fixed.bin.game build/rend.bin $(OUT)/music.bin
clean:
	rm -rf build
.PHONY: all roads clean
