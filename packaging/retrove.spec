# PyInstaller recipe for Retrove: one file for each system, nothing to install.
#   Windows: dist/Retrove.exe        (one file; its window is Retrove, close it to quit)
#   macOS:   dist/Retrove.app        (opens a Terminal window, close it to quit)
#   Linux:   dist/retrove/retrove    (folder, turned into an AppImage by the workflow)
# Build:  pyinstaller packaging/retrove.spec   (from the project folder)
import os
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
VERSION = os.environ.get("RETROVE_VERSION", "1.0.0").lstrip("v")
ICON_DIR = os.path.join(SPECPATH, "icons")


def icon(name):
    path = os.path.join(ICON_DIR, name)
    return path if os.path.exists(path) else None


a = Analysis(
    [os.path.join(ROOT, "retrove.py")],
    pathex=[ROOT],
    datas=[(os.path.join(ROOT, "static"), "static")],
    excludes=["tkinter", "unittest", "pydoc_data", "test"],
    noarchive=False,
)
pyz = PYZ(a.pure)

if sys.platform.startswith("win"):
    exe = EXE(
        pyz, a.scripts, a.binaries, a.datas, [],
        name="Retrove",
        console=True,          # the black window shows Retrove is running
        upx=False,
        icon=icon("retrove.ico"),
    )
else:
    exe = EXE(
        pyz, a.scripts, [],
        exclude_binaries=True,
        name="Retrove" if sys.platform == "darwin" else "retrove",
        console=sys.platform != "darwin",
        argv_emulation=False,
        upx=False,
        icon=icon("retrove.icns") if sys.platform == "darwin" else None,
    )
    coll = COLLECT(
        exe, a.binaries, a.datas,
        name="Retrove" if sys.platform == "darwin" else "retrove",
        upx=False,
    )
    if sys.platform == "darwin":
        app = BUNDLE(
            coll,
            name="Retrove.app",
            icon=icon("retrove.icns"),
            bundle_identifier="org.retrove.Retrove",
            version=VERSION,
            info_plist={
                "CFBundleDisplayName": "Retrove",
                "CFBundleShortVersionString": VERSION,
                "CFBundleVersion": VERSION,
                "LSMinimumSystemVersion": "11.0",
                "NSHighResolutionCapable": True,
                "LSApplicationCategoryType": "public.app-category.games",
            },
        )
