#!/usr/bin/env bash
# Every test of the web pages (web/), before they go online: the keys and the split screen on both
# ROMs, and two browsers linked through a local lobby.  Prints a line each, and what failed.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
bad=0
t() { local name="$1" out; shift; out="$("$@" 2>&1)"; if grep -q "^all ok" <<<"$out"; then echo "ok   $name"; else bad=1; echo "FAIL $name"; grep -E "FAIL|rror" <<<"$out" || tail -5 <<<"$out"; fi; }
t "keys, Color" env TEST=keys-test.mjs PORT=8051 "$HERE/split-test.sh"
t "keys, original Game Boy" env TEST=keys-test.mjs QUERY="?build=gb" PORT=8052 "$HERE/split-test.sh"
t "touch, Color" env TEST=touch-test.mjs PORT=8056 "$HERE/split-test.sh"
t "touch, original Game Boy" env TEST=touch-test.mjs QUERY="?build=gb" PORT=8057 "$HERE/split-test.sh"
t "split screen, Color" env PORT=8053 "$HERE/split-test.sh"
t "split screen, original Game Boy" env QUERY="?build=gb" PORT=8054 "$HERE/split-test.sh"
t "two browsers, linked" env PORT=8055 "$HERE/web-link-test.sh"
exit $bad
