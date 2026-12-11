"""Optional extras: Amiga Kickstart ROMs and emulators already installed.

Nothing here is required. Every game runs in the browser; these only add the
Amiga (whose ROMs are copyrighted and cannot ship with Retrove) and, for people
who already have VICE or FS-UAE, a button to open a game there instead.
Works on Windows, macOS and Linux.
"""
import glob
import hashlib
import io
import os
import shutil
import subprocess
import sys
import zipfile

import paths

WINDOWS = sys.platform.startswith("win")
MAC = sys.platform == "darwin"
EXE = ".exe" if WINDOWS else ""

# Kickstart ROMs recognised by their SHA-1, with the file name the Amiga core expects
KICKSTARTS = {
    "891e9a547772fe0c6c19b610baf8bc4ea7fcb785": ("kick34005.A500", "Kickstart 1.3 (A500)"),
    "c5839f5cb98a7a8947065c3ed2f14f5f42e334a1": ("kick37175.A500", "Kickstart 2.04 (A500+)"),
    "3b7f1493b27e212830f989f26ca76c02049f09ca": ("kick40063.A600", "Kickstart 3.1 (A500/A600/A2000)"),
    "e21545723fe8374e91342617604f1b3d703094f1": ("kick40068.A1200", "Kickstart 3.1 (A1200)"),
    "5fe04842d04a489720f0f4bb0e46948199406f49": ("kick40068.A4000", "Kickstart 3.1 (A4000)"),
}
ROM_SIZES = (262144, 524288)
VICE_PROGRAMS = {"c64": "x64sc", "vic20": "xvic", "plus4": "xplus4"}


def _expand(p):
    return os.path.expandvars(os.path.expanduser(p or ""))


# ------------------------------------------------------------------ Kickstart

def kickstart_dirs(cfg):
    home = os.path.expanduser("~")
    dirs = [paths.KICKSTARTS]
    if cfg.get("kickstart_dir"):
        dirs.append(_expand(cfg["kickstart_dir"]))
    # where FS-UAE and Amiga Forever usually keep them
    dirs += [os.path.join(home, "Documents", "FS-UAE", "Kickstarts"),
             os.path.join(home, "FS-UAE", "Kickstarts"),
             os.path.join(home, ".config", "fs-uae", "Kickstarts")]
    return dirs


_kick_cache = {}


def find_kickstarts(cfg):
    """{core file name: path} of the Kickstarts found, recognised by checksum."""
    key = tuple(kickstart_dirs(cfg))
    if key in _kick_cache:
        return _kick_cache[key]
    found = {}
    for d in key:
        if not os.path.isdir(d):
            continue
        for path in sorted(glob.glob(os.path.join(d, "*"))):
            try:
                if not os.path.isfile(path) or os.path.getsize(path) not in ROM_SIZES:
                    continue
                with open(path, "rb") as f:
                    sha = hashlib.sha1(f.read()).hexdigest()
            except OSError:
                continue
            if sha in KICKSTARTS and KICKSTARTS[sha][0] not in found:
                found[KICKSTARTS[sha][0]] = path
    _kick_cache[key] = found
    return found


def add_kickstart(blob):
    """Save a Kickstart chosen by the player. Returns its description."""
    if blob[:11] == b"AMIROMTYPE1":
        raise ValueError("this ROM is encrypted (Amiga Forever): use the decrypted copy, "
                         "or point Retrove to the folder that also has rom.key")
    if len(blob) not in ROM_SIZES:
        raise ValueError("this does not look like a Kickstart ROM (wrong size)")
    sha = hashlib.sha1(blob).hexdigest()
    if sha not in KICKSTARTS:
        raise ValueError("unknown Kickstart version: Retrove supports 1.3, 2.04 and 3.1")
    name, label = KICKSTARTS[sha]
    with open(os.path.join(paths.KICKSTARTS, name), "wb") as f:
        f.write(blob)
    _kick_cache.clear()
    return label


