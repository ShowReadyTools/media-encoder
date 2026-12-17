# Player cheat sheet

The player is **mpv** (FFmpeg's decoders, so it plays HAP, HAP Q, HAP Alpha, NotchLC, DXV, ProRes and practically
anything else) with a technical info panel. Open it with the **▶** buttons next to sources and finished jobs, or,
from a source checkout on Mac, with `player/Media Player.command`.

It needs mpv installed once: **Mac** `brew install mpv`, **Windows** download it from
[mpv.io/installation](https://mpv.io/installation/) and put `mpv.exe` on your PATH. The System check shows whether it's found.

## Keys

| Key | Does |
|---|---|
| `Space` | Play / pause |
| `L` (Shift+L) | **Loop** the current file on / off |
| `.` / `,` | Step one frame forward / back |
| `←` / `→` | Seek 5 s back / forward (`↑` / `↓` = 1 min) |
| `[` / `]` | Slower / faster playback (`Backspace` resets) |
| `f` | Fullscreen |
| `i` | **Info panel** on / off (on by default) |
| `I` (Shift+I) | mpv's own detailed stats |
| `a` | Alpha background: checkerboard / plain (mpv 0.38+) |
| `t` | HDR tone-mapping curve: hable / clip / bt.2390 |
| `s` | Screenshot: 16-bit PNG to the Desktop |
| `m`, `9` / `0` | Mute, volume down / up |
| `q` | Quit the player |

## Info panel

- **Codec** and QuickTime **4CC** (e.g. `Hap5`, `nclc`, `apch`), resolution, frame rate, frame count, duration
- **Pixel format**, **bit depth** and **alpha** (for NotchLC read from the file header, because FFmpeg always reports an alpha plane)
- **Colour**: primaries, transfer, matrix, range; HDR (PQ/HLG) is flagged
- **Bitrate** and **audio** (codec, channels, sample rate, bit depth)
- **Live**: decode fps, dropped frames and `hwdec` (whether the GPU/media engine is decoding)

Alpha is shown over a checkerboard. HDR files are tone-mapped for your (SDR) screen; that only affects the preview.

Why does NotchLC or ProRes play smoothly? NotchLC is designed to be cheap to decode and FFmpeg spreads it over all
CPU cores; ProRes uses Apple's hardware decoder where available (check `hwdec`). Watch decode fps and dropped
frames on your largest files to see the headroom. Playback here says nothing about a media server's GPU decode.
