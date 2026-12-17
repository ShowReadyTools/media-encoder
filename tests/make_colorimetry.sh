#!/bin/bash
# Generate lossless 16-bit RGB colorimetry masters (FFV1 rgb48le in .mov) into samples/colorimetry/master/.
# Run on the Mac (uses ffmpeg-full 9 for colorchart/zoneplate). Encode these with any preset, then run
#   python3 tests/color_report.py samples/colorimetry/master/<name>.mov <encoded files...>
set -e
FF=${FF:-/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg}
D="$(cd "$(dirname "$0")/.." && pwd)/samples/colorimetry/master"
mkdir -p "$D"
N=${FRAMES:-25}     # frames per clip (all static except zoneplate), 25 fps
go() {  # go <name> <input args...>   (PIX=gbrap16le go ... for alpha)
  local name=$1; shift; echo "== $name"
  "$FF" -hide_banner -v error -y "$@" -c:v ffv1 -level 3 -pix_fmt "${PIX:-rgb48le}" -r 25 "$D/$name.mov"
}

# 1) Macbeth ColorChecker (24 patches), 1080p, 16-bit source
go colorchart   -f lavfi -i "colorchart=patch_size=240x180:preset=reference,format=gbrpf32le,scale=1920:1080:flags=neighbor" -t $((N/25)) -frames:v $N
# 2) SMPTE HD bars (incl. pluge, 75%/100% chips)
go smptehdbars  -f lavfi -i "smptehdbars=size=1920x1080:rate=25" -frames:v $N
# 3) 100% PAL bars (full saturation)
go pal100bars   -f lavfi -i "pal100bars=size=1920x1080:rate=25" -frames:v $N
# 4) 10-bit ramps: gray + R + G + B horizontal ramps, 1024 levels across 1920px, for banding checks
go ramps        -f lavfi -i "nullsrc=size=1920x1080:rate=25,format=gbrp16le,geq=r='X*65535/1919*(lt(Y,270)+gte(Y,270)*lt(Y,540))':g='X*65535/1919*(lt(Y,270)+gte(Y,540)*lt(Y,810))':b='X*65535/1919*(lt(Y,270)+gte(Y,810))'" -frames:v $N
# 5) Saturation/hue sweep: hue around, saturation vertical (HSV -> RGB via geq, 16-bit)
go huesat       -f lavfi -i "nullsrc=size=1920x1080:rate=25,format=gbrp16le,geq=r='65535*(1-(1-Y/1079)+(1-Y/1079)*clip(abs(mod(X/1920*6,6)-3)-1,0,1))':g='65535*(1-(1-Y/1079)+(1-Y/1079)*clip(2-abs(mod(X/1920*6,6)-2),0,1))':b='65535*(1-(1-Y/1079)+(1-Y/1079)*clip(2-abs(mod(X/1920*6,6)-4),0,1))'" -frames:v $N
# 6) Zone plate (frequency sweep, animated) – detail/ringing/chroma subsampling check
go zoneplate    -f lavfi -i "zoneplate=size=1920x1080:rate=25:precision=12:xo=-960:yo=-540:kx2=16:ky2=9:kt=4,format=gbrp16le" -frames:v $N
# 7) All 16.7M RGB colours in one 4096x4096 frame (3 frames) – exhaustive colour error map
go allrgb       -f lavfi -i "allrgb=rate=25" -frames:v 3
# 8) Alpha test: soft + hard alpha edges over a colour chart (gbrap16)
PIX=gbrap16le go alpha_edges  -f lavfi -i "colorchart=patch_size=240x180:preset=reference,format=gbrapf32le,scale=1920:1080:flags=neighbor,format=gbrap16le,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='clip(65535*(0.5+0.5*sin(X/80))*gt(Y,540)+65535*lt(Y,540)*gt(mod(X,160),80),0,65535)'" -frames:v $N

ls -la "$D"
