# Developing Media Encoder

For colleagues who want to change the app. Users only need the [README](README.md).

## Run from source

Needs Python 3.10+ and an ffmpeg with HAP. The app itself uses only the Python standard library.

```bash
# Mac: Homebrew's plain 'ffmpeg' has no HAP (no libsnappy); ffmpeg-full has it (keg-only, the app finds it)
brew install ffmpeg-full mpv
python3 server.py                 # UI in your browser at http://127.0.0.1:8765  (--port, --concurrency, --no-browser)
# or double-click "Media Encoder.command"

pip install pywebview             # optional: the desktop window instead of a browser tab
python3 packaging/app_main.py
```

Windows: `winget install Gyan.FFmpeg` (the full build includes HAP), then `python server.py`.
Which ffmpeg is used: a bundled `vendor/ffmpeg/bin` first, then known install locations and `PATH`; among those,
one with HAP + ProRes wins (`encoder/tools.py`). `FFMPEG=/path/to/ffmpeg` puts yours first.

## Layout

```
server.py               local HTTP server + JSON API (stdlib only), start()/shutdown() for the app shell
ui/index.html           the whole UI (one page, vanilla JS)
encoder/presets.py      formats, option defaults and labels
encoder/command.py      MediaInfo + options -> ffmpeg command plan (filters, padding, colour, audio, names)
encoder/probe.py        ffprobe -> MediaInfo (alpha, VFR, colour, audio, warnings)
encoder/runner.py       runs ffmpeg / the NotchLC pipeline, progress, cancel, hardware -> software fallback
encoder/queue.py        threaded job queue, failed-job logs
encoder/watch.py        watch-folder auto encode
encoder/tools.py        finds ffmpeg/ffprobe/nlc-host and what they can do
encoder/doctor.py       the System check
encoder/errors.py       ffmpeg error -> plain-language hint
encoder/sysutil.py      OS differences: settings folder, process groups, pickers, reveal
encoder/userpresets.py  My presets (presets.json)
encoder/update.py       GitHub Releases update check
encoder/cli.py          command-line batch encoder
player/                 mpv config, key bindings (config/input.conf) and the info panel (info_panel.lua)
notchlc/host/           nlc-host (C++): drives Notch's installed Adobe plugin; see its README and docs/NOTCHLC.md
packaging/              desktop app: app_main.py (window), PyInstaller spec, icon, DMG and Inno Setup scripts
scripts/                test.sh, build.sh, package-app.sh, FFmpeg build/fetch, binary check
tests/                  unit tests (test_*.py) and the colour-accuracy suite
```

The UI talks to the server over `/api/*` (status, probe, jobs, pick, doctor, userpresets, update, …). The server only
answers requests from its own page (Host/Origin check) because it listens on localhost.

## Add a format preset

1. Add an entry to `PRESETS` and its id to `PRESET_ORDER` in `encoder/presets.py`: `label`, `group`, `family`
   (`hap`, `prores` or `notchlc`), `ext`, `suffix` (used in file names and to skip own outputs in watch folders),
   `alpha`, `desc`, plus family fields (`hap_format`, or ProRes `profile` 0–5).
2. A new **family** also needs a branch in `build_plan()` in `encoder/command.py` (encoder args, pixel format,
   size multiple) and, if it needs a capability, a check in `encoder/tools.py` and `encoder/doctor.py`.
3. The UI and CLI pick presets up automatically. Try it with `python3 -m encoder.cli --dry-run -p <id> clip.mov`.

## Tests

```bash
./scripts/test.sh            # compile, imports, CLI, unit tests (no ffmpeg needed); runs on every PR
bash tests/make_samples.sh   # synthetic clips into samples/ (gitignored)
bash tests/run_color_suite.sh  # colour accuracy (ΔE) per format, needs ffmpeg
```

## Build the desktop apps

```bash
PACKAGE_APP=1 APP_VERSION=v0.0.0-test ./scripts/build.sh
```

Runs on a Mac or on Windows (Git Bash) via `scripts/package-app.sh`:

1. **FFmpeg** into `vendor/ffmpeg` if missing. Mac: `scripts/build-ffmpeg-macos.sh` compiles a static LGPL build
   (snappy, zimg, VideoToolbox; ~5 min, needs `brew install cmake autoconf automake libtool pkgconf`). Windows:
   `scripts/fetch-ffmpeg-windows.sh` downloads BtbN's LGPL build. Delete `vendor/` to rebuild.
2. Mac: builds `nlc-host` (our code; Notch's plugin is never bundled).
3. A virtualenv with `packaging/requirements.txt` (PyInstaller, pywebview, Pillow), the icon, then PyInstaller.
4. `--selftest` on the built app (fails the build unless the bundled ffmpeg has HAP, ProRes and zscale).
5. The DMG (`hdiutil`) or the Inno Setup installer, in `release-extra/`. The app itself is in `dist/`.

Without `PACKAGE_APP=1`, `build.sh` just copies the source into `dist/` (what PR CI does on Linux).

## CI and releases

- **CI** (`ci.yml`, Linux): binary check, `test.sh`, source build. Required to merge.
- **Package** (`package.yml`, macOS arm64 + Windows): builds the apps and uploads them as workflow artifacts.
  Runs on PRs that touch packaging, from the Actions tab (**Run workflow**, any branch) and for releases.
  macOS runners can queue for a while when GitHub is busy.
- **Release** (`release.yml`): push a tag and it calls Package, then publishes a GitHub Release with the DMG,
  Setup.exe, zips and `SHA256SUMS.txt`, with notes from the merged PRs. Tags with a dash are pre-releases.

```bash
git tag v0.2.0 && git push origin v0.2.0        # release
git tag v0.2.0-beta.1 && git push origin v0.2.0-beta.1   # pre-release
```

The app reads its version from `VERSION` (written at build time) and compares it with the latest release for the
update banner (`encoder/update.py`). Builds are unsigned; to sign and notarize later see [docs/SIGNING.md](docs/SIGNING.md).

## Rules

See [CONTRIBUTING.md](CONTRIBUTING.md): source only (CI refuses binaries), one change per PR, CI green,
the AI review passes (the maintainer presses Merge on PRs from anyone else).
