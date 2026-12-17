#!/usr/bin/env python3
"""Run a ROM headless in Mesen (its libretro core: cycle-accurate PPU and MMC5).

    from nesrun import Nes
    nes = Nes("build/fsub.nes"); nes.run(60); nes.frame -> 240 x 256 x 3 array; nes.ram[...]
    nes.sound = []; nes.run(600); nes.wav("out.wav")     the sound of those frames (or
    nes.samples() -> n x 2 int16 array, nes.rate a second)
usage: nesrun.py ROM FRAMES OUT.png [more frame numbers to save as OUT-n.png]
MESEN_CORE names the core (default ~/dev/nes-tools/Mesen/Libretro/mesen_libretro.so).
"""
import ctypes as C
import os
import sys

import numpy as np

CORE = os.environ.get("MESEN_CORE", os.path.expanduser("~/dev/nes-tools/Mesen/Libretro/mesen_libretro.so"))


class GameInfo(C.Structure):
    _fields_ = [("path", C.c_char_p), ("data", C.c_void_p), ("size", C.c_size_t), ("meta", C.c_char_p)]


class Variable(C.Structure):
    _fields_ = [("key", C.c_char_p), ("value", C.c_char_p)]


ENV = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
VIDEO = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
AUDIO = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
BATCH = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
POLL = C.CFUNCTYPE(None)
STATE = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)


