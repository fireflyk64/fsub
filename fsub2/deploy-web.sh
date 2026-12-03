#!/usr/bin/env bash
# Build fsub2 and publish it plus its browser player to <pages-repo>/fsub2/ (next to fsub's,
# which ../deploy-web.sh publishes to <pages-repo>/fsub/).
# Only that subfolder is ever touched; other folders in the Pages repo are left alone.
#
# usage: ./deploy-web.sh [--no-push] [pages-repo-dir]
#   pages-repo-dir defaults to ../../fireflyk64.github.io (or $PAGES_DIR)
#   MAIN="BORDER=2 VANISH=87"   the build the page plays (fsub2.gbc)
#   The other builds are published beside it, for the page's ?build=NAME: fsub2-NAME.gbc
#   (b0v70: BORDER=0 VANISH=70, and so on: the Makefile's options).
# needs: rgbds (rgbasm/rgblink/rgbfix) on PATH, python3, make, git with push access.
set -euo pipefail

PUSH=1
if [[ "${1:-}" == "--no-push" ]]; then PUSH=0; shift; fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PAGES="$(cd "${1:-${PAGES_DIR:-$HERE/../../fireflyk64.github.io}}" && pwd)"
DEST="$PAGES/fsub2"
MAIN="${MAIN:-BORDER=2 VANISH=87}"

[[ -d "$PAGES/.git" ]] || { echo "not a git checkout: $PAGES" >&2; exit 1; }
command -v rgbasm >/dev/null || { echo "rgbasm not found: install rgbds (e.g. sudo apt install rgbds)" >&2; exit 1; }

OUT="$(mktemp -d)"; trap 'rm -rf "$OUT"' EXIT
build() {   # build NAME OPTIONS...: the ROM and its symbols into $OUT
  local name="$1"; shift
  make -C "$HERE" "$@" fzero.gb >/dev/null
  [[ -s "$HERE/fzero.gb" ]] || { echo "build produced no ROM ($*)" >&2; exit 1; }
  cp "$HERE/fzero.gb" "$OUT/$name.gbc"; cp "$HERE/fzero.sym" "$OUT/$name.sym"
}
echo "== build ROMs"
for b in 0 1 2; do for v in 70 87; do build "fsub2-b${b}v${v}" BORDER=$b VANISH=$v FARON=0 PHYS=60; done; done
build fsub2-nofar $MAIN FARON=0 PHYS=60   # (?build=nofar: the far end of a short walk straight on)
build fsub2-p30 $MAIN FARON=1 PHYS=30     # (?build=p30: the car driven 30 times a second)
build fsub2-far $MAIN FARON=1 PHYS=60     # (?build=far: what the page plays now; old links work)
build fsub2 $MAIN FARON=1 PHYS=60    # (last: the tree is left built as the page's)

echo "== update $DEST"
git -C "$PAGES" pull --rebase -q
mkdir -p "$DEST"
find "$DEST" -maxdepth 1 \( -name 'fsub2*.gbc' -o -name 'fsub2*.sym' \) ! -name 'fsub2-fresh.*' -delete   # (fsub2fresh publishes its own)
cp "$HERE"/web/* "$DEST"/
cp "$OUT"/* "$DEST"/

cd "$PAGES"
git add fsub2
if git diff --cached --quiet; then echo "nothing changed; site already up to date"; exit 0; fi
git commit -q -m "Update fsub2 ($(git -C "$HERE" rev-parse --short HEAD))"
git --no-pager show --stat --format=%s HEAD | tail -8
if (( PUSH )); then git push; echo "pushed -> https://$(basename "$PAGES")/fsub2/"; else echo "committed, not pushed (--no-push)"; fi
