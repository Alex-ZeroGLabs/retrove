"""Where Retrove keeps its files, on Windows, macOS and Linux.

- APP:  the program's own files (static pages). Inside a packaged build this is
        the bundle's resource folder.
- DATA: the player's data (index, covers, downloaded games, settings).
        Running from source it is ./data next to the program, so the whole
        folder can be moved around; a packaged build uses the usual per-user
        folder of the operating system. RETROVE_DATA overrides both.
"""
import os
import sys

APP = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def _user_data_dir():
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~\\AppData\\Roaming")
        return os.path.join(base, "Retrove")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/Retrove")
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "retrove")


if os.environ.get("RETROVE_DATA"):
    DATA = os.environ["RETROVE_DATA"]
elif getattr(sys, "frozen", False):
    DATA = _user_data_dir()
else:
    DATA = os.path.join(APP, "data")

STATIC = os.path.join(APP, "static")
GAMES = os.path.join(DATA, "games")
COVERS = os.path.join(DATA, "covers")
EMU = os.path.join(DATA, "emu")
KICKSTARTS = os.path.join(DATA, "kickstarts")
CONFIG = os.path.join(DATA, "config.json")
DB = os.path.join(DATA, "retrove.sqlite")

for _d in (DATA, GAMES, COVERS, EMU, KICKSTARTS):
    os.makedirs(_d, exist_ok=True)
