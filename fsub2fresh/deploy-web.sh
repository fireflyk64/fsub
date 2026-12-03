#!/usr/bin/env bash
# Build fsub2fresh and publish its ROM as the one the fsub2 page plays: https://<pages>/fsub2/
# (fsub2.gbc and .sym, and the same again as fsub2-fresh.* so ?build=fresh links still work;
# nothing else there is touched).  The old 30 Hz fsub2 is ?build=old (../fsub2/deploy-web.sh).
# The page's records, ghosts and lobby need fsub2's symbols and stay off for this ROM until
# it has them.
# usage: ./deploy-web.sh [--no-push] [pages-repo-dir]
set -euo pipefail
PUSH=1
if [[ "${1:-}" == "--no-push" ]]; then PUSH=0; shift; fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PAGES="$(cd "${1:-${PAGES_DIR:-$HERE/../../fireflyk64.github.io}}" && pwd)"
[[ -d "$PAGES/.git" ]] || { echo "not a git checkout: $PAGES" >&2; exit 1; }
make -C "$HERE" >/dev/null
git -C "$PAGES" pull --rebase -q
for name in fsub2 fsub2-fresh; do
  cp "$HERE/build/fsub2.gb" "$PAGES/fsub2/$name.gbc"
  grep -v '\.' "$HERE/build/fsub2.sym" > "$PAGES/fsub2/$name.sym"
done
cd "$PAGES"
git add fsub2/fsub2.gbc fsub2/fsub2.sym fsub2/fsub2-fresh.gbc fsub2/fsub2-fresh.sym
if git diff --cached --quiet; then echo "nothing changed"; exit 0; fi
git commit -q -m "fsub2: the page's ROM is the fresh build ($(git -C "$HERE" rev-parse --short HEAD))"
if (( PUSH )); then git push -q; echo "pushed -> https://$(basename "$PAGES")/fsub2/"; else echo "committed, not pushed"; fi
