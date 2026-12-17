# nlc-host — NotchLC encoding without Adobe

Drives the encoder inside the free **NotchLC Adobe CC plugin** directly, using the plugin's own
embedded export session (the MIT-licensed [codec-foundation](https://github.com/codec-foundation/adobe-cc)),
so no Adobe application or SDK is involved. Personal test-file use only.

How it works: the plugin bundle exports the whole foundation API (`CodecRegistry`, `Exporter`,
`MovieWriter`, `NotchLCMetalEncoder`). `nlc-host` dlopens the bundle, then a small driver library
constructs `Encoder → MovieWriter → Exporter` exactly as the plugin's Premiere glue does, and feeds it
raw frames from stdin (produced by ffmpeg). Output is a standard NotchLC `.mov`.

Headers in `include/` are pinned to foundation commit `efc0162` (Feb 2020), which matches the symbol
signatures compiled into plugin 1.4.3. `libav_stub.h` replaces the FFmpeg headers (only opaque types needed).

## Build (macOS, Apple Silicon)

```bash
./build.sh                 # needs Xcode command line tools (clang++)
./build/nlc-host --info    # prints the codec's 4CC, quality levels, GPU name
```

The plugin binary is located automatically from `../extracted/...` or the installed Adobe plug-in folder;
override with `--plugin PATH` or `NOTCHLC_PLUGIN=PATH`.

## Encode (manual)

```bash
ffmpeg -v error -i in.mp4 -f rawvideo -pix_fmt bgra -vf vflip - \
  | ./build/nlc-host --out out.mov --width 1920 --height 1080 --fps 25/1 --frames 250 --quality <Q>
```

- `--layout bgra|argb`, `--origin bottom|top`, `--bits 8|16|16_32k` describe the stdin frames.
  Premiere feeds the plugin BGRA, bottom-left, 8-bit or 16-bit (0–32768 scale) — those are the safe defaults.
  For 16-bit use `-pix_fmt bgra64le` and `--bits 16_32k`.
- Audio: `ffmpeg -i in.mp4 -vn -f s16le -ac 2 -ar 48000 audio.raw` then `--audio-raw audio.raw --audio-channels 2 --audio-rate 48000`.
- `--moov-early 1` reserves the header at the file start (needs `--frames`); if the guess is too small the run
  exits with code 3 — rerun with `--moov-early 0`.

The Python side (`encoder/notchlc.py`) wraps all of this for the Media Encoder UI.
