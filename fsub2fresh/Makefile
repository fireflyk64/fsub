# fsub2: make            -> build/fsub2.gb
#        make road       -> regenerate the road pictures (slow: minutes)
RGBASM  ?= rgbasm
RGBLINK ?= rgblink
RGBFIX  ?= rgbfix
PY      ?= python3

all: build/fsub2.gb

build/road0.bin: tools/gen_road.py tools/roadgen.py tools/common.py
	$(PY) tools/gen_road.py 0

build/data.inc: tools/gen_data.py tools/road.py tools/common.py
	$(PY) tools/gen_data.py

build/fsub2.gb: src/main.asm build/data.inc build/road0.bin
	$(RGBASM) -I ../include -o build/main.o src/main.asm
	$(RGBLINK) -o build/fsub2.gb -n build/fsub2.sym -m build/fsub2.map build/main.o
	$(RGBFIX) -v -C -m MBC5 -p 0xFF -t FSUB2 build/fsub2.gb

road: build/road0.bin

.PHONY: all road
