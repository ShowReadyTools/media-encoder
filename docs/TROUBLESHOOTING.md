# Troubleshooting and FAQ

## First stop: System check

Click **System check** (top right). It lists FFmpeg (and whether it's the bundled one), HAP, ProRes, hardware ProRes,
HDR → SDR, NotchLC, the player and the settings folder, each with ✓ / ✗ and a **Fix** line. After installing
something, press **Check again**.

## A job failed

The job shows the error, a plain-language hint when the cause is recognised, and **Copy log**. The same log is saved
in the logs folder (`~/Library/Application Support/Media Encoder/logs` on Mac, `%APPDATA%\Media Encoder\logs` on Windows).

| Hint / symptom | What to do |
|---|---|
| Output drive is full | Free space or pick another output folder. HAP and ProRes files are big |
| Not allowed to write there | Pick another output folder. Mac: System Settings > Privacy & Security > Files and Folders |
| Source looks incomplete or damaged | Usually a copy or download that hasn't finished. Copy it again |
| Frame size isn't allowed | Use **Non-multiple-of-4 sizes** or **Scale** |
| Ran out of memory | Set **parallel jobs** to 1; 8K+ frames need a lot of RAM |
| Encoder refused these settings | Try another preset, or set **Hardware encoder** to Off |

For a bug report: open an issue on GitHub with the copied log and, if possible, the source's media info
(**i** in the player, or `python3 -m encoder.cli --probe file`).

## Installing and opening

| Problem | Fix |
|---|---|
| Mac: "Apple could not verify…" / "can't be opened" | System Settings > Privacy & Security > **Open Anyway** (macOS 15+), or right-click > **Open** (macOS 14 and earlier). Once only |
| Windows: "Windows protected your PC" | **More info > Run anyway** |
| Mac asks whether the app may accept incoming network connections | Either answer works. The app talks only to itself on 127.0.0.1 |
| The UI opened in a browser tab instead of its own window | The app falls back to the browser if its window can't open; `logs/app.log` says why. Drag and drop only works in the app window |
| Dropping a file in a browser tab does nothing | Browsers can't see a file's location. Use the app window, **Add files…**, or paste the path |
| Intel Mac | Not supported by the download yet. Run from source with Homebrew's `ffmpeg-full` ([DEVELOPING.md](../DEVELOPING.md)) |

## FAQ

**Do I need to install FFmpeg or Python?** No. Both are inside the app.

**Does it work offline?** Yes. Only the optional update check uses the internet, and it stays silent offline.

**Is NotchLC available?** Mac only, after installing Notch's free plugin, and for personal/test files. See [NOTCHLC.md](NOTCHLC.md).

**Why is my HAP file bigger/smaller than expected?** HAP sizes depend mostly on resolution, not content: HAP Q and HAP Alpha
are about twice HAP. ProRes sizes depend on the profile.

**The output is 2–3 px larger than the source.** HAP needs sizes divisible by 4, so the default **Pad** adds a
transparent/black border of up to 3 px. Choose **Scale** if you'd rather lose those pixels.

**My phone footage was re-timed.** Variable-frame-rate sources are conformed to their nominal frame rate, because
media servers need constant frame rates.

**Will it overwrite files?** Never; it adds `_2`, `_3`, ….

**Where are my presets and settings?** See "Where files and settings go" in the [user guide](USER-GUIDE.md#where-files-and-settings-go).
They survive updates and uninstalling.
