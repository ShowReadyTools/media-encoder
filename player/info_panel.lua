-- Media Player info panel for mpv.  Toggle with "i".  Press "I" (shift) for mpv's own stats.
local mp = require 'mp'
local utils = require 'mp.utils'

local visible = true
local probe = {}          -- ffprobe results for the current file
local timer = nil

local function find_ffprobe()
    for _, p in ipairs({ os.getenv("FFPROBE") or "", "/opt/homebrew/opt/ffmpeg-full/bin/ffprobe",
                         "/opt/homebrew/bin/ffprobe", "/usr/local/bin/ffprobe", "ffprobe" }) do
        if p ~= "" then
            local f = io.open(p, "r")
            if f then f:close(); return p end
            if p == "ffprobe" then return p end
        end
    end
    return "ffprobe"
end

local function run_ffprobe(path)
    local r = mp.command_native({ name = "subprocess", playback_only = false, capture_stdout = true,
        args = { find_ffprobe(), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path } })
    if not r or r.status ~= 0 or not r.stdout then return {} end
    local ok, j = pcall(utils.parse_json, r.stdout)
    if not ok or type(j) ~= "table" then return {} end
    local out = { fmt = j.format or {} }
    for _, s in ipairs(j.streams or {}) do
        if s.codec_type == "video" and not out.v then out.v = s end
        if s.codec_type == "audio" and not out.a then out.a = s end
    end
    return out
end

-- ffmpeg's NotchLC decoder always outputs an alpha plane; the truth is the QuickTime sample
-- description 'depth' field (24 = no alpha, 32 = alpha). Read it straight from the file.
local function qt_depth(path, fourcc)
    local f = io.open(path, "rb")
    if not f then return nil end
    local size = f:seek("end")
    local chunk = 4 * 1024 * 1024
    for _, off in ipairs({ 0, math.max(0, size - chunk) }) do
        f:seek("set", off)
        local buf = f:read(chunk) or ""
        local i = buf:find(fourcc, 1, true)
        while i do
            local e = i - 4            -- entry start (4-byte size precedes the format fourcc)
            if e >= 1 and e + 83 <= #buf then
                local d = buf:byte(e + 82) * 256 + buf:byte(e + 83)
                local w = buf:byte(e + 32) * 256 + buf:byte(e + 33)
                if (d == 24 or d == 32) and w > 0 then f:close(); return d end
            end
            i = buf:find(fourcc, i + 1, true)
        end
    end
    f:close()
    return nil
end

local function esc(s)
    s = tostring(s or "")
    return (s:gsub("\\", "\\\\"):gsub("{", "\\{"):gsub("}", "\\}"))
end

local function fmt_size(b)
    b = tonumber(b) or 0
    if b > 1e9 then return string.format("%.2f GB", b / 1e9) end
    if b > 1e6 then return string.format("%.1f MB", b / 1e6) end
    return string.format("%.0f kB", b / 1e3)
end

local function fmt_rate(b)
    b = tonumber(b) or 0
    if b <= 0 then return "–" end
    return string.format("%.1f Mbit/s", b / 1e6)
end

local function fmt_time(t)
    t = tonumber(t) or 0
    local h = math.floor(t / 3600); local m = math.floor(t % 3600 / 60); local s = t % 60
    if h > 0 then return string.format("%d:%02d:%05.2f", h, m, s) end
    return string.format("%02d:%05.2f", m, s)
end

local function fps_of(s)
    local r = s and s.r_frame_rate or nil
    if not r then return nil end
    local n, d = r:match("^(%d+)/(%d+)$")
    if n and tonumber(d) > 0 then
        local f = tonumber(n) / tonumber(d)
        if tonumber(d) == 1001 then return string.format("%.3f", f) end
        return (f == math.floor(f)) and tostring(math.floor(f)) or string.format("%.3f", f)
    end
    return r
end

local function g(prop, default)
    local v = mp.get_property(prop)
    if v == nil or v == "" then return default end
    return v
end

local function gn(prop)
    return mp.get_property_number(prop)
end

