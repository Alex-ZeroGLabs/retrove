"""Settings stored in the data folder (config.json)."""
import json
import os
import sys

import paths

DEFAULT = {
    "port": 8777,          # first port tried; the next free one is used if busy
    "bind": "127.0.0.1",   # only this computer can open Retrove
    "api_key": "",         # optional store API key, for bought games
    "vice_dir": "",        # optional: folder of an installed VICE
    "fsuae": "",           # optional: installed FS-UAE program
    "kickstart_dir": "",   # optional: extra folder with Amiga Kickstart ROMs
}


def load():
    cfg = dict(DEFAULT)
    if os.path.exists(paths.CONFIG):
        try:
            with open(paths.CONFIG, encoding="utf-8") as f:
                cfg.update({k: v for k, v in json.load(f).items() if k in DEFAULT})
        except (OSError, ValueError):
            pass
    return cfg


def save(cfg):
    tmp = paths.CONFIG + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({k: cfg.get(k, v) for k, v in DEFAULT.items()}, f, indent=2)
    if not sys.platform.startswith("win"):
        os.chmod(tmp, 0o600)
    os.replace(tmp, paths.CONFIG)
