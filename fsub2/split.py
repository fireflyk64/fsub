#!/usr/bin/env python3
"""Split screen without a network: serves the player to this machine only and opens
web/split.html (two players at one keyboard) in a window of its own.

    ./split.py              the Color game, from web/ and build/fsub2.gb (run make first)
    ./split.py --gb         the original Game Boy's build (build/dmg/fsub2.gb: make dmg)
    ./split.py DIR          a published copy instead (a folder holding split.html and
                            fsub2.gbc, such as the Pages checkout's fsub/)
    ./split.py --solo       the one-player page
    ./split.py --no-open    only serve; prints the address

Needs only Python 3 and a browser.  With Chrome, Chromium or Edge the game gets a bare
window (no tabs or address bar); otherwise it opens in the default browser.  Ctrl-C ends it.
"""
import argparse, functools, http.server, os, shutil, subprocess, sys, tempfile, threading, webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
BROWSERS = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "brave-browser",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]


class Player(http.server.SimpleHTTPRequestHandler):
    """web/'s files, and the ROM and its symbols under the names deploy-web.sh publishes."""
    roms = {}
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".wasm": "application/wasm", ".gbc": "application/octet-stream"}

    def translate_path(self, path):
        name = path.split("?")[0].split("#")[0].lstrip("/")
        return self.roms[name] if name in self.roms else super().translate_path(path)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir", nargs="?", help="a published copy of the player to serve as it is")
    ap.add_argument("--gb", action="store_true", help="the original Game Boy's build")
    ap.add_argument("--solo", action="store_true", help="the one-player page")
    ap.add_argument("--no-open", action="store_true", help="do not open a browser")
    ap.add_argument("--port", type=int, default=0, help="(default: any free port)")
    args = ap.parse_args()

    query = ""
    if args.dir:
        root = os.path.abspath(args.dir)
        if not os.path.exists(os.path.join(root, "split.html")):
            sys.exit(f"no split.html in {root}")
        if args.gb:
            query = "?build=gb"
    else:
        root = os.path.join(HERE, "web")
        build = os.path.join(HERE, "build", "dmg" if args.gb else "")
        rom, sym = os.path.join(build, "fsub2.gb"), os.path.join(build, "fsub2.sym")
        if not os.path.exists(rom):
            sys.exit(f"{rom} is not built: run `make{' dmg' if args.gb else ''}` in {HERE} first")
        # (the page wants the global symbols only, as deploy-web.sh publishes them)
        tmp = tempfile.NamedTemporaryFile("w", suffix=".sym", delete=False)
        with open(sym) as f:
            tmp.writelines(line for line in f if "." not in line)
        tmp.close()
        Player.roms = {"fsub2.gbc": rom, "fsub2.sym": tmp.name}

    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), functools.partial(Player, directory=root))
    url = f"http://127.0.0.1:{server.server_address[1]}/{'' if args.solo else 'split.html'}{query}"
    print(f"fsub {'one player' if args.solo else 'split screen'}: {url}   (Ctrl-C to stop)", flush=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    proc = None
    if not args.no_open:
        exe = next((p for p in (shutil.which(b) or (b if os.path.exists(b) else None) for b in BROWSERS) if p), None)
        if exe:
            # A window of its own, with a profile of its own so that it is a separate process
            # that ends when the window is shut (and the script with it).
            profile = tempfile.mkdtemp(prefix="fsub-split-")
            proc = subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
                                     "--autoplay-policy=no-user-gesture-required", "--window-size=1280,760"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            webbrowser.open(url)
    try:
        if proc:
            proc.wait()
        else:
            threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        if not args.dir:
            os.unlink(Player.roms["fsub2.sym"])


if __name__ == "__main__":
    main()
