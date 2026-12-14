#!/usr/bin/env bash
# Build fsub2 and publish it to the Pages repo's fsub/ folder: https://<pages>/fsub/ (since 2026-12-06;
# fsub2/ there is a page that sends visitors on to fsub/, and the first game, the F-Sub Prototype, is at fsub0/).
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
mkdir -p "$PAGES/fsub"
cp "$HERE"/web/* "$PAGES/fsub/"
for name in fsub2 fsub2-fresh; do
  cp "$HERE/build/fsub2.gb" "$PAGES/fsub/$name.gbc"
  grep -v '\.' "$HERE/build/fsub2.sym" > "$PAGES/fsub/$name.sym"
done
# the original Game Boy's build: the page plays it as ?build=gb, and its download link there
# saves it as fsub.gb (the page offers the Color ROM, fsub.gbc, beside it)
cp "$HERE/build/dmg/fsub2.gb" "$PAGES/fsub/fsub2-gb.gbc"
grep -v '\.' "$HERE/build/dmg/fsub2.sym" > "$PAGES/fsub/fsub2-gb.sym"
# The downloads, under the names of what they are (the link's address is what a player sees)
cp "$HERE/build/fsub2.gb" "$PAGES/fsub/fsub.gbc"
cp "$HERE/build/dmg/fsub2.gb" "$PAGES/fsub/fsub.gb"
# ... and as a page of its own, https://<pages>/fsubgb/: the same player, that ROM its default
mkdir -p "$PAGES/fsubgb"
cp "$HERE"/web/* "$PAGES/fsubgb/"
cp "$HERE/build/dmg/fsub2.gb" "$PAGES/fsubgb/fsub2.gbc"
grep -v '\.' "$HERE/build/dmg/fsub2.sym" > "$PAGES/fsubgb/fsub2.sym"
cd "$PAGES"
git add fsubgb
git add fsub/fsub2.gbc fsub/fsub2.sym fsub/fsub2-fresh.gbc fsub/fsub2-fresh.sym
git add fsub/fsub2-gb.gbc fsub/fsub2-gb.sym fsub/fsub.gbc fsub/fsub.gb
for f in "$HERE"/web/*; do git add "fsub/$(basename "$f")"; done
if git diff --cached --quiet; then echo "nothing changed"; exit 0; fi
git commit -q -m "Update fsub ($(git -C "$HERE" rev-parse --short HEAD))"
if (( PUSH )); then git push -q; echo "pushed -> https://$(basename "$PAGES")/fsub/"; else echo "committed, not pushed"; fi
