# dmgbuild settings for the Retrove disk image (the window that opens on a Mac).
# Use (from the repo root): dmgbuild -s packaging/dmg/settings.py -D app=dist/Retrove.app "Retrove" out/Retrove-macOS.dmg
import os
app = defines.get("app", "dist/Retrove.app")  # noqa: F821 (given by dmgbuild)
here = defines.get("dir", "packaging/dmg")  # noqa: F821

format = "UDZO"
files = [app]
symlinks = {"Applications": "/Applications"}
icon = os.path.join(here, "..", "icons", "retrove.icns")
badge_icon = None

background = os.path.join(here, "background.tiff")
window_rect = ((200, 120), (660, 500))
default_view = "icon-view"
show_status_bar = False
show_tab_view = False
show_toolbar = False
show_pathbar = False
show_sidebar = False
icon_size = 112
text_size = 13
icon_locations = {"Retrove.app": (165, 190), "Applications": (495, 190)}
hide_extension = ["Retrove.app"]
