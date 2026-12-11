# Retrove

New games for old machines. Retrove collects the homebrew and indie games
made for classic computers and consoles on the itch.io store, sorted by platform,
with covers and descriptions, and plays them right in your browser.
Nothing to set up: download Retrove for your system, and games and emulators are
downloaded the first time you press Play.

![Retrove home screen](itch/screenshots-v2/01_home.png)

* **24 platforms**: the computers and consoles of the 8- and 16-bit years, from the ZX Spectrum and C64 to the Mega Drive and Game Boy.
* **Thousands of games**, always up to date: the lists are read from itch.io, newest first or A–Z, with search.
* **Play in the browser**: the right emulator and the right file are picked for you, downloaded only when you press Play.
* **Honest lists**: games that only look retro but have no file for the machine (PC, phone or browser games) are marked.
* **Free and open**: no account needed; an itch.io API key is optional, to play the games you bought.

| | |
|---|---|
| ![Platforms](itch/screenshots-v2/03_platforms.png) | ![Commodore 64 games](itch/screenshots-v2/04_c64.png) |
| ![A game's page](itch/screenshots-v2/07_sheet.png) | ![Playing](itch/screenshots-v2/09_play.png) |

## Download

Ready-made packages, nothing else to install. Get them from the
[latest release](../../releases/latest):

| System | File | How to start |
|--------|------|--------------|
| Windows 10 and 11 | `Retrove-Windows.exe` | Double-click it. If Windows says it protected your PC, click **More info**, then **Run anyway**. |
| macOS, Apple Silicon (M1 and later) | `Retrove-macOS-AppleSilicon.zip` | Unzip it and move **Retrove** to Applications. The first time, double-click it, then open **System Settings > Privacy & Security** and click **Open Anyway** (on older macOS: right-click Retrove and choose Open). |
| macOS, Intel | `Retrove-macOS-Intel.zip` | As above. |
| Linux (64-bit PC) | `Retrove-Linux-x86_64.AppImage` | Make it executable (right-click > Properties > Allow executing, or `chmod +x Retrove-Linux-x86_64.AppImage`), then double-click it. A `.tar.gz` with the same program is there too. |

Retrove opens in a small terminal window and starts your browser. Keep the window open
while you play and close it to quit. Starting Retrove again while it is running just opens
the browser again.

The warnings on first start appear because Retrove is free and not signed with a paid
developer certificate.

## Run from source

If you have **Python 3.8 or newer** (free, from python.org) you can also run Retrove from
this folder:

| System  | How to start |
|---------|--------------|
| Windows | Double-click **Start Retrove.bat**. If Python is missing, the download page opens: when installing, tick “Add python.exe to PATH”. |
| macOS   | Double-click **Start Retrove.command**. The first time, right-click it and choose Open. |
| Linux   | Run `./start-retrove.sh` |

Your browser opens Retrove. Keep the small window open while you play and close it to quit.

## Platforms

Computers: ZX Spectrum, ZX81, Commodore 64 and 128, VIC-20, C16 and Plus/4, Amiga, Amstrad CPC, MSX.
Consoles: NES, Super Nintendo, Game Boy and Color, Game Boy Advance, Mega Drive and Genesis,
Master System, Game Gear, PC Engine, Atari 2600, Atari 7800, Atari Jaguar, Virtual Boy,
Neo Geo Pocket, WonderSwan.
ZX Spectrum Next games are listed, but there is no browser emulator for them yet.

## Controls

* Consoles: arrow keys to move, X and Z for the buttons, Enter for Start. Gamepads work too.
* Computers: type on your keyboard as on the original machine. Arrow keys and Ctrl work as joystick and fire.

## Good to know

* **Amiga** games need a Kickstart ROM. It is copyrighted, so Retrove cannot include it.
  If you own one (Amiga Forever, or copied from your own Amiga), add it once in Settings.
* **Amstrad CPC+ and GX4000** games cannot be emulated in the browser yet.
* **Paid games**: with your itch.io API key (Settings, optional) Retrove can also download the games you bought.
* If **VICE** or **FS-UAE** are installed, game pages also offer to open the game there.

Your games, covers and settings are kept in:

* Windows: `%APPDATA%\Retrove`
* macOS: `~/Library/Application Support/Retrove`
* Linux: `~/.local/share/retrove`

(when running from the source folder, in its `data` folder; set `RETROVE_DATA` to choose another place).

## Building the packages

The packages are made with [PyInstaller](https://pyinstaller.org) by the GitHub Actions
workflow in `.github/workflows/build.yml`, on Windows, macOS and Linux machines: start it
from the Actions tab, or push a tag such as `v1.0.0` to also get a draft release with the
files. To build the Mac app on your own Mac, run `packaging/build-mac.sh`.
`packaging/make_icons.py` redraws the icons.

## Credits

Games belong to their authors and are downloaded from their itch.io pages.
Platform logos from [Monochrome Gaming Logos](https://github.com/HVR88/Monochrome-Gaming-Logos)
by HVR88. Platform names and logos are trademarks of their owners and are shown only to say
which machine a game is for.
Platform icons from [retro-game-console-icons](https://github.com/KyleBing/retro-game-console-icons)
by KyleBing (CC-BY 4.0; Jaguar, ZX81 and ZX Spectrum Next drawn for Retrove).
In-browser emulation by [EmulatorJS](https://emulatorjs.org) (libretro cores) and
[WebMSX](https://webmsx.org). Retrove is not affiliated with itch.io.

## License

Retrove's code is released under the [MIT License](LICENSE). The platform icons and logos
keep their own terms (see Credits), and the games belong to their authors.
