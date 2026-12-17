# Media Encoder

Local, FFmpeg-based replacement for Adobe Media Encoder, focused on media-server playback formats:
**HAP, HAP Alpha, HAP Q, NotchLC, ProRes 422 (Proxy/LT/422/HQ), ProRes 4444 / 4444 XQ**, with audio either embedded (16-bit PCM, `sowt` — what disguise requires) or stripped to a separate 24-bit WAV.

Runs on macOS and Windows as a normal app with FFmpeg built in. From source it has zero third-party Python
dependencies and needs only `ffmpeg` + `python3`.

## Install

Download the latest version from **[Releases](https://github.com/ShowReadyTools/media-encoder/releases/latest)**.
Everything is included (FFmpeg too), nothing else to install, and it works offline.

| | Download | Then |
|---|---|---|
| **Mac** (Apple Silicon, macOS 12+) | `Media-Encoder-…-macos-arm64.dmg` | Open it and drag **Media Encoder** to **Applications**. |
| **Windows** (10/11, 64-bit) | `Media-Encoder-…-windows-x64-Setup.exe` | Run it. No admin rights needed. A `…-portable.zip` is there too. |

**First launch:** the app isn't signed with a paid certificate yet, so the OS warns once.
- **Mac:** if macOS says it can't verify the app, click **Done**, then go to **System Settings > Privacy & Security**,
  scroll to *"Media Encoder" was blocked* and click **Open Anyway**. (macOS 14 and earlier: right-click the app > **Open**.)
- **Windows:** if SmartScreen shows *"Windows protected your PC"*, click **More info > Run anyway**.

NotchLC needs an extra free plugin from Notch and only works on Mac: see [docs/NOTCHLC.md](docs/NOTCHLC.md).

### Run from source (developers)

Needs `python3` and an ffmpeg with HAP:

```bash
brew install ffmpeg-full   # NOT plain 'ffmpeg': Homebrew's default build dropped libsnappy, so it has no HAP encoder.
                           # ffmpeg-full is keg-only (lives in /opt/homebrew/opt/ffmpeg-full/bin); the app finds it there.
```

Build the desktop app yourself: `PACKAGE_APP=1 ./scripts/build.sh` on a Mac or on Windows (Git Bash). It builds or downloads
an LGPL FFmpeg into `vendor/ffmpeg`, then runs PyInstaller and makes the DMG or installer (see `packaging/`).

### Start it from source

Double-click **`Media Encoder.command`** — it starts the local server and opens `http://127.0.0.1:8765/` in your browser.
Or from a terminal:

```bash
python3 server.py                      # default port 8765, 2 parallel jobs
python3 server.py --port 9000 --concurrency 3
```

Close the terminal window (or Ctrl+C) to quit.

## Updates

When a newer release is on GitHub, a bar at the top offers **Download** (opens the release page). Nothing is
downloaded or installed automatically, and offline nothing happens. Set `MEDIA_ENCODER_NO_UPDATE_CHECK=1` to turn it off.

## System check

On first launch (and any time from **System check**, top right) the app shows what it found: which ffmpeg it uses,
whether HAP, ProRes, hardware ProRes, HDR→SDR, NotchLC and the player are available, and how to fix anything missing.

Settings, watch-folder state and error logs live in a per-user folder, not next to the app:
`~/Library/Application Support/Media Encoder` (macOS), `%APPDATA%\Media Encoder` (Windows),
`~/.local/share/media-encoder` (Linux). Set `MEDIA_ENCODER_HOME` to use another folder.
A failed job shows a plain-language hint and a **Copy log** button; the same log is saved in `logs/` there.

## Using the UI

1. **Sources** — drag files or folders from Finder/Explorer anywhere into the window (desktop app), "Add files…" /
   "Add folder…" (native picker), or paste paths into the box. Folders add every media file inside.
   Each file is probed: resolution, fps, codec, pixel format, **alpha**, audio, duration, and warnings (odd sizes, variable frame rate, HDR transfer).
2. **Output** — pick a preset, then options:
   - **Audio**: embed / strip to WAV / both / none. `auto` embeds if the source has audio.
   - **Non-multiple-of-4 sizes**: HAP requires width & height divisible by 4. `pad` keeps all pixels and adds up to 3 px (transparent for alpha, black otherwise); `scale` shrinks by up to 3 px instead.
   - **Frame rate / Scale**: optional conform. Variable-frame-rate sources are conformed to their nominal rate automatically.
   - **HAP chunks**: 0 = auto (4 for ≤1080p, 8 for ≤UHD, 16 above). More chunks = more parallel decode threads on the media server.
   - **Alpha** (ProRes 4444 only): auto / force on / force off. HAP Alpha always carries alpha.
   - **Output folder**: blank = next to the source. **File name** template: `{name}_{suffix}` → `clip_HAPQ.mov`, `clip_HAPQ.wav`.
   - **Hardware encoder**: on Apple Silicon, ProRes 422-family jobs use VideoToolbox (fast); 4444/alpha use the software `prores_ks` for correctness. If the hardware encoder fails, the job retries in software automatically.
   - **HDR sources**: "HDR → SDR Rec.709" tone-maps PQ/HLG + Rec.2020 sources (Hable curve) before encoding and tags the
     output 709. Off = HDR values pass through (ProRes keeps the HDR tags; HAP/NotchLC carry none).
   - **My presets** (top of Output): **Save…** stores the format and every option under a name, e.g.
     "disguise HAP Q + WAV"; pick it from the list next time. Kept in `presets.json` in the settings folder.
3. **Add to queue** — jobs run with the chosen parallelism (HAP encoding in ffmpeg is single-threaded, so 2–4 parallel jobs helps). Cancel, reveal in Finder, clear finished.

Existing outputs are never overwritten; a `_2`, `_3` … suffix is added.

### Watch folder
Pick a folder, set preset/options as usual, press **Start watching**. Files that *arrive* afterwards (existing ones are
left alone) are queued once their size has been stable for ~6 s. Outputs go to the chosen output folder or next to the
source; the app's own outputs are recognised by suffix and never re-encoded. State persists in `watch_state.json`.

### Player
`player/Media Player.command` (or the ▶ buttons next to sources and finished jobs) opens files in **mpv** — FFmpeg's
decoders, so HAP/HAP Q/HAP Alpha, NotchLC, DXV, ProRes, anything — with an info panel (`i` to toggle): codec + 4CC,
resolution, fps, frame count, pixel format, bit depth, alpha, colour primaries/transfer/matrix/range (HDR flagged),
bitrate, audio, plus live decode fps / dropped frames / hwdec. Alpha is shown over a checkerboard (`a` cycles), HDR is
tone-mapped for the screen (`t` cycles), `I` shows mpv's full stats, `,`/`.` step frames, `L` loops, `s` screenshots
(16-bit PNG to Desktop). One-time: `brew install mpv`.

## Command line

```bash
python3 -m encoder.cli -p hap_q --audio strip_wav -o ~/Desktop/out  clip1.mp4 clip2.mov
python3 -m encoder.cli -p prores_4444 --alpha on  logo_anim.mov
python3 -m encoder.cli -p notchlc --nlc-quality 5 --audio strip_wav  clip.mp4
python3 -m encoder.cli -p hap_q --tonemap sdr709  hdr_master.mov
python3 -m encoder.cli --probe clip.mp4          # media info as JSON
python3 -m encoder.cli --dry-run -p hap clip.mp4 # show the ffmpeg command
python3 -m encoder.cli --caps                    # what this ffmpeg can do
```

Presets: `hap  hap_alpha  hap_q  notchlc  prores_proxy  prores_lt  prores_422  prores_hq  prores_4444  prores_4444xq`

## Layout

```
server.py              HTTP server + JSON API (stdlib only)
ui/index.html          single-page UI
encoder/tools.py       ffmpeg discovery + capability / VideoToolbox self-test
encoder/probe.py       ffprobe → MediaInfo (alpha, VFR, colour, audio…)
encoder/presets.py     preset table + option defaults
encoder/command.py     MediaInfo + options → ffmpeg command plan
encoder/runner.py      runs ffmpeg, parses -progress, cancel, HW→SW fallback
encoder/queue.py       threaded job queue
encoder/cli.py         batch CLI
encoder/watch.py       watch-folder auto encode
player/                mpv-based player: info_panel.lua, config/, Media Player.command
tests/make_samples.sh  generates synthetic test clips into samples/
notchlc/host/          NotchLC host (C++): loads the Adobe plugin bundle, drives its encoder + muxer
```

## NotchLC

> **Read [docs/NOTCHLC.md](docs/NOTCHLC.md) first.** NotchLC is Mac-only, needs Notch's free Adobe plugin
> (downloaded by each user; the app can't include it) and is for personal/test files only. Windows users and
> paid work: use Adobe Media Encoder with Notch's plugin.

FFmpeg cannot encode NotchLC. The app instead drives the encoder inside the free NotchLC Adobe CC plugin
through a small native host (`notchlc/host/`, see its README): ffmpeg decodes the source once to 16-bit BGRA
and pipes frames into `nlc-host`, which uses the plugin's own GPU (Metal) encoder and QuickTime writer.
One-time setup on the Mac:

```bash
# 1. download the NotchLC Adobe plugin installer (.pkg) from notchlc.notch.one, do NOT install it
cd notchlc && pkgutil --expand-full ~/Downloads/NotchLC_AdobeCC_Plugin_1.4.3_macOS.pkg extracted
# 2. build the host (needs Xcode command line tools)
cd host && bash build.sh && ./build/nlc-host --info
```

The NotchLC preset lights up in the UI once `notchlc/host/build/nlc-host` exists. Quality 1–5 = Good…Best
(default 4, Optimal). Alpha is auto-detected. Personal/test use only — this is not how Notch licenses the plugin.

## Not (yet) covered
- DXV (Resolume) — Resolume Alley does this for free.
- Image-sequence input works (ffprobe sees single frames); proper `%04d` sequence handling is a planned addition.

## Licenses

Media Encoder is MIT licensed. The desktop apps include **FFmpeg** under the **LGPL** (no GPL parts: no x264/x265),
with snappy (BSD) and zimg (WTFPL). FFmpeg is a separate program inside the app; its license, version and
source links are in `vendor/ffmpeg/` inside the app (`Media Encoder.app/Contents/Frameworks/vendor/ffmpeg` on Mac,
`_internal\vendor\ffmpeg` on Windows). The macOS FFmpeg is built from source by
[`scripts/build-ffmpeg-macos.sh`](scripts/build-ffmpeg-macos.sh); the Windows one is BtbN's LGPL build
([`scripts/fetch-ffmpeg-windows.sh`](scripts/fetch-ffmpeg-windows.sh)).
