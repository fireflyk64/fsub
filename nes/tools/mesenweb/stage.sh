#!/usr/bin/env bash
# Put the NES page together in a folder: web/* (index.html, mesen.js, mesen.wasm), the two
# ROMs (the MMC5 game as fsub.nes, the MMC3 one as fsub-solo.nes), what the page reads of each
# one's labels (*.syms.json: inMenu, wState, splitOn), and Mesen's licence.
# usage: tools/mesenweb/stage.sh dir      (the ROMs must be built: make, make solo)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NES="$(cd "$HERE/../.." && pwd)"
OUT="$1"
MESEN="${MESEN_WEB_DIR:-$HOME/dev/nes-tools/mesen-web}"
mkdir -p "$OUT"
cp "$NES"/web/* "$OUT"/
cp "$NES/build/fsub.nes" "$OUT/fsub.nes"
cp "$NES/build/solo/fsub.nes" "$OUT/fsub-solo.nes"
syms() {   # ld65's label file -> {"name": address, ...} for the names the page reads
  python3 -c 'import sys, json
want = {"inMenu", "wState", "splitOn"}
d = {}
for l in open(sys.argv[1]):
    p = l.split()
    if len(p) == 3 and p[0] == "al" and p[2][1:] in want: d[p[2][1:]] = int(p[1], 16)
print(json.dumps(d))' "$1"
}
syms "$NES/build/fsub.lbl" > "$OUT/fsub.syms.json"
syms "$NES/build/solo/fsub.lbl" > "$OUT/fsub-solo.syms.json"
if [[ -f "$MESEN/LICENSE" ]]; then cp "$MESEN/LICENSE" "$OUT/MESEN-LICENSE"
else curl -sfL https://raw.githubusercontent.com/SourMesen/Mesen/master/LICENSE -o "$OUT/MESEN-LICENSE"; fi