local function build()
    local v, a, f = probe.v or {}, probe.a or nil, probe.fmt or {}
    local w, h = g("video-params/w", v.width or "?"), g("video-params/h", v.height or "?")
    local codec = v.codec_name or g("video-format", "?")
    local tag = v.codec_tag_string or ""
    if tag ~= "" and not tag:match("^%[") then codec = codec .. "  [" .. tag .. "]" end
    local prof = v.profile or ""
    if prof ~= "" and prof ~= "unknown" then codec = codec .. "  " .. prof end
    local depth = v.bits_per_raw_sample or ""
    local pix = v.pix_fmt or g("video-params/pixelformat", "?")
    if depth == "" then
        depth = (pix:match("(%d%d)le") or pix:match("(%d%d)be") or "8")
    end
    local alpha = g("video-params/alpha", nil)
    local alpha_s
    if probe.qt_depth then
        alpha_s = (probe.qt_depth == 32) and "yes (file depth 32)" or "no (file depth 24)"
    else
        alpha_s = (alpha and alpha ~= "no") and ("yes (" .. alpha .. ")") or ((pix:find("a") and (pix:find("rgba") or pix:find("yuva") or pix:find("argb") or pix:find("bgra") or pix:find("gbrap"))) and "yes" or "no")
    end
    local cs = v.color_space or g("video-params/colormatrix", "?")
    local trc = v.color_transfer or g("video-params/gamma", "?")
    local pri = v.color_primaries or g("video-params/primaries", "?")
    local rng = v.color_range or g("video-params/colorlevels", "?")
    local hdr = (trc == "smpte2084" or trc == "arib-std-b67") and "  ◆ HDR" or ""
    local fps = fps_of(v) or g("container-fps", "?")
    local nbf = v.nb_frames or g("estimated-frame-count", "?")
    local dur = f.duration or g("duration", 0)
    local bitrate = v.bit_rate or f.bit_rate
    local size = f.size or g("file-size", 0)

    -- live
    local pos = gn("time-pos") or 0
    local frame = gn("estimated-frame-number") or 0
    local vfps = gn("estimated-vf-fps")
    local drops = (gn("frame-drop-count") or 0)
    local ddrops = (gn("decoder-frame-drop-count") or 0)
    local hw = g("hwdec-current", "no")
    local dfps = gn("display-fps")
    local paused = mp.get_property_bool("pause") and "  ⏸" or ""

    local L = {}
    local function row(k, val) L[#L + 1] = string.format("{\\b1}%-11s{\\b0}%s", esc(k), esc(val)) end
    row("file", g("filename", "?"))
    row("video", string.format("%s×%s  %s fps  %s frames  %s", w, h, fps, nbf, fmt_time(dur)))
    row("codec", codec)
    row("pixels", string.format("%s  %s-bit  alpha: %s", pix, depth, alpha_s))
    row("colour", string.format("%s / %s / %s / %s%s", pri, trc, cs, rng, hdr))
    row("data", string.format("%s  %s", fmt_size(size), fmt_rate(bitrate)))
    if a then
        row("audio", string.format("%s  %sch  %s Hz  %s", a.codec_name or "?", a.channels or "?", a.sample_rate or "?",
            (a.bits_per_raw_sample or a.bits_per_sample or "") ~= "" and ((a.bits_per_raw_sample or a.bits_per_sample) .. "-bit") or (a.sample_fmt or "")))
    else
        row("audio", "none")
    end
    L[#L + 1] = ""
    row("playback", string.format("%s  frame %d%s", fmt_time(pos), frame, paused))
    row("decode", string.format("%s fps  dropped %d (decoder %d)  hwdec: %s  display %s Hz",
        vfps and string.format("%.1f", vfps) or "–", drops, ddrops, hw, dfps and string.format("%.0f", dfps) or "?"))
    row("keys", "i panel  I stats  space pause  ←/→ 5s  ,/. frame  L loop  s screenshot  q quit")

    local text = table.concat(L, "\\N")
    local lines = #L
    local box_h = 34 + lines * 25
    local box = string.format("{\\an7\\pos(0,0)\\bord0\\shad0\\1c&H101010&\\1a&H50&\\p1}m 0 0 l 980 0 980 %d 0 %d{\\p0}", box_h, box_h)
    local style = "{\\an7\\pos(16,14)\\fs18\\bord1\\shad0\\1c&HEDEDED&\\3c&H000000&\\fnMenlo}"
    return box .. "\n" .. style .. text
end

local function draw()
    if not visible then mp.set_osd_ass(1280, 720, ""); return end
    local ok, txt = pcall(build)
    mp.set_osd_ass(1280, 720, ok and txt or ("{\\an7}info panel error: " .. tostring(txt)))
end

local function on_loaded()
    local path = mp.get_property("path")
    probe = path and run_ffprobe(path) or {}
    probe.qt_depth = nil
    if path and probe.v and probe.v.codec_name == "notchlc" then
        probe.qt_depth = qt_depth(path, "nclc")
    end
    draw()
end

mp.register_event("file-loaded", on_loaded)
mp.add_key_binding("i", "toggle", function() visible = not visible; draw() end)
timer = mp.add_periodic_timer(0.5, draw)
