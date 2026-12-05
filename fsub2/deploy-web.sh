#!/usr/bin/env bash
# Build fsub2 and publish it to the Pages repo's fsub2/ folder: https://<pages>/fsub2/
# Copies the browser player (web/*) and the ROM as fsub2.gbc and .sym. The ROM goes out a
# second time as fsub2-fresh.* so that old ?build=fresh links still work.  The original Game
# Boy's ROM (make dmg) goes out as fsub2-gb.* (the page's ?build=gb).
# Nothing else in that folder is touched. The 30 Hz first fsub2's ROMs (?build=old, far, p30,
# b0v70 ...) stay there as they were published; their source is the git tag fsub2-30hz.
# The page's records, ghosts and lobby need the old game's symbols and stay off for this ROM
# until it has them.
# usage: ./deploy-web.sh [--no-push] [pages-repo-dir]
#   pages-repo-dir defaults to ../../fireflyk64.github.io (or $PAGES_DIR)
set -euo pipefail
PUSH=1
if [[ "${1:-}" == "--no-push" ]]; then PUSH=0; shift; fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PAGES="$(cd "${1:-${PAGES_DIR:-$HERE/../../fireflyk64.github.io}}" && pwd)"
[[ -d "$PAGES/.git" ]] || { echo "not a git checkout: $PAGES" >&2; exit 1; }
make -C "$HERE" >/dev/null
git -C "$PAGES" pull --rebase -q
mkdir -p "$PAGES/fsub2"
cp "$HERE"/web/* "$PAGES/fsub2/"
for name in fsub2 fsub2-fresh; do
  cp "$HERE/build/fsub2.gb" "$PAGES/fsub2/$name.gbc"
  grep -v '\.' "$HERE/build/fsub2.sym" > "$PAGES/fsub2/$name.sym"
done
# the original Game Boy's build: the page plays it as ?build=gb, and its download link there
# saves it as fsub2.gb
cp "$HERE/build/dmg/fsub2.gb" "$PAGES/fsub2/fsub2-gb.gbc"
grep -v '\.' "$HERE/build/dmg/fsub2.sym" > "$PAGES/fsub2/fsub2-gb.sym"
# ... and as a page of its own, https://<pages>/fsub2gb/: the same player, that ROM its default
mkdir -p "$PAGES/fsub2gb"
cp "$HERE"/web/* "$PAGES/fsub2gb/"
cp "$HERE/build/dmg/fsub2.gb" "$PAGES/fsub2gb/fsub2.gbc"
grep -v '\.' "$HERE/build/dmg/fsub2.sym" > "$PAGES/fsub2gb/fsub2.sym"
cd "$PAGES"
git add fsub2gb
git add fsub2/fsub2.gbc fsub2/fsub2.sym fsub2/fsub2-fresh.gbc fsub2/fsub2-fresh.sym
git add fsub2/fsub2-gb.gbc fsub2/fsub2-gb.sym
for f in "$HERE"/web/*; do git add "fsub2/$(basename "$f")"; done
if git diff --cached --quiet; then echo "nothing changed"; exit 0; fi
git commit -q -m "Update fsub2 ($(git -C "$HERE" rev-parse --short HEAD))"
if (( PUSH )); then git push -q; echo "pushed -> https://$(basename "$PAGES")/fsub2/"; else echo "committed, not pushed"; fi
