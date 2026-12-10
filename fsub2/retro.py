#!/usr/bin/env python3
"""Two-player link play in an installed emulator, with no web page: RetroArch with its SameBoy
core, which runs two Game Boy Colors side by side in one window with a link cable between
them and a set of keys for each player.

    ./retro.py                  the Color game (build/link/fsub2.gb if it is built, else build/fsub2.gb)
    ./retro.py --gb             the original Game Boy's build (build/dmg/fsub2.gb)
    ./retro.py ROM              another copy of the ROM (a downloaded fsub.gbc, say)
    ./retro.py --fullscreen
    ./retro.py --retroarch PATH --core PATH/sameboy_libretro.so     when they are not found

Needs RetroArch (retroarch.com, or a package: `apt install retroarch`, `brew install --cask
retroarch`, flatpak org.libretro.RetroArch) and its SameBoy core (in RetroArch: Online Updater,
Core Downloader, "Nintendo - Game Boy / Color (SameBoy)"; or the package libretro-sameboy).
It runs on a configuration of its own, written to a temporary folder: your own RetroArch
settings are neither used nor changed.

Keys          player 1      player 2
  steer       Left Right    A D
  accelerate  Up            W
  brake       Down          S
  boost       Enter         Tab
  Start       Right Shift   Q
  Select      Right Ctrl    E
F: fullscreen.  Esc: quit.

In the menu, Down (S) moves to the next line (round and round), Left and Right (A D) change
it, and accelerate starts.  `make link` builds a ROM whose menu starts at MODE LINK; with the
ordinary ROM both players set MODE to LINK first.  Then both accelerate out of the menu, and
either presses Start: that Game Boy calls the other (its TRACK and RIVALS count), and the race
begins on both.  After a race, Start is the same race again; Select and Start together is
the menu.  The sound is player 1's Game Boy.
"""
import argparse, glob, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
FLATPAK = "org.libretro.RetroArch"
CORE_NAMES = ["sameboy_libretro.so", "sameboy_libretro.dylib", "sameboy_libretro.dll"]
CORE_DIRS = ["~/.config/retroarch/cores", "~/.local/share/libretro/cores", "~/.local/lib/libretro",
             "~/.var/app/org.libretro.RetroArch/config/retroarch/cores",
             "~/snap/retroarch/current/.config/retroarch/cores",
             "~/Library/Application Support/RetroArch/cores",
             "/usr/lib/libretro", "/usr/lib64/libretro", "/usr/lib/x86_64-linux-gnu/libretro", "/usr/lib/aarch64-linux-gnu/libretro",
             "/usr/local/lib/libretro", "/opt/homebrew/lib/libretro",
             "~/AppData/Roaming/RetroArch/cores", "C:/RetroArch-Win64/cores", "C:/RetroArch/cores"]
APPS = ["/Applications/RetroArch.app/Contents/MacOS/RetroArch", "C:/RetroArch-Win64/retroarch.exe", "C:/RetroArch/retroarch.exe",
        "~/AppData/Roaming/RetroArch/retroarch.exe"]

# The Game Boy's buttons as RetroArch's: B is the gas, the d-pad's Up the boost and Down the
# brake (src/drive.asm).  A (the other brake) is left unbound.
PLAYERS = [dict(left="left", right="right", b="up", down="down", up="enter", start="rshift", select="rctrl"),
           dict(left="a", right="d", b="w", down="s", up="tab", start="q", select="e")]
