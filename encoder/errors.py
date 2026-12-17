"""Turn ffmpeg / nlc-host error output into one plain-language sentence.

The raw log is still kept on the job (and can be copied from the UI); this only adds
a hint that a media-server tech can act on without reading ffmpeg's output.
"""
import re

# (pattern, explanation). First match wins, so put specific patterns before generic ones.
_RULES = [
    (r"No space left on device",
     "The output drive is full. Free up space or choose another output folder."),
    (r"Permission denied|Operation not permitted|Access is denied",
     "The app isn't allowed to write there. Choose another output folder. On macOS, check "
     "System Settings > Privacy & Security > Files and Folders."),
    (r"Read-only file system",
     "The output location is read-only. Choose another output folder."),
    (r"Unknown encoder 'hap'|Encoder hap not found|Unknown encoder 'prores_ks'",
     "This ffmpeg can't write this format. Run the system check (top right) to see which ffmpeg is in use."),
    (r"moov atom not found|Invalid data found when processing input|End of file|Truncating packet",
     "The source file looks incomplete or damaged (often a copy that hasn't finished). "
     "Re-copy or re-download it and try again."),
    (r"does not contain any stream|Output file .* does not contain any stream",
     "The source has no usable video or audio stream."),
    (r"height not divisible by|width not divisible by|dimensions not set|must be a multiple of",
     "The frame size isn't allowed for this format. Use the 'Non-multiple-of-4 sizes' option, "
     "or set a Scale."),
    (r"Cannot allocate memory|Out of memory|malloc of size",
     "The computer ran out of memory. Reduce 'Parallel jobs' to 1 and try again; very large "
     "frames (8K and up) need a lot of RAM."),
    (r"Error initializing output stream|Error while opening encoder",
     "The encoder refused these settings. Try another preset, or turn off the hardware encoder."),
    (r"Conversion failed!",
     "ffmpeg stopped with an error. Copy the log and include it in a bug report."),
]
_COMPILED = [(re.compile(p, re.IGNORECASE), msg) for p, msg in _RULES]


def explain(stderr):
    """Plain-language hint for an error log, or '' if nothing matched."""
    text = stderr or ""
    for rx, msg in _COMPILED:
        if rx.search(text):
            return msg
    return ""
