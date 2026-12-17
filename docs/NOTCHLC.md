# NotchLC in Media Encoder: what to know before you use it

**Short version:** HAP, HAP Q, HAP Alpha and every ProRes preset work out of the box on Mac and Windows.
**NotchLC is different.** It only works on a Mac, it needs a free plugin from Notch that you download yourself,
and it is meant for **personal and test files only**. For paid or delivered work, encode NotchLC with Adobe
Media Encoder and Notch's plugin (see "What to use instead" below).

## Why NotchLC needs an extra install

FFmpeg, which does all the other encoding in this app, can *play* NotchLC but cannot *write* it.
Only Notch's own encoder can write NotchLC, and Notch ships it inside a free plugin for Adobe
Premiere, After Effects and Media Encoder.

The plugin is built in two layers:

| Layer | Who wrote it | License | Can we ship it? |
|---|---|---|---|
| **Codec Foundation**: the plugin framework (export session, frame handling, QuickTime writer) | disguise and 10bitFX (Notch), [open source](https://github.com/codec-foundation/adobe-cc) | MIT | Yes. Our `notchlc/host/include/` headers come from it, with its MIT notice. |
| **NotchLC encoder**: the part that actually compresses the frames (`NotchLCMetalEncoder` on Mac) | Notch | Proprietary, closed source | **No.** It isn't in the open source repo, and it may not be copied or redistributed. |

Media Encoder's small helper program, `nlc-host`, loads the plugin you installed. It talks to the plugin
through the open Codec Foundation interface, just as Premiere would, and feeds it frames from FFmpeg.
**The encoding itself is still done by Notch's closed encoder, inside Notch's plugin.** We only replaced
the Adobe app around it. That's why:

- the app can't include NotchLC; each user downloads Notch's plugin,
- it only works with the plugin version we tested (macOS plugin **1.4.3**), and
- Notch provides the free plugin for Adobe apps. For building NotchLC encoding into other software, Notch
  offers a commercial SDK ([notchlc.notch.one](https://notchlc.notch.one/)). Running the plugin from our own host
  isn't something Notch has approved, which is why the app labels it personal/test use.

## Setup on a Mac (Apple Silicon)

1. Download the **NotchLC Adobe CC plugin for macOS (1.4.3)** installer (`.pkg`) from
   [notchlc.notch.one](https://notchlc.notch.one/) and **run it**. You don't need Adobe installed. It installs to
   `/Library/Application Support/Adobe/Common/Plug-ins/7.0/MediaCore/`.
2. In Media Encoder open **System check** and press **Check again**. "NotchLC" should show ✓ with
   "NotchLC by 10bit FX", and the NotchLC preset becomes available.

The app includes its own small helper (`nlc-host`) that loads the installed plugin. To use a plugin from somewhere
else (for example an unpacked copy), set `NOTCHLC_PLUGIN` to its `NotchLCPremierePlugin.bundle`.

From source, build the helper once (needs Xcode command line tools): `bash notchlc/host/build.sh`.

If Notch releases a new plugin version, keep using 1.4.3 until it has been tested with Media Encoder.

## Windows

**Not supported.** Notch's Windows plugin (1.3.1) is a separate Windows build, and `nlc-host` has only
been written and tested against the Mac plugin (it uses Apple's Metal GPU encoder). On Windows the NotchLC preset is hidden and the
System check shows "Mac only for now".

## What to use instead (Windows, or any paid work)

- **Adobe Media Encoder + Notch's free plugin**: the supported route on both Mac and Windows. A one-month
  Creative Cloud plan is enough for a job.
- **Notch** itself can export NotchLC, if you have a Notch licence.
- **Pick another codec**: if the media server plays HAP Q or ProRes, those are fully supported here.
  For HAP, HAP Q and NotchLC, Media Encoder encodes in **one pass from your original source**. Don't make a
  ProRes intermediate first, because every extra transcode loses quality.

## Could Media Encoder get its own NotchLC encoder?

Possibly, but not soon:

- The open source Codec Foundation has **no** NotchLC encoder in it, so there is nothing MIT-licensed to build on.
- FFmpeg's NotchLC *decoder* documents the file format well enough that a from-scratch encoder is
  technically possible. It would be a substantial project, and matching Notch's quality and decode speed is
  the hard part. Before anyone starts, ask Notch whether they would allow it, or license their SDK for a free tool.