def kickstart_labels(cfg):
    names = set(find_kickstarts(cfg))
    return [label for name, label in KICKSTARTS.values() if name in names]


def bios_zip(cfg):
    """The Kickstarts for the in-browser Amiga, with the names the core expects."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, path in find_kickstarts(cfg).items():
            z.write(path, name)
    return buf.getvalue()


# ------------------------------------------------------------ installed emulators

def _program_files():
    roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    return [r for r in roots if r] + ["C:\\"]


def find_vice(cfg, program):
    name = program + EXE
    dirs = []
    if cfg.get("vice_dir"):
        base = _expand(cfg["vice_dir"])
        dirs += [base, os.path.join(base, "bin")]
    if MAC:
        dirs += sorted(glob.glob("/Applications/vice*/bin"), reverse=True)
        dirs += sorted(glob.glob(os.path.expanduser("~/Applications/vice*/bin")), reverse=True)
        dirs += ["/opt/homebrew/bin", "/usr/local/bin"]
    elif WINDOWS:
        for root in _program_files():
            dirs += sorted(glob.glob(os.path.join(root, "*VICE*", "bin")), reverse=True)
            dirs += sorted(glob.glob(os.path.join(root, "*VICE*")), reverse=True)
    for d in dirs:
        path = os.path.join(d, name)
        if os.path.isfile(path):
            return path
    return shutil.which(program)


def find_fsuae(cfg):
    if cfg.get("fsuae"):
        path = _expand(cfg["fsuae"])
        return path if os.path.isfile(path) else None
    candidates = []
    if MAC:
        candidates += ["/Applications/FS-UAE.app/Contents/MacOS/fs-uae",
                       os.path.expanduser("~/Applications/FS-UAE.app/Contents/MacOS/fs-uae")]
    elif WINDOWS:
        for root in _program_files():
            candidates += glob.glob(os.path.join(root, "FS-UAE*", "**", "fs-uae.exe"), recursive=True)
    for c in candidates:
        if os.path.isfile(c):
            return c
    return shutil.which("fs-uae")


def native_command(cfg, platform_key):
    """(label, command with {file}, accepted extensions) or None."""
    if platform_key in VICE_PROGRAMS:
        exe = find_vice(cfg, VICE_PROGRAMS[platform_key])
        if exe:
            return f"VICE ({VICE_PROGRAMS[platform_key]})", [exe, "-autostart", "{file}"], None
    if platform_key == "amiga":
        exe = find_fsuae(cfg)
        kicks = find_kickstarts(cfg)
        kick = kicks.get("kick34005.A500") or next(iter(kicks.values()), None)
        if exe and kick:
            return ("FS-UAE",
                    [exe, "--amiga_model=A500", f"--kickstart_file={kick}",
                     "--floppy_drive_0={file}", "--fullscreen=0"],
                    ["adf", "adz", "ipf", "dms"])
    return None


def available(cfg, platform_key):
    found = native_command(cfg, platform_key)
    return found[0] if found else None


def launch(cfg, platform_key, path):
    found = native_command(cfg, platform_key)
    if not found:
        raise RuntimeError("no installed emulator for this platform")
    label, cmd, exts = found
    ext = path.lower().rsplit(".", 1)[-1]
    if exts and ext not in exts:
        raise RuntimeError(f"{label} cannot open .{ext} files")
    args = [a.replace("{file}", path) for a in cmd]
    opts = dict(cwd=os.path.dirname(path), stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if WINDOWS:
        opts["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        opts["start_new_session"] = True
    subprocess.Popen(args, **opts)
    return label


def status(cfg):
    return {
        "kickstarts": kickstart_labels(cfg),
        "vice": find_vice(cfg, "x64sc"),
        "fsuae": find_fsuae(cfg),
        "vice_dir": cfg.get("vice_dir", ""),
        "fsuae_path": cfg.get("fsuae", ""),
        "kickstart_dir": cfg.get("kickstart_dir", ""),
    }
