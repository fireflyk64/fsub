#!/usr/bin/env bash
# Publish the NES page to the Pages repo's fsub/nes/: https://<pages>/fsub/nes/ (the MMC5 game,
# one or two players, and the MMC3 one, in Mesen compiled to WebAssembly: web/, tools/mesenweb).
# Builds both ROMs (make, make solo) and stages the page with tools/mesenweb/stage.sh.  The
# emulator itself (web/mesen.js, mesen.wasm) is in the repository: tools/mesenweb/build.sh
# makes it again.  Nothing outside fsub/nes/ is touched.
# usage: ./deploy-web.sh [--no-push] [pages-repo-dir]
#   pages-repo-dir defaults to ../../fireflyk64.github.io (or $PAGES_DIR)
#   PY (a python3 with numpy and Pillow; default ../.venv/bin/python3) and TOOLS as for make
set -euo pipefail
PUSH=1
if [[ "${1:-}" == "--no-push" ]]; then PUSH=0; shift; fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PAGES="$(cd "${1:-${PAGES_DIR:-$HERE/../../fireflyk64.github.io}}" && pwd)"
[[ -d "$PAGES/.git" ]] || { echo "not a git checkout: $PAGES" >&2; exit 1; }
PY="${PY:-$HERE/../.venv/bin/python3}"
make -C "$HERE" PY="$PY" >/dev/null
make -C "$HERE" PY="$PY" solo >/dev/null
git -C "$PAGES" pull --rebase -q
"$HERE/tools/mesenweb/stage.sh" "$PAGES/fsub/nes"
cd "$PAGES"
git add fsub/nes
if git diff --cached --quiet; then echo "nothing changed"; exit 0; fi
git commit -q -m "Update fsub/nes ($(git -C "$HERE" rev-parse --short HEAD))"
if (( PUSH )); then git push -q; echo "pushed -> https://$(basename "$PAGES")/fsub/nes/"; else echo "committed, not pushed"; fi
