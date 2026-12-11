"""Retro platforms: store tags, in-browser emulator, playable file types.

player = "ejs" (EmulatorJS), "webmsx" (WebMSX) or None (no in-browser emulator)
core   = EmulatorJS core name
exts   = playable file extensions, most preferred first
"""
import re

PLATFORMS = [
    # ---------------- computers ----------------
    dict(key="zx-spectrum", name="ZX Spectrum", maker="Sinclair", year=1982, group="computer",
         tags=["zx-spectrum"], player="ejs", core="fuse",
         exts=["tzx", "tap", "z80", "sna", "szx", "dsk", "trd", "scl"], color="#d7263d"),
    dict(key="zx81", name="ZX81", maker="Sinclair", year=1981, group="computer",
         tags=["zx81"], player="ejs", core="81",
         exts=["p", "81", "tzx"], color="#8a8f98"),
    dict(key="zx-next", name="ZX Spectrum Next", maker="SpecNext", year=2020, group="computer",
         tags=["zx-spectrum-next"], player=None, core=None,
         exts=["nex"], color="#ff5f1f"),
    dict(key="c64", name="Commodore 64", maker="Commodore", year=1982, group="computer",
         tags=["commodore-64"], player="ejs", core="vice_x64sc",
         exts=["d64", "prg", "crt", "t64", "tap", "g64", "d81"], color="#6c5eb5"),
    dict(key="vic20", name="VIC-20", maker="Commodore", year=1981, group="computer",
         tags=["vic-20"], player="ejs", core="vice_xvic",
         exts=["prg", "crt", "d64", "tap", "20", "a0"], color="#b6a26c"),
    dict(key="plus4", name="C16 / Plus/4", maker="Commodore", year=1984, group="computer",
         tags=["commodore-plus4", "commodore-16"], player="ejs", core="vice_xplus4",
         exts=["prg", "d64", "tap", "crt"], color="#4a7c8c"),
    dict(key="amiga", name="Amiga", maker="Commodore", year=1985, group="computer",
         tags=["amiga"], player="ejs", core="puae", needs_kickstart=True,
         exts=["adf", "adz", "ipf", "dms", "hdf", "lha"], color="#e8541e"),
    dict(key="cpc", name="Amstrad CPC", maker="Amstrad", year=1984, group="computer",
         tags=["amstrad-cpc"], player="ejs", core="crocods",
         exts=["dsk", "sna", "cdt", "cpr"], color="#2f9e44"),
    dict(key="msx", name="MSX", maker="ASCII", year=1983, group="computer",
         tags=["msx", "msx2"], player="webmsx", core=None,
         exts=["rom", "mx1", "mx2", "dsk", "cas"], color="#3b6fd4"),

    # ---------------- consoles ----------------
    dict(key="nes", name="NES", maker="Nintendo", year=1983, group="console",
         tags=["nes"], player="ejs", core="fceumm",
         exts=["nes", "fds", "unf", "unif"], color="#c1272d"),
    dict(key="snes", name="Super Nintendo", maker="Nintendo", year=1990, group="console",
         tags=["snes"], player="ejs", core="snes9x",
         exts=["sfc", "smc"], color="#7b5ea7"),
    dict(key="gb", name="Game Boy / Color", maker="Nintendo", year=1989, group="console",
         tags=["gameboy", "game-boy-color", "gbc"], player="ejs", core="gambatte",
         exts=["gb", "gbc"], color="#8bac0f"),
    dict(key="gba", name="Game Boy Advance", maker="Nintendo", year=2001, group="console",
         tags=["gameboy-advance"], player="ejs", core="mgba",
         exts=["gba"], color="#4b3fa0"),
    dict(key="md", name="Mega Drive / Genesis", maker="Sega", year=1988, group="console",
         tags=["sega-genesis", "mega-drive", "genesis", "sega-mega-drive"], player="ejs",
         core="genesis_plus_gx", exts=["md", "gen", "smd", "bin"], color="#1d4ed8"),
    dict(key="sms", name="Master System", maker="Sega", year=1985, group="console",
         tags=["sega-master-system", "master-system"], player="ejs", core="smsplus",
         exts=["sms"], color="#d62828"),
    dict(key="gg", name="Game Gear", maker="Sega", year=1990, group="console",
         tags=["game-gear"], player="ejs", core="genesis_plus_gx",
         exts=["gg"], color="#52525b"),
    dict(key="pce", name="PC Engine", maker="NEC", year=1987, group="console",
         tags=["pc-engine", "turbografx-16"], player="ejs", core="mednafen_pce",
         exts=["pce", "sgx"], color="#e76f51"),
    dict(key="a2600", name="Atari 2600", maker="Atari", year=1977, group="console",
         tags=["atari-2600"], player="ejs", core="stella2014",
         exts=["a26", "bin"], color="#b5651d"),
    dict(key="a7800", name="Atari 7800", maker="Atari", year=1986, group="console",
         tags=["atari-7800"], player="ejs", core="prosystem",
         exts=["a78", "bin"], color="#9c6644"),
    dict(key="jaguar", name="Atari Jaguar", maker="Atari", year=1993, group="console",
         tags=["atari-jaguar"], player="ejs", core="virtualjaguar",
         exts=["j64", "jag", "rom", "abs", "cof"], color="#b91c1c"),
    dict(key="vb", name="Virtual Boy", maker="Nintendo", year=1995, group="console",
         tags=["virtual-boy"], player="ejs", core="beetle_vb",
         exts=["vb", "vboy"], color="#e11d48"),
    dict(key="ngp", name="Neo Geo Pocket", maker="SNK", year=1998, group="console",
         tags=["neo-geo-pocket", "neo-geo-pocket-color"], player="ejs", core="mednafen_ngp",
         exts=["ngp", "ngc"], color="#0f766e"),
    dict(key="ws", name="WonderSwan", maker="Bandai", year=1999, group="console",
         tags=["wonderswan"], player="ejs", core="mednafen_wswan",
         exts=["ws", "wsc"], color="#64748b"),
]

