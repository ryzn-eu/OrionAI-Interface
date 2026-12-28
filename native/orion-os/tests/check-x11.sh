#!/bin/bash
# Run only under an isolated X server (1600x940), with Xfwm4 and Orion AI installed.
set -eu
cd "$(dirname "$0")"
log=$(mktemp)
/usr/bin/python3 -Es buttons.py >"$log" &
buttons=$!
trap 'kill "$buttons" 2>/dev/null || true; rm -f "$log"' EXIT
sleep 1
bash check.sh
test "$(grep -c '^Click ' "$log")" -eq 8
