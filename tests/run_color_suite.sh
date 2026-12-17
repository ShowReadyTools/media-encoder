#!/bin/bash
# Encode every colorimetry master with the given presets, then produce a report per master.
#   bash tests/run_color_suite.sh                      # default presets
#   bash tests/run_color_suite.sh notchlc hap_q        # only these
#   MASTERS="colorchart ramps" bash tests/run_color_suite.sh
cd "$(dirname "$0")/.."
PRESETS=${@:-notchlc hap_q hap prores_hq prores_4444}
MASTERS=${MASTERS:-colorchart smptehdbars pal100bars ramps huesat zoneplate alpha_edges allrgb}
M=samples/colorimetry/master; E=samples/colorimetry/enc; R=samples/colorimetry/report
mkdir -p "$E" "$R"
for m in $MASTERS; do
  [ -f "$M/$m.mov" ] || { echo "skip $m (no master)"; continue; }
  for p in $PRESETS; do
    echo "== $m -> $p"
    python3 -m encoder.cli -p $p -o "$E" --overwrite "$M/$m.mov" 2>&1 | grep -E "FAILED|done in" | sed 's/^/   /'
  done
  python3 tests/color_report.py "$M/$m.mov" "$E"/${m}_*.mov --out "$R" | sed -n '3,$p' | grep -v "^heatmaps\|^$"
  echo
done
echo "reports + heatmaps in $R"
