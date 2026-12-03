#!/usr/bin/env bash
# Captures of the fsub2fresh ROM and of the first F-Sub 2 (into ../cap2/, not committed) and the part-2 figures (../img/f2-*).
# The figures in img/ came from fsub2fresh build P (commit 92a0bca); the frame picks in figs.py are
# for that build's runs, so a newer ROM may need new picks.
# needs: the fsub2fresh build (make -C ../../fsub2fresh, with its road pictures cached in build/),
#        rgbds, node, binjgb's wasm build (../../../binjgb/out/Wasm), ffmpeg, python3 with numpy + Pillow.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
FRESH=../../fsub2fresh
[[ -s $FRESH/build/fsub2.gb && -s $FRESH/build/road0_40.pkl ]] || { echo "build fsub2fresh first: make -C $FRESH" >&2; exit 1; }
[[ -s ../../fsub2/fzero.gb ]] || { echo "build the first F-Sub 2 first: make -C ../../fsub2" >&2; exit 1; }
mkdir -p ../cap2/prof
# a build that writes which part of the frame is running (for the frame-as-time figure)
(cd $FRESH && rgbasm -I . -I include -D PROF -o build/main_prof.o src/main.asm 2>/dev/null)
rgblink -o ../cap2/prof/fsub2_prof.gb -n ../cap2/prof/fsub2_prof.sym $FRESH/build/main_prof.o \
    $FRESH/build/hUGEDriver.o $FRESH/build/race.o $FRESH/build/ocean.o $FRESH/build/wind.o $FRESH/build/port.o
rgbfix -C -m MBC5 -p 0xFF -t FSUB2 ../cap2/prof/fsub2_prof.gb
TRACK=0 node cap.cjs ../cap2/t0 3000 auto
TRACK=2 PERIOD=120 node cap.cjs ../cap2/weave120 1400 weave3
TRACK=0 PROF=1000-1300 node cap.cjs ../cap2/prof 1310 auto ../cap2/prof/fsub2_prof.gb
TRACK=2 PERIOD=120 node capold.cjs ../cap2/old2 1400          # the first F-Sub 2, same driver
python3 figs.py
