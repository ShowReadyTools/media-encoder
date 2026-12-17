# Media Encoder user guide

- [Which format should I use?](#which-format-should-i-use)
- [Adding sources](#adding-sources)
- [Output options](#output-options)
- [Audio: embedded or separate WAV](#audio-embedded-or-separate-wav)
- [The queue](#the-queue)
- [My presets](#my-presets)
- [Watch folder](#watch-folder)
- [Where files and settings go](#where-files-and-settings-go)
- [Command line](#command-line)

## Which format should I use?

Ask what the media server plays best; when in doubt these are safe defaults:

| Format | Use it for | Alpha | Size | Notes |
|---|---|---|---|---|
| **HAP** | Lots of layers, very high resolutions, fastest playback | no | smallest HAP | DXT1; visible banding on gradients |
| **HAP Alpha** | Keys, overlays, masks | **yes** | ~2× HAP | DXT5 |
| **HAP Q** | Best HAP quality: gradients, skin, text | no | ~2× HAP | DXT5-YCoCg. A good default for disguise and most servers |
| **NotchLC** (Mac only) | Highest quality GPU codec, 10-bit, alpha | auto | depends on quality 1–5 | Needs Notch's plugin; personal/test use, see [NOTCHLC.md](NOTCHLC.md) |
| **ProRes 422 Proxy / LT** | Offline, previews | no | small | |
| **ProRes 422 / 422 HQ** | Masters, servers that decode ProRes well | no | large | Hardware encoded on Apple Silicon |
| **ProRes 4444** | Masters with alpha, 4:4:4 colour | optional | very large | Software encoder for exact alpha |
| **ProRes 4444 XQ** | Highest quality masters | optional | largest | |

All formats are written as `.mov`. HAP, HAP Q and NotchLC are decoded by the server's GPU, so they play many
layers at high resolution; ProRes is decoded by the CPU (or Apple's media engine) and is much bigger on disk.

**Always encode from the original.** Every transcode loses a little, so don't go mp4 → ProRes → HAP. Media Encoder
decodes the source once and writes the delivery format directly.

## Adding sources

- **Drag and drop** files or folders anywhere onto the app window (Finder or Explorer).
- **Add files…** / **Add folder…** open the system picker; **Browse…** is a built-in file browser.
- Or paste paths into the box, one per line, and press **Add paths** (⌘/Ctrl+Enter).

A folder adds every media file directly inside it (not subfolders). Each file is analysed and shown with its
resolution, frame rate, codec, pixel format, **alpha**, audio and duration, plus warnings: sizes that aren't a
multiple of 4, variable frame rate, HDR, missing video. If a file can't be read, the card shows a plain-language
hint (for example, an unfinished copy).

## Output options

The **plan** box under the options shows exactly what will happen for each source: output path(s), encoder,
filters and notes. It updates as you change options.

| Option | What it does |
|---|---|
| **Audio** | See [Audio](#audio-embedded-or-separate-wav) |
| **Non-multiple-of-4 sizes (HAP)** | HAP needs width and height divisible by 4. **Pad** (default) keeps every pixel and adds up to 3 px of border (transparent for alpha, black otherwise). **Scale** shrinks by up to 3 px instead |
| **Frame rate** | Keep the source, or conform to 23.976 / 24 / 25 / 29.97 / 30 / 48 / 50 / 59.94 / 60. Variable-frame-rate sources (phones, screen recordings) are always conformed to their nominal rate |
| **Scale to** | `WxH`, e.g. `3840x2160`. Blank keeps the source size |
| **HAP chunks** | 0 = auto: 4 up to 1080p, 8 up to UHD, 16 above. More chunks let the server decode with more threads |
| **Alpha** | For ProRes 4444/XQ and NotchLC: **Auto** keeps alpha if the source has it; or force on / off. HAP Alpha always has alpha, HAP and HAP Q never |
| **NotchLC quality** | 1 Good, 2 Very Good, 3 Excellent, **4 Optimal** (default), 5 Best |
| **HDR sources** | **HDR → SDR Rec.709** tone-maps PQ/HLG + Rec.2020 sources (Hable curve) and tags the result Rec.709. **Off** passes HDR values through (ProRes keeps the HDR tags) |
| **Output folder** | Blank = next to the source |
| **File name** | Template: `{name}` (source name), `{suffix}` (format tag, e.g. `HAPQ`), `{preset}` (format label). Default `{name}_{suffix}` |
| **Hardware encoder** | Mac: ProRes 422 family uses Apple's hardware encoder (fast); 4444 always uses software for exact alpha. If the hardware encoder fails, the job retries in software automatically. **Off** = always software |

Existing files are **never overwritten**: `_2`, `_3`, … is added (to the video and its WAV together).

Colour: RGB and untagged sources going to ProRes are converted with Rec.709 and tagged; YUV sources going to
HAP or NotchLC use the source's own colour tags, so Rec.2020 material stays correct.

## Audio: embedded or separate WAV

| Mode | Result |
|---|---|
| **Embed audio if the source has it** (default) | Audio inside the `.mov`, if there is any |
| **Embed audio in the .mov** | 16-bit PCM inside the `.mov` (QuickTime `sowt`), the layout disguise requires |
| **No audio in .mov, write separate .wav** | Silent `.mov` + `name_SUFFIX.wav` (24-bit) next to it |
| **Embed audio AND write separate .wav** | Both |
| **Drop audio entirely** | Video only |

Many stock clips have no audio track at all; then there's nothing to embed or split.

## The queue

**Add to queue** turns every source into a job. Jobs run in parallel; set **Parallel jobs** at the top of the queue
(HAP encoding is single-threaded per job, so 2 to 4 parallel jobs use the machine better; drop to 1 for 8K+ if RAM is tight).

Per job: progress, speed and time left; **Cancel** (stops within a few seconds and deletes the unfinished file);
**▶** play the result; **Reveal** in Finder/Explorer. A failed job shows the error, a plain-language hint and a
**Copy log** button for bug reports. **Clear finished** tidies the list.

Closing the app while jobs are running asks first; quitting stops them and deletes their unfinished files.

## My presets

Set a format and all the options the way a server or show needs them, then **Save…** (top of the Output card),
type a name such as *disguise HAP Q + WAV 25p* and press Enter. Choose it from **My presets…** next time;
**✕** deletes the selected one. Presets include the output folder and file name template.

## Watch folder

For hands-off conversion, e.g. a shared "to encode" folder:

1. Set the format and options as usual (they're captured when you press Start).
2. Choose the folder, optionally tick **include subfolders**, press **Start watching**.
3. Files that **arrive afterwards** are queued once their size has stopped changing for about 6 seconds, so
   half-copied files are not picked up. Files already in the folder are left alone.

Outputs go to the output folder, or next to the source. The app recognises its own outputs by their suffix and
never re-encodes them. The watch keeps running until you press **Stop watching**, and is remembered across restarts.

## Where files and settings go

| | Mac | Windows |
|---|---|---|
| Settings, My presets, watch folder state | `~/Library/Application Support/Media Encoder` | `%APPDATA%\Media Encoder` |
| Logs (failed jobs, app.log, player) | `…/Media Encoder/logs` | `…\Media Encoder\logs` |

Set the environment variable `MEDIA_ENCODER_HOME` to use another folder. Updates: when a newer version is on
GitHub, a bar offers **Download** (opens the release page). Nothing installs itself; **Later** hides that version.
Set `MEDIA_ENCODER_NO_UPDATE_CHECK=1` to turn the check off.

## Command line

From a source checkout (see [DEVELOPING.md](../DEVELOPING.md)):

```bash
python3 -m encoder.cli -p hap_q --audio strip_wav -o ~/Desktop/out  clip1.mp4 clip2.mov
python3 -m encoder.cli -p prores_4444 --alpha on  logo_anim.mov
python3 -m encoder.cli -p notchlc --nlc-quality 5 --audio strip_wav  clip.mp4
python3 -m encoder.cli -p hap_q --tonemap sdr709  hdr_master.mov
python3 -m encoder.cli --probe clip.mp4          # media info as JSON
python3 -m encoder.cli --dry-run -p hap clip.mp4 # show the ffmpeg command only
python3 -m encoder.cli --caps                    # what this ffmpeg can do
```

Presets: `hap hap_alpha hap_q notchlc prores_proxy prores_lt prores_422 prores_hq prores_4444 prores_4444xq`.
Audio: `auto embed strip_wav embed_and_wav none`. Other flags: `--dim-fix pad|scale`, `--chunks N`, `--fps`,
`--scale WxH`, `--name TEMPLATE`, `--no-hw`, `--overwrite`. Run `python3 -m encoder.cli --help` for all of them.