BY_KEY = {p["key"]: p for p in PLATFORMS}

# ambiguous extensions: only used when nothing better is found
WEAK_EXTS = {"bin", "dsk", "tap", "rom", "prg"}


KNOWN_EXTS = {e for p in PLATFORMS for e in p["exts"]} | {
    "zip", "7z", "rar", "exe", "msi", "dmg", "apk", "pdf", "txt", "html", "png", "jpg", "gif", "mp3", "ogg"}


def ext_of(name):
    """The file type of a name. Store uploads often carry a note after it, such as
    "Game.vb (VB Game ROM)" or "game.tap - 48K version": a known type followed by
    a space or bracket counts too."""
    name = name.lower().strip()
    last = name.rsplit(".", 1)[1] if "." in name else ""
    if last in KNOWN_EXTS:
        return last
    for e in reversed(re.findall(r"\.([a-z0-9]{1,4})(?=[\s)\]\-_,(]|$)", name)):
        if e in KNOWN_EXTS:
            return e
    if last.isdigit():                  # "v1.00", "Game 2.5": a version number, not a file type
        return ""
    return last if re.fullmatch(r"[a-z0-9]{1,5}", last) else ""


# Words in an upload's name that say which machine it is for ("Tenebra Plus/4", "Mai Nurse GameGear")
ALIASES = {
    "zx-spectrum": r"spectrum|\bzx ?48|\bzx ?128|\bspeccy|\b48k\b|\b128k\b",
    "zx81": r"zx ?81|\bts ?1000",
    "zx-next": r"\bnext\b",
    "c64": r"\bc ?64\b|commodore ?64|\bc ?128\b",
    "vic20": r"vic ?-?20|\bvic\b|\bv20\b|\bvc ?20\b",
    "plus4": r"plus ?/? ?4|\bc ?16\b|\b264\b",
    "amiga": r"amiga|\ba ?500\b|\ba ?1200\b|\baga\b|\bocs\b",
    "cpc": r"\bcpc\b|amstrad",
    "msx": r"\bmsx",
    "nes": r"\bnes\b|famicom|\bfc\b",
    "snes": r"\bsnes\b|super ?nintendo|super ?famicom|\bsfc\b",
    "gb": r"game ?boy(?! ?adv)|\bgbc?\b|\bdmg\b",
    "gba": r"\bgba\b|game ?boy ?advance",
    "md": r"mega ?drive|genesis|\bmd\b|\bsmd\b",
    "sms": r"master ?system|\bsms\b|mark ?iii",
    "gg": r"game ?gear|\bgg\b",
    "pce": r"pc ?-?engine|turbo ?grafx|\btg-?16\b|\bpce\b|supergrafx",
    "a2600": r"\b2600\b|\bvcs\b",
    "a7800": r"\b7800\b",
    "jaguar": r"jaguar|\bjag\b",
    "vb": r"virtual ?boy|\bvb\b",
    "ngp": r"neo ?geo ?pocket|\bngpc?\b",
    "ws": r"wonder ?swan|\bwsc?\b",
}
OTHER_MACHINES = r"windows|\bwin(32|64)?\b|\bmac ?os\b|\bmac\b|linux|android|\bdos\b|atari ?st\b|atari ?8|\bx16\b|commander ?x16|apple ?ii|\bbbc\b|electron|saturn|dreamcast|playstation|\bpsx?\b|\bn64\b|switch|fm ?towns|pc-?fx|\b32x\b|mega ?cd|sega ?cd|coleco|\bsg-?1000|lynx|oric|thomson|enterprise|sam ?coup|\bpet\b|\bcbm ?ii\b|\bxex\b|\bsdl\b"


