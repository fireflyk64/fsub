#!/usr/bin/env bash
# Everything the video's build reads, from a planned race (race.cjs plan): the race replayed in grey and in each
# hour, the original Game Boy's replay, one frame taken apart for the figures, the music bed, the figures.
# usage: ./make.sh RACE.json [DMG.json]   (then python3 build.py)
#   DMG.json: a race planned on the original Game Boy's ROM (ROM=../../fsub2/build/dmg/fsub2.gb node race.cjs plan ...):
#   the Color race's keys drift off its line there after a few seconds
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
PLAN=$(realpath "$1")
C=${FSUBVID_CACHE:-$HOME/.cache/fsubvideo}
mkdir -p "$C/race" "$C/dump"
cp "$PLAN" "$C/race.json"
for c in 0 1 2 3 4; do node race.cjs play "$C/race.json" "$C/race/c$c" $c > "$C/race/c$c.log" 2>&1 & done
DMG=$(realpath "${2:-$1}")
ROM=../../fsub2/build/dmg/fsub2.gb node race.cjs play "$DMG" "$C/race/dmg" 0 > "$C/race/dmg.log" 2>&1 &
# the bed under the explanation: GOLD WIND's song, no rivals, the engine note off, the car left on the grid
echo '{"env":{"TRACK":"2","LEVEL":"0"},"keys":[["",25000]]}' > "$C/idle.json"
ENGINE=1 node race.cjs play "$C/idle.json" "$C/music" 0 > "$C/music.log" 2>&1 &
wait
tail -n 1 "$C"/race/c0.log
ln -sfn c0 "$C/race/grey"
# the frame for the figures: in laps 2-3, the most rivals in sight (ties: the earliest)
F=$(python3 -c "
import json; s = json.load(open('$C/race/c0/states.json'))
ok = [x for x in s if x['lap'] >= 2 and x['st'] == 0 and not x['air']]
print(max(ok, key=lambda x: (x['seen'], -x['f']))['f'] + 1)")
echo "figures from frame $F"
for c in 0 1 2 3 4; do node race.cjs dump "$C/race.json" "$C/dump/c$c" "$F" $c > /dev/null 2>&1 & done
wait
python3 vfigs.py