BUTTONS = ["a", "b", "x", "y", "l", "r", "l2", "r2", "l3", "r3", "start", "select", "up", "down", "left", "right", "turbo"]
# Hotkeys that would sit under a player's fingers, or end the race by accident.
NO_HOTKEYS = ["hold_slowmotion", "toggle_slowmotion", "hold_fast_forward", "toggle_fast_forward", "rewind", "reset", "pause_toggle",
              "frame_advance", "save_state", "load_state", "state_slot_increase", "state_slot_decrease", "shader_next", "shader_prev",
              "shader_toggle", "movie_record_toggle", "cheat_toggle", "cheat_index_plus", "cheat_index_minus", "audio_mute",
              "volume_up", "volume_down", "grab_mouse_toggle", "game_focus_toggle", "osk_toggle", "netplay_game_watch",
              "netplay_player_chat", "fps_toggle", "screenshot", "desktop_menu_toggle", "close_content", "ai_service", "streaming_toggle",
              "recording_toggle", "overlay_next", "disk_eject_toggle", "disk_next", "disk_prev", "runahead_toggle", "preempt_toggle",
              "vrr_runloop_toggle", "statistics_toggle", "netplay_ping_toggle", "netplay_host_toggle", "netplay_fade_chat_toggle",
              "replay_slot_increase", "replay_slot_decrease", "play_replay", "record_replay", "halt_replay", "send_debug_info", "enable_hotkey"]


def find_retroarch():
    """The command that starts RetroArch, and whether it is the flatpak (which sees little of the disk)."""
    exe = shutil.which("retroarch") or shutil.which("RetroArch")
    if exe:
        return [exe], False
    for p in APPS:
        p = os.path.expanduser(p)
        if os.path.exists(p):
            return [p], False
    if shutil.which("flatpak") and subprocess.run(["flatpak", "info", FLATPAK], capture_output=True).returncode == 0:
        return ["flatpak", "run", "--filesystem=host", FLATPAK], True
    return None, False


def find_core(retroarch):
    dirs = [os.path.expanduser(d) for d in CORE_DIRS]
    if retroarch:   # (a portable copy keeps its cores beside the program)
        dirs.insert(0, os.path.join(os.path.dirname(os.path.realpath(retroarch[0])), "cores"))
    for d in dirs:
        for n in CORE_NAMES:
            if os.path.exists(os.path.join(d, n)):
                return os.path.join(d, n)
    return None


# SameBoy's own boot ROM turns a Color game into an original Game Boy's (which this game cannot
# run as: a garbled picture) when a direction is held while its logo plays, and two players
# sitting down at the keys do hold them.  So the Color consoles get this boot ROM instead, which
# shows nothing and hands over at once, as a Game Boy Color leaves things: Color mode, sprites
# in the order of the list, A = $11.
BOOT = bytes([0x31, 0xFE, 0xFF,         # ld sp, $FFFE
              0x3E, 0x80, 0xE0, 0x4C,   # ld a, $80 / ldh [rKEY0], a    Color mode
              0xAF, 0xE0, 0x6C,         # xor a / ldh [rOPRI], a        sprite priority by the list
              0x01, 0x00, 0x00,         # ld bc, $0000
              0x11, 0x56, 0xFF,         # ld de, $FF56
              0x21, 0x0D, 0x00,         # ld hl, $000D
              0x3E, 0x11,               # ld a, $11                     "a Game Boy Color"
              0xC3, 0xFE, 0x00])        # jp $00FE
BOOT = BOOT + bytes(0xFE - len(BOOT)) + bytes([0xE0, 0x50]) + bytes(0x900 - 0x100)   # $00FE: ldh [$FF50], a; the game is next


