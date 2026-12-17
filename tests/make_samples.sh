#!/bin/bash
# Generate synthetic test clips into ../samples (3 seconds each).
set -e
D="$(cd "$(dirname "$0")/.." && pwd)/samples"
mkdir -p "$D"
# 1080p25 H.264 with stereo audio
ffmpeg -hide_banner -loglevel error -y -f lavfi -i "testsrc2=size=1920x1080:rate=25" -f lavfi -i "sine=frequency=440:sample_rate=48000" -f lavfi -i "sine=frequency=880:sample_rate=48000" -filter_complex "[1:a][2:a]join=inputs=2:channel_layout=stereo[a]" -map 0:v -map "[a]" -t 3 -c:v libx264 -pix_fmt yuv420p -c:a aac "$D/test_1080p25_stereo.mp4"
# 1366x768 ProRes 4444 with alpha (moving circle), no audio
ffmpeg -hide_banner -loglevel error -y -f lavfi -i "testsrc2=size=1366x768:rate=30,format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*gt(hypot(X-W/2-200*sin(T),Y-H/2),200)'" -t 3 -c:v prores_ks -profile:v 4 -pix_fmt yuva444p10le "$D/test_1366x768_alpha.mov"
# UHD 50p, mono audio
ffmpeg -hide_banner -loglevel error -y -f lavfi -i "testsrc2=size=3840x2160:rate=50" -f lavfi -i "sine=frequency=330:sample_rate=48000" -map 0:v -map 1:a -t 2 -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a aac "$D/test_uhd50_mono.mp4"
ls -la "$D"
