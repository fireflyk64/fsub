# The demo cartridges

`make demo` builds two ROMs that drive a race themselves, for filming on real hardware (a Miyoo Mini, a
flash cart) without having to play it well:

- `build/rom/fsub2-demo.gbc`: the Game Boy Color, 60 pictures a second
- `build/rom/fsub2-demo.gb`: the original Game Boy, 30 pictures a second

The menu says `DEMO` where the normal game says `BUILD`. Pick COLOUR (the time of day, or OFF for grey) and
ENGINE as usual, then press Start. TRACK, CAR and RIVALS are fixed to the race that was planned: NEO CITY,
the ARROW, RIVALS EASY. While the demo drives, the pad does nothing. After the flag the car speeds off, the
camera rolls to a stop, and the place drops into the sky. The pad then works again: Start runs the same race
again (in colour, at the next time of day), and Select goes to the menu.

## Where the keys come from

`gbc-keys.bin` and `dmg-keys.bin` are the keys a planner bot chose, one entry for each step of the game
(`makingfsub/video/race.cjs`: `plan` drives the game in an emulator from save states, and `keys` replays the plan
and records what the game read at each step, as (keys, steps) pairs ending with a 0 count). They are replayed at
the step, not the frame, so the race is the same whether a picture takes one frame or more. Start clears all of
the race's memory, so a race is the same from whatever moment Start is pressed.

To check a demo cartridge against its plan, run it in the emulator with no keys and compare every frame:

```sh
cd ../makingfsub/video
node race.cjs play race-plan.json /tmp/plan 0                          # the plan, on the normal ROM
ROM=../../fsub2/build/demo/fsub2.gb node race.cjs play nokeys.json /tmp/demo 0
# (nokeys.json: {"env":{},"keys":[["",6900]]}; then compare the two states.json, frame by frame)
```

Any change to the game that changes the race (its physics, its rivals, how long a frame's work takes on the
original Game Boy) means re-recording the keys, or re-planning if the old keys no longer win.