def config(folder, fullscreen, colour):
    opts = os.path.join(folder, "core-options.opt")
    model = "Game Boy Color" if colour else "Auto"   # (Auto: an original Game Boy for its ROM)
    if colour:
        with open(os.path.join(folder, "cgb_boot.bin"), "wb") as f:   # (the core looks in the system folder)
            f.write(BOOT)
    with open(opts, "w") as f:
        f.write('sameboy_link = "enabled"\n'
                'sameboy_screen_layout = "left-right"\n'
                'sameboy_audio_output = "Game Boy #1"\n'       # one song: player 1's
                f'sameboy_model_1 = "{model}"\nsameboy_model_2 = "{model}"\n'
                'sameboy_color_correction_mode_1 = "emulate hardware"\nsameboy_color_correction_mode_2 = "emulate hardware"\n'
                'sameboy_high_pass_filter_mode_1 = "accurate"\nsameboy_high_pass_filter_mode_2 = "accurate"\n')
    lines = {
        "config_save_on_exit": "false", "global_core_options": "true", "core_options_path": opts,
        "game_specific_options": "false", "auto_overrides_enable": "false", "auto_remaps_enable": "false",
        "savefile_directory": folder, "savestate_directory": folder, "screenshot_directory": folder, "system_directory": folder,
        "savestate_auto_save": "false", "savestate_auto_load": "false", "pause_nonactive": "false", "menu_pause_libretro": "false",
        "video_fullscreen": "true" if fullscreen else "false", "video_windowed_fullscreen": "true",
        "video_scale_integer": "true", "video_smooth": "false", "video_vsync": "true", "video_font_enable": "false",
        "video_window_save_positions": "false", "video_scale": "4.0",
        "input_autodetect_enable": "true", "input_max_users": "2", "notification_show_autoconfig": "false",
        "input_exit_emulator": "escape", "input_toggle_fullscreen": "f", "input_menu_toggle": "f1", "quit_press_twice": "false",
    }
    for i, keys in enumerate(PLAYERS):
        for b in BUTTONS:
            lines[f"input_player{i + 1}_{b}"] = keys.get(b, "nul")
    for h in NO_HOTKEYS:
        lines["input_" + h] = "nul"
    path = os.path.join(folder, "retroarch.cfg")
    with open(path, "w") as f:
        f.writelines(f'{k} = "{v}"\n' for k, v in lines.items())
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rom", nargs="?", help="the ROM to play (default: this folder's build)")
    ap.add_argument("--gb", action="store_true", help="the original Game Boy's build")
    ap.add_argument("--fullscreen", action="store_true")
    ap.add_argument("--retroarch", help="the RetroArch program, when it is not found")
    ap.add_argument("--core", help="sameboy_libretro.so (.dylib, .dll), when it is not found")
    ap.add_argument("--print", action="store_true", help="only print the command")
    args = ap.parse_args()

    if args.rom:
        rom = os.path.abspath(args.rom)
    elif args.gb:
        rom = os.path.join(HERE, "build", "dmg", "fsub2.gb")
    else:
        rom = next((p for p in (os.path.join(HERE, "build", "link", "fsub2.gb"), os.path.join(HERE, "build", "fsub2.gb")) if os.path.exists(p)), "")
    if not os.path.exists(rom):
        sys.exit(f"no ROM{': ' + rom if rom else ''}: run `make link` (or `make`) in {HERE}, or give a ROM")

    retroarch, flatpak = ([args.retroarch], False) if args.retroarch else find_retroarch()
    if not retroarch:
        sys.exit("RetroArch was not found: install it (retroarch.com), or say where it is with --retroarch PATH")
    core = args.core or (None if flatpak else find_core(retroarch))
    if not core and flatpak:   # (the flatpak's cores are in its own folder under the home)
        core = next(iter(glob.glob(os.path.join(HOME, ".var/app", FLATPAK, "config/retroarch/cores/sameboy_libretro.so"))), None)
    if not core:
        sys.exit("RetroArch's SameBoy core was not found: in RetroArch, Online Updater > Core Downloader > "
                 "Nintendo - Game Boy / Color (SameBoy); or say where it is with --core PATH/sameboy_libretro.so")

    with tempfile.TemporaryDirectory(prefix="fsub-retro-") as folder:
        # (a copy of the ROM for each Game Boy, under a name of its own)
        roms = [os.path.join(folder, f"fsub-player{i + 1}.gbc") for i in range(2)]
        for r in roms:
            shutil.copyfile(rom, r)
        with open(rom, "rb") as f:
            colour = f.read(0x144)[0x143] & 0x80 != 0   # (the header says which console the ROM is for)
        cmd = retroarch + ["--config", config(folder, args.fullscreen, colour), "-L", os.path.abspath(core), "--subsystem", "gb_link_2p"] + roms
        if args.fullscreen:
            cmd.insert(len(retroarch), "--fullscreen")
        print(" ".join(cmd), flush=True)
        if args.print:
            return
        print(__doc__[__doc__.index("Keys"):], flush=True)
        try:
            sys.exit(subprocess.call(cmd))
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