def for_machine(names, key):
    """Of several files, those meant for this machine: the ones that name it if any
    do, else all but the ones that name another machine ("game-c64.prg",
    "game-v20.prg" and "game-c16.prg" in one archive)."""
    names = list(names)
    hints = {n: machine_hint(n.rsplit("/", 1)[-1], key) for n in names}
    mine = [n for n in names if hints[n] > 0]
    if mine:
        return mine
    return [n for n in names if hints[n] == 0]


def machine_hint(name, key):
    """+1 when the name points at this machine, -1 when it points at another one, else 0."""
    low = name.lower().replace("_", " ")
    if re.search(ALIASES.get(key, "$^"), low):
        return 1
    if re.search(OTHER_MACHINES, low) or any(re.search(a, low) for k, a in ALIASES.items() if k != key):
        return -1
    return 0


def public(p):
    keys = ("key", "name", "maker", "year", "group", "player", "core", "exts", "color")
    out = {k: p.get(k) for k in keys}
    out["needs_kickstart"] = bool(p.get("needs_kickstart"))
    return out


# ---------------------------------------------------------------- launch rules
# Every machine has quirks: memory expansions, models, loaders. These rules pick
# the right setup from the game's title, description and file name, so the
# player never has to open an emulator menu.

AMIGA_TAG = " (AGA)"   # the Amiga core picks an A1200 when the file name says so


def launch_options(platform_key, game, filename):
    """How to start a file: core, core options, file name to serve, key to press."""
    plat = BY_KEY[platform_key]
    text = " ".join([game.get("title") or "", game.get("short") or "", filename]).lower()
    ext = ext_of(filename)
    out = dict(player=plat["player"], core=plat["core"], opts={}, serve_as=filename,
               press_after=None, bios=None)

    if platform_key in ("c64", "vic20", "plus4"):
        out["opts"]["vice_autoloadwarp"] = "enabled"          # fast loading
    if platform_key == "c64" and re.search(r"\bc128\b|commodore 128", text):
        out["core"] = "vice_x128"
    if platform_key == "vic20":
        m = re.search(r"\b(3|8|16|24|32|35)\s?k(?:b|\b)", text)
        if m:
            size = {"32": "35", "35": "35"}.get(m.group(1), m.group(1))
            out["opts"]["vice_vic20_memory_expansions"] = f"{size}kB"
    if platform_key == "amiga":
        out["bios"] = "/bios/amiga.zip"
        if re.search(r"\baga\b|a1200|amiga 1200|\b1200\b|cd32", text):
            stem, dot, e = filename.rpartition(".")
            out["serve_as"] = f"{stem}{AMIGA_TAG}.{e}"
    if platform_key == "cpc":
        # The CPC+ (and GX4000) models are not emulated in the browser: cap32 crashes
        # on disks inside EmulatorJS and crocods has no Plus hardware. Say so instead
        # of showing a black screen.
        if ext == "cpr" or re.search(r"cpc ?(\+|plus)|(6128|464) ?(\+|plus)|gx ?4000", text):
            out["unsupported"] = "cpc_plus"
        elif ext == "dsk":
            out["press_after"] = 6                             # confirm the file picker
    if plat["group"] == "computer" and plat["player"] == "ejs":
        # Computers need the real keyboard (RUN, SPACE, Y/N...); the player page
        # adds arrows + Ctrl as a joystick on top of it.
        out["opts"]["keyboardInput"] = "enabled"
        out["keyboard"] = True
    return out
