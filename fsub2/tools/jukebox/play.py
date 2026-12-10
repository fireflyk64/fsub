#!/usr/bin/env python3
"""Build a one-song ROM for a .uge and record what the Game Boy plays (PyBoy) to a WAV.

usage: play.py SONG.uge OUT.wav SECONDS [--mute N,...]   (run from fsub2/; needs rgbds, the .venv's PyBoy)
--mute 2 leaves out channel 2, as the game does when the engine note is on.
"""
import os, subprocess, sys, tempfile, wave
import numpy as np
from pyboy import PyBoy

here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(os.path.dirname(here))
song, out, secs = sys.argv[1], sys.argv[2], float(sys.argv[3])
mute = [int(c) for c in sys.argv[sys.argv.index("--mute") + 1].split(",")] if "--mute" in sys.argv else []
tmp = tempfile.mkdtemp()
run = lambda *a: subprocess.run(a, check=True, cwd=root)
run(sys.executable, "tools/uge.py", song, f"{tmp}/song.asm", "--name", "SONG", "--bank", "1")
run("rgbasm", "-I", ".", "-I", "include", "-o", f"{tmp}/song.o", f"{tmp}/song.asm")
run("rgbasm", "-I", ".", "-I", "include", "-o", f"{tmp}/drv.o", "src/hUGEDriver.asm")
run("rgbasm", "-I", ".", "-I", "include", "-o", f"{tmp}/jb.o", "tools/jukebox/jukebox.asm")
run("rgblink", "-n", f"{tmp}/jb.sym", "-o", f"{tmp}/jb.gb", f"{tmp}/jb.o", f"{tmp}/drv.o", f"{tmp}/song.o")
run("rgbfix", "-v", "-m", "MBC5", "-p", "0xFF", "-t", "JUKEBOX", f"{tmp}/jb.gb")
pb = PyBoy(f"{tmp}/jb.gb", window="null", sound_emulated=True, sound_sample_rate=48000, cgb=False)
sym = {l.split()[1]: int(l.split()[0].split(":")[-1], 16) for l in open(f"{tmp}/jb.sym") if l.strip() and l[:1] != ";"}
mask = sum(1 << (c - 1) for c in mute)    # hUGE's mute_channels, as the game's hUGE_mute_channel sets it
chunks = []
frames = int(secs * 59.7275)
pb.memory[sym["wPlaying"]] = 0
while not pb.memory[sym["wPlaying"]]:      # the boot ROM runs first (and chimes): leave it out
    pb.tick(1, False, True)
    pb.sound.ndarray
for f in range(frames):
    pb.tick(1, False, True)
    if mask:
        pb.memory[sym["mute_channels"]] = mask
    chunks.append(np.array(pb.sound.ndarray).copy())
pb.stop(save=False)
a = np.concatenate(chunks).reshape(-1, 2).astype(np.float32)
a = (a - a.mean(axis=0)) * 500
a[:240] *= np.linspace(0, 1, 240)[:, None]   # 5 ms in, so the first sample does not click
a = np.clip(a, -32000, 32000).astype(np.int16)
with wave.open(out, "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000); w.writeframes(a.tobytes())
print(out, len(a) / 48000, "s")
