# PyInstaller spec for the desktop app. Run through scripts/package-app.sh, which
# prepares vendor/ffmpeg, build/icon.png and build/VERSION first.
#   macOS   -> dist/Media Encoder.app
#   Windows -> dist/Media Encoder/Media Encoder.exe (+ _internal/)
import os
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
APP = "Media Encoder"
VERSION = open(os.path.join(ROOT, "build", "VERSION")).read().strip()
IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"
ICON = os.path.join(ROOT, "build", "icon.ico" if IS_WIN else "icon.png")


def tree(src, dest):
    """All files under src (skipping caches and logs) as (file, dest folder) pairs."""
    base = os.path.join(ROOT, src)
    out = []
    for d, _, files in os.walk(base):
        if "__pycache__" in d:
            continue
        sub = os.path.normpath(os.path.join(dest, os.path.relpath(d, base)))
        out += [(os.path.join(d, f), sub) for f in files if not f.endswith((".pyc", ".log"))]
    return out


ff_bin = os.path.join(ROOT, "vendor", "ffmpeg", "bin")
ff_exes = [os.path.join(ff_bin, n) for n in sorted(os.listdir(ff_bin))]
binaries = [(p, "vendor/ffmpeg/bin") for p in ff_exes]
datas = (tree("ui", "ui") + tree("player", "player")
         + [(os.path.join(ROOT, "vendor", "ffmpeg", f), "vendor/ffmpeg")
            for f in os.listdir(os.path.join(ROOT, "vendor", "ffmpeg")) if f.endswith(".txt")]
         + [(os.path.join(ROOT, "build", "VERSION"), "."),
            (os.path.join(ROOT, "LICENSE"), "."),
            (os.path.join(ROOT, "docs", "NOTCHLC.md"), "docs")])
nlc_dir = os.path.join(ROOT, "notchlc", "host", "build")
if IS_MAC and os.path.isfile(os.path.join(nlc_dir, "nlc-host")):
    # helper + driver must sit side by side: nlc-host dlopens libnlcdriver.dylib from its own folder
    binaries += [(os.path.join(nlc_dir, n), "notchlc/host/build") for n in ("nlc-host", "libnlcdriver.dylib")]

a = Analysis(
    [os.path.join(ROOT, "packaging", "app_main.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=["server"],
    excludes=["tkinter", "unittest", "pydoc", "test"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name=APP,
    console=False,
    icon=ICON,
    upx=False,
    target_arch=None,
)
coll = COLLECT(exe, a.binaries, a.datas, name=APP, upx=False)

if IS_MAC:
    app = BUNDLE(
        coll,
        name=f"{APP}.app",
        icon=ICON,
        bundle_identifier="org.showreadytools.media-encoder",
        version=VERSION.lstrip("v"),
        info_plist={
            "CFBundleName": APP,
            "CFBundleDisplayName": APP,
            "CFBundleShortVersionString": VERSION.lstrip("v"),
            "CFBundleVersion": VERSION.lstrip("v"),
            "LSMinimumSystemVersion": "12.0",
            "NSHighResolutionCapable": True,
            "LSApplicationCategoryType": "public.app-category.video",
            "NSHumanReadableCopyright": "MIT License. Includes FFmpeg (LGPL).",
        },
    )
