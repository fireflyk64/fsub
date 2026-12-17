#!/usr/bin/env bash
# The NES page (web/index.html) in headless Chrome: stages the site as deploy-web.sh publishes
# it (tools/mesenweb/stage.sh), serves it, and runs tools/mesenweb/page-test.mjs.
# usage: tools/mesenweb/page-test.sh       (ok/FAIL lines; screenshots in $OUT)
# needs: python3, node, playwright ($PLAYWRIGHT_DIR: a folder whose node_modules has it),
#        google-chrome ($CHROME), the ROMs built (make, make solo) and web/mesen.wasm.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PW="${PLAYWRIGHT_DIR:-$HOME/dev/dosbox3d/build-web/playwright}"
PORT="${PORT:-8031}"
OUT="${OUT:-$(mktemp -d)}"
SITE="$OUT/site"
"$HERE/stage.sh" "$SITE/nes"
python3 -m http.server "$PORT" --bind 127.0.0.1 --directory "$SITE" >"$OUT/http.log" 2>&1 &
HTTP_PID=$!
trap 'kill $HTTP_PID 2>/dev/null || true' EXIT
for _ in $(seq 50); do curl -sf "http://127.0.0.1:$PORT/nes/" >/dev/null && break; sleep 0.2; done
PLAYWRIGHT_DIR="$PW" SHOT_DIR="$OUT" node "$HERE/page-test.mjs" "http://localhost:$PORT/nes/"
echo "screenshots: $OUT"
