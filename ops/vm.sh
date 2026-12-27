#!/usr/bin/env bash
# One ephemeral Ubuntu VM, attached to a dedicated, preconfigured Cloudflare Tunnel.
set -euo pipefail
: "${ORION_UID:?missing Orion UID}" "${ORION_ORIGIN:?missing HTTPS tunnel origin}" "${TUNNEL_FILE:?missing tunnel token file}"
[[ "$ORION_ORIGIN" =~ ^https://[a-zA-Z0-9.-]+$ && -s "$TUNNEL_FILE" ]]
command -v multipass >/dev/null
umask 077
output=$(mktemp -d)
vm="orion-$(openssl rand -hex 6)"
multipass launch 24.04 --name "$vm" --cpus 2 --memory 3G --disk 12G
cleanup() {
  multipass delete --purge "$vm"
}
trap cleanup EXIT
multipass transfer "$(dirname "$0")/linux.py" "$vm:linux.py"
multipass transfer "$TUNNEL_FILE" "$vm:tunnel-token"
multipass exec "$vm" -- bash -eu -c '
  chmod 600 tunnel-token
  sudo apt-get update -qq
  sudo apt-get install -y python3-venv curl
  python3 -m venv runtime
  runtime/bin/pip install playwright
  runtime/bin/playwright install --with-deps chromium
  curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg | sudo tee /usr/share/keyrings/cloudflare-main.gpg >/dev/null
  echo "deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main" | sudo tee /etc/apt/sources.list.d/cloudflared.list
  sudo apt-get update -qq
  sudo apt-get install -y cloudflared
  sudo shutdown -h +32
  nohup cloudflared tunnel run --token-file "$HOME/tunnel-token" >tunnel.log 2>&1 </dev/null &
'
multipass exec "$vm" -- env ORION_UID="$ORION_UID" ORION_ORIGIN="$ORION_ORIGIN" runtime/bin/python linux.py &
pid=$!
for i in {1..30}; do
  if multipass exec "$vm" -- test -s device.json; then
    multipass transfer "$vm:device.json" "$output/device.json"
    printf 'DEVICE_SESSIONS saved in %s/device.json\n' "$output"
    wait "$pid"
    exit
  fi
  sleep 1
done
exit 1
