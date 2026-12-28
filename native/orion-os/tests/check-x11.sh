#!/bin/bash
# Run only under an isolated X server (1600x940), with Xfwm4 and Orion AI installed.
set -eu
cd "$(dirname "$0")"
log=$(mktemp)
/usr/bin/python3 -Es buttons.py >"$log" &
buttons=$!
trap 'kill "$buttons" 2>/dev/null || true; rm -f "$log"' EXIT
for attempt in {1..100}; do
    kill -0 "$buttons" 2>/dev/null || exit 1
    if xdotool search --onlyvisible --name '^Prova Orion AI$' >/dev/null; then break; fi
    sleep .1
done
xdotool search --onlyvisible --name '^Prova Orion AI$' >/dev/null
bash check.sh
test "$(grep -c '^Click ' "$log")" -eq 8
