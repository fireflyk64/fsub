#!/usr/bin/env bash
# Build the NES page's emulator (nes/web/mesen.js, mesen.wasm): Mesen's libretro core
# (https://github.com/SourMesen/Mesen, the emulator the port is tested on: tools/nesrun.py)
# at a pinned commit, compiled to wasm with Emscripten, with front.cpp (this folder) as its
# frontend.  No patches to Mesen.
#
# usage: tools/mesenweb/build.sh [work-dir]
#   work-dir (default ~/dev/nes-tools/mesen-web, or $MESEN_WEB_DIR) holds a checkout of
#   Mesen of its own (the build leaves its objects beside the sources).
# needs: git, make, Emscripten (emcc on PATH, or ~/emsdk/emsdk_env.sh).
set -euo pipefail
PIN=e118095   # SourMesen/Mesen master, the last before the move to Mesen2: "README: Link to new repo"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NES="$(cd "$HERE/../.." && pwd)"
WORK="${1:-${MESEN_WEB_DIR:-$HOME/dev/nes-tools/mesen-web}}"
if ! command -v emcc >/dev/null; then
  [[ -f "$HOME/emsdk/emsdk_env.sh" ]] && source "$HOME/emsdk/emsdk_env.sh" >/dev/null 2>&1
  command -v emcc >/dev/null || { echo "emcc not found: install Emscripten (emsdk) or put it on PATH" >&2; exit 1; }
fi
[[ -d "$WORK/.git" ]] || git clone -q https://github.com/SourMesen/Mesen "$WORK"
git -C "$WORK" checkout -q "$PIN"
emmake make -C "$WORK/Libretro" platform=emscripten STATIC_LINKING=1 -j"$(nproc)" >/dev/null
OUT="$NES/web"
cp "$WORK/Libretro/mesen_libretro_emscripten.bc" "$WORK/Libretro/libmesen.a"   # (an archive, by another name)
em++ -O3 -std=c++14 -D LIBRETRO -I"$WORK/Libretro" "$HERE/front.cpp" \
  "$WORK/Libretro/libmesen.a" \
  -sMODULARIZE=1 -sEXPORT_NAME=Mesen -sENVIRONMENT=web,worker,node -sALLOW_MEMORY_GROWTH=1 \
  -sINITIAL_MEMORY=128MB -sSTACK_SIZE=4MB -sFILESYSTEM=1 -sEXPORTED_RUNTIME_METHODS=HEAPU8,HEAP16,HEAPU32,stringToNewUTF8 \
  -sEXPORTED_FUNCTIONS=_malloc,_free -o "$OUT/mesen.js"
ls -l "$OUT/mesen.js" "$OUT/mesen.wasm"