class Nes:
    def __init__(self, rom, options=None, *, inspect_split=False):
        self.options = {"mesen_ramstate": b"All 0s (Default)", "mesen_overscan_horizontal": b"None",
                        "mesen_overscan_vertical": b"None", "mesen_ntsc_filter": b"Disabled"}
        self.options.update(options or {})
        self.frame = None
        self.pad = 0
        self.fmt = 0
        self.sysdir = C.create_string_buffer(os.path.dirname(CORE).encode())
        self.lib = lib = C.CDLL(CORE)
        self.sound = None                               # a list: the sound is kept in it
        self._cb = (ENV(self._env), VIDEO(self._video), AUDIO(self._sample),
                    BATCH(self._batch), POLL(lambda: None), STATE(self._state))
        lib.retro_set_environment(self._cb[0])
        lib.retro_init()
        lib.retro_set_video_refresh(self._cb[1])
        lib.retro_set_audio_sample(self._cb[2])
        lib.retro_set_audio_sample_batch(self._cb[3])
        lib.retro_set_input_poll(self._cb[4])
        lib.retro_set_input_state(self._cb[5])
        self._data = open(rom, "rb").read()
        # Mesen libretro only exposes battery RAM. For tests that inspect
        # player two directly, request its legacy MMC5 64 KiB RAM superset
        # in memory. Bank 4 is then accessible at offset $8000. Never
        # change the file or the bytes mapped into the console.
        if inspect_split and self._data[6:11] == bytes((0x52, 8, 0, 0, 0x77)):
            self._data = self._data[:7] + bytes(4) + self._data[11:]
        info = GameInfo(rom.encode(), C.cast(C.c_char_p(self._data), C.c_void_p), len(self._data), None)
        lib.retro_load_game.argtypes = [C.POINTER(GameInfo)]
        lib.retro_load_game.restype = C.c_bool
        if not lib.retro_load_game(C.byref(info)):
            raise RuntimeError("the core refused " + rom)
        lib.retro_get_memory_data.restype = C.c_void_p
        lib.retro_get_memory_size.restype = C.c_size_t
        av = (C.c_double * 16)()                        # retro_system_av_info: 5 unsigned and
        lib.retro_get_system_av_info(av)                # a float, then fps, sample_rate
        self.fps, self.rate = av[3], int(round(av[4]))
        self.ram = (C.c_uint8 * lib.retro_get_memory_size(2)).from_address(lib.retro_get_memory_data(2))
        # the cartridge's work RAM ($6000-$7FFF; the header says it has a battery, so the core
        # hands it out)
        n = lib.retro_get_memory_size(0)
        if inspect_split and n < 0xA000:
            raise RuntimeError("Mesen did not expose MMC5 RAM bank 4 for inspection")
        self.wram = (C.c_uint8 * n).from_address(lib.retro_get_memory_data(0)) if n else None

    def _env(self, cmd, data):
        if cmd == 10:                                   # SET_PIXEL_FORMAT
            self.fmt = C.cast(data, C.POINTER(C.c_int))[0]
            return True
        if cmd == 9:                                    # GET_SYSTEM_DIRECTORY
            C.cast(data, C.POINTER(C.c_char_p))[0] = C.cast(self.sysdir, C.c_char_p)
            return True
        if cmd == 15:                                   # GET_VARIABLE
            var = C.cast(data, C.POINTER(Variable))[0]
            val = self.options.get(var.key.decode())
            if val is None:                             # (an option not given: say so, or the
                C.cast(data, C.POINTER(Variable))[0].value = None   # core reads what was on its stack)
                return False
            self._keep = C.create_string_buffer(val)
            C.cast(data, C.POINTER(Variable))[0].value = C.cast(self._keep, C.c_char_p)
            return True
        if cmd == 31:                                   # GET_SAVE_DIRECTORY
            C.cast(data, C.POINTER(C.c_char_p))[0] = C.cast(self.sysdir, C.c_char_p)
            return True
        return False

    def _video(self, data, w, h, pitch):
        if not data:
            return
        assert self.fmt == 1, "XRGB8888 expected"
        a = np.ctypeslib.as_array(C.cast(data, C.POINTER(C.c_uint8)), (h, pitch))
        a = a[:, :w * 4].reshape(h, w, 4)
        self.frame = a[:, :, 2::-1].copy()

    def _sample(self, left, right):
        if self.sound is not None:
            self.sound.append(np.array([[left, right]], dtype=np.int16))

    def _batch(self, data, frames):
        if self.sound is not None and data and frames:
            a = np.ctypeslib.as_array(C.cast(data, C.POINTER(C.c_int16)), (frames, 2))
            self.sound.append(a.copy())
        return frames

    def samples(self):
        """the sound kept so far: n x 2 int16"""
        return np.concatenate(self.sound) if self.sound else np.zeros((0, 2), np.int16)

    def wav(self, path):
        import wave
        with wave.open(path, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(self.rate)
            w.writeframes(self.samples().tobytes())

    def _state(self, port, device, index, ident):
        if device != 1:
            return 0
        return (self.pad >> ident) & 1 if port == 0 else (getattr(self, "pad2", 0) >> ident) & 1 if port == 1 else 0

    def labels(self, path):
        """Read ld65's label file: self.sym[name] = address."""
        self.sym = {}
        for line in open(path):
            p = line.split()
            if len(p) == 3 and p[0] == "al":
                self.sym[p[2].lstrip(".")] = int(p[1], 16)
        return self.sym

    def _mem(self, a):
        return (self.wram, a - 0x6000) if a >= 0x6000 else (self.ram, a)

    def peek(self, name, n=1, off=0):
        """n bytes of a variable (a label, or an address): an int for one, else bytes."""
        mem, a = self._mem((self.sym[name] if isinstance(name, str) else name) + off)
        return mem[a] if n == 1 else bytes(mem[a:a + n])

    def poke(self, name, *values, off=0):
        mem, a = self._mem((self.sym[name] if isinstance(name, str) else name) + off)
        for i, v in enumerate(values):
            mem[a + i] = v & 255

    def start(self, **menu):
        """From power-on: through the menu into a race (wTrack=..., wCar=..., wLevel=... first)."""
        self.run(20)
        for name, v in menu.items():
            self.poke(name, v)
        self.pad = 1 << 3
        self.run(3)
        self.pad = 0
        self.run(30)

    def run(self, frames=1):
        for _ in range(frames):
            self.lib.retro_run()

    def save(self, path, scale=2):
        from PIL import Image
        im = Image.fromarray(self.frame)
        im.resize((im.width * scale, im.height * scale), Image.NEAREST).save(path)


if __name__ == "__main__":
    nes = Nes(sys.argv[1])
    out = sys.argv[3]
    marks = sorted(int(v) for v in sys.argv[4:])
    for f in range(1, int(sys.argv[2]) + 1):
        nes.run()
        if f in marks:
            nes.save(out.replace(".png", f"-{f}.png"))
    nes.save(out)
    print("frame", nes.frame.shape, "ram", len(nes.ram))
