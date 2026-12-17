# Media Encoder

A free, offline desktop app that converts any video you're handed into **media-server playback formats**:
**HAP, HAP Alpha, HAP Q, ProRes 422 (Proxy / LT / 422 / HQ), ProRes 4444 / 4444 XQ** and, on Mac, **NotchLC**.
Audio can be embedded (16-bit PCM, what disguise expects) or split out to a separate 24-bit WAV.
It's built on FFmpeg (included) and made by media-server techs for media-server techs, as a replacement for
the times you'd open Adobe Media Encoder.

- One pass from your original source to the delivery format, with no lossy intermediate
- Handles odd sizes and very large frames (6K, 8K, custom aspect ratios); HAP's multiple-of-4 rule is fixed automatically
- Alpha is detected and kept; HDR sources can be tone-mapped to SDR Rec.709
- Batch queue with parallel jobs, watch folders, saved presets
- Built-in player with a technical info panel (codec, 4CC, alpha, colour tags, live decode fps)
- Works offline. Nothing to install besides the app.

## Download and install

Get the latest version from **[Releases](https://github.com/ShowReadyTools/media-encoder/releases/latest)**.

| | Download | Install |
|---|---|---|
| **Mac** (Apple Silicon, macOS 12+) | `Media-Encoder-…-macos-arm64.dmg` | Open it and drag **Media Encoder** to **Applications** |
| **Windows** (10/11, 64-bit) | `Media-Encoder-…-windows-x64-Setup.exe` | Run it (no admin rights needed). A `…-portable.zip` is there too |

**The first time you open it**, your OS warns because the app isn't signed with a paid certificate yet:

- **Mac:** click **Done**, open **System Settings > Privacy & Security**, scroll to *"Media Encoder" was blocked* and
  click **Open Anyway**. (macOS 14 and earlier: right-click the app > **Open**.) You only do this once.
- **Windows:** on *"Windows protected your PC"*, click **More info > Run anyway**.

## Quick start (60 seconds)

1. Open Media Encoder. The **System check** appears the first time; everything required should show ✓.
2. **Drop** video files or folders onto the window (or **Add files…**).
3. Pick a format, e.g. **HAP Q**, and an **Audio** mode, e.g. *No audio in .mov, write separate .wav*.
4. Check the plan box: it shows the output name, encoder and any fixes (padding, frame rate conform).
5. **Add to queue**. Finished files land next to the source as `clip_HAPQ.mov` (+ `clip_HAPQ.wav`).
6. Press **▶** on a finished job to check it in the player; press `i` for the info panel.

Press **?** in the app for the shortcut sheet and help links.

## Documentation

| | |
|---|---|
| [User guide](docs/USER-GUIDE.md) | Formats and which to choose, every option, audio, watch folders, My presets, command line |
| [Player cheat sheet](docs/PLAYER.md) | Keyboard shortcuts and what the info panel shows |
| [NotchLC](docs/NOTCHLC.md) | Why it needs Notch's plugin, Mac setup, what to use on Windows |
| [Troubleshooting and FAQ](docs/TROUBLESHOOTING.md) | System check, error hints, logs, install warnings, common questions |
| [Developing](DEVELOPING.md) | Run from source, architecture, building the apps, releasing, adding a preset |
| [Contributing](CONTRIBUTING.md) | How to send a change |

## Licenses

Media Encoder is MIT licensed. The apps include **FFmpeg** under the **LGPL** (no GPL parts, so no x264/x265),
plus snappy (BSD) and zimg (WTFPL); licence texts and source links are in `vendor/ffmpeg/` inside the app.
NotchLC encoding uses Notch's own plugin, which is not included; see [docs/NOTCHLC.md](docs/NOTCHLC.md).
