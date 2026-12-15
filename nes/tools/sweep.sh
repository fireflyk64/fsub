#!/bin/sh
# How much room the line interrupt's writes have: the ROM built with them 0, 2, 3 ... cycles
# after the earliest the handler can make them, and the picture checked at each.
# usage: tools/sweep.sh [FROM] [TO]     (PY=python3 with numpy)
cd "$(dirname "$0")/.." || exit 1
PY=${PY:-python3}
for n in $(seq "${1:-0}" "${2:-20}"); do
    [ "$n" = 1 ] && continue
    make -s PY="$PY" OUT=build/sweep/$n AFLAGS="-D IRQ_DELAY=$n" >/dev/null 2>&1 || exit 1
    printf 'delay %2d: ' "$n"
    (cd tools && "$PY" check.py ../build/sweep/$n/fsub.nes 12 0 | tail -1 | cut -c1-60)
done
