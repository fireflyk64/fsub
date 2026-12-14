# fsub for the NES: make -> build/fsub.nes (so far: the ground's raster kernel playing a
# recorded drive of the Game Boy Color game; see README.md)
#   make RUN=dir demo   take the demo from another run of the Game Boy Color game
#             (tools/gen_nes.py; the one kept is demo/drive.bin)
#   CA65, LD65  the cc65 assembler and linker
#   AFLAGS="-D K_DELAY=n -D K_FINE=n"   move the kernel's writes (tools/sweep.py)
TOOLS ?= $(HOME)/dev/nes-tools
CA65  ?= $(TOOLS)/cc65/bin/ca65
LD65  ?= $(TOOLS)/cc65/bin/ld65
PY    ?= python3
OUT   ?= build

all: $(OUT)/fsub.nes
build/gen.inc: tools/gen_nes.py demo/drive.bin
	$(PY) tools/gen_nes.py
demo:
	$(PY) tools/gen_nes.py $(RUN)
$(OUT)/main.o: src/main.s build/gen.inc
	@mkdir -p $(OUT)
	$(CA65) -g $(AFLAGS) -I build --bin-include-dir build -o $@ -l $(OUT)/main.lst src/main.s
$(OUT)/code.bin: $(OUT)/main.o nes.cfg
	$(LD65) -C nes.cfg -o $@ -m $(OUT)/fsub.map -Ln $(OUT)/fsub.lbl $(OUT)/main.o
$(OUT)/fsub.nes: $(OUT)/code.bin build/gen.inc tools/pack.py
	$(PY) tools/pack.py $@ $(OUT)/code.bin build/demo.bin build/ground.chr
clean:
	rm -rf build
