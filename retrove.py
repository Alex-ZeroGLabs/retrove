"""Retrove: retro homebrew games from the store, playable in your browser.

Start:  python3 retrove.py          (opens the browser by itself)
        python3 retrove.py --no-browser --port 8777
"""
import argparse
import os
import shutil
import subprocess
import sys
import threading
import urllib.request
import webbrowser

MIN_PYTHON = (3, 8)
FROZEN = getattr(sys, "frozen", False)


def use_bundled_certificates():
    """A packaged Python looks for the web's root certificates where they were
    on the computer that built it, which usually is not there on the player's
    computer, and every secure download would fail. The packages carry their
    own copy (certifi); a source install keeps using the system's."""
    if FROZEN and not os.environ.get("SSL_CERT_FILE"):
        try:
            import certifi
            os.environ["SSL_CERT_FILE"] = certifi.where()
        except ImportError:
            pass


def running_instance(port):
    """URL of a Retrove already running on this computer, or None."""
    url = f"http://127.0.0.1:{port}"
    try:
        with urllib.request.urlopen(url + "/api/platforms", timeout=1.5) as r:
            if r.headers.get("Server", "").startswith("Retrove/"):
                return url
    except Exception:  # noqa: BLE001 — nothing there, or something else
        pass
    return None


def open_in_terminal():
    """A packaged Retrove started from Finder or a file manager has no window,
    so there would be no way to see it running or to quit it. Start it again
    inside a terminal window (closing that window quits Retrove) and return
    True; return False if that is not possible, and Retrove then runs as is."""
    if not FROZEN or sys.platform.startswith("win") or sys.stdin and sys.stdin.isatty():
        return False
    if os.environ.get("RETROVE_NO_TERMINAL"):
        return False
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-a", "Terminal", sys.executable])
            return True
        # Linux: inside an AppImage relaunch the AppImage file itself, since its
        # mount point goes away when this process ends.
        exe = os.environ.get("APPIMAGE") or sys.executable
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            return False
        for term, flag in (("x-terminal-emulator", "-e"), ("gnome-terminal", "--"),
                           ("konsole", "-e"), ("xfce4-terminal", "-x"),
                           ("mate-terminal", "-x"), ("lxterminal", "-e"),
                           ("kitty", ""), ("alacritty", "-e"), ("xterm", "-e")):
            if shutil.which(term):
                subprocess.Popen([term] + ([flag] if flag else []) + [exe])
                return True
    except OSError:
        pass
    return False


def main():
    if sys.version_info < MIN_PYTHON:
        sys.exit("Retrove needs Python 3.8 or newer.")
    ap = argparse.ArgumentParser(description="Retrove, a library of retro homebrew games")
    ap.add_argument("--port", type=int, help="first port to try (default 8777)")
    ap.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args, _ = ap.parse_known_args()  # macOS may add its own arguments to an app

    use_bundled_certificates()
    import config
    port = args.port or config.load().get("port", 8777)
    url = running_instance(port)
    if url:  # started twice: show the one already running
        print(f"Retrove is already running at {url}", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        return
    if open_in_terminal():
        return

    import server  # imported here so --help works even without a data folder
    srv, url = server.make_server(args.port)
    print(f"Retrove is running at {url}", flush=True)
    print("Keep this window open while you play. Close it to quit.", flush=True)
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
