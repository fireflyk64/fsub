#!/usr/bin/env bash
# Build fsub2fresh and publish its ROM beside fsub2's on the Pages site, as another build of
# the same page: https://<pages>/fsub2/?build=fresh  (fsub2-fresh.gbc and .sym; nothing else
# there is touched).  The page's records, ghosts and lobby need fsub2's symbols and stay off
# for this build until it has them.
# usage: ./deploy-web.sh [--no-push] [pages-repo-dir]
set -euo pipefail
PUSH=1
if [[ "${1:-}" == "--no-push" ]]; then PUSH=0; shift; fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PAGES="$(cd "${1:-${PAGES_DIR:-$HERE/../../fireflyk64.github.io}}" && pwd)"
[[ -d "$PAGES/.git" ]] || { echo "not a git checkout: $PAGES" >&2; exit 1; }
make -C "$HERE" >/dev/null
git -C "$PAGES" pull --rebase -q
cp "$HERE/build/fsub2.gb" "$PAGES/fsub2/fsub2-fresh.gbc"
grep -v '\.' "$HERE/build/fsub2.sym" > "$PAGES/fsub2/fsub2-fresh.sym"
cd "$PAGES"
git add fsub2/fsub2-fresh.gbc fsub2/fsub2-fresh.sym
if git diff --cached --quiet; then echo "nothing changed"; exit 0; fi
git commit -q -m "fsub2: the fresh build ($(git -C "$HERE" rev-parse --short HEAD)), at ?build=fresh"
if (( PUSH )); then git push -q; echo "pushed -> https://$(basename "$PAGES")/fsub2/?build=fresh"; else echo "committed, not pushed"; fi
