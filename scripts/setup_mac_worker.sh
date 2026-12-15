#!/bin/bash
# One-time setup of the Mac laptop as a second training machine (macOS, Apple Silicon).
#   bash scripts/setup_mac_worker.sh            # build runner, smoke test, install launchd job (loaded)
#   bash scripts/setup_mac_worker.sh --no-launchd
# Needs: Steam + Slay the Spire 2 installed, python3 with numpy and psutil, git.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m pip install -q numpy psutil
python3 simulator/setup_headless.py
python3 simulator/first_fight.py --smoke | tail -1
[ "${1:-}" = "--no-launchd" ] && exit 0

mkdir -p ~/sts2-ai
PLIST=~/Library/LaunchAgents/com.sts2.macworker.plist
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
 <key>Label</key><string>com.sts2.macworker</string>
 <key>ProgramArguments</key><array>
  <string>/usr/bin/caffeinate</string><string>-ims</string>
  <string>$(command -v python3)</string><string>$PWD/scripts/mac_worker.py</string>
  <string>--workers</string><string>${MAC_WORKERS:-4}</string>
 </array>
 <key>WorkingDirectory</key><string>$PWD</string>
 <key>RunAtLoad</key><true/><key>KeepAlive</key><true/>
 <key>ProcessType</key><string>Interactive</string>
 <key>StandardErrorPath</key><string>$HOME/sts2-ai/launchd.err</string>
</dict></plist>
PL
launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"
echo "Loaded. The worker idles on battery and trains on AC. Stop: touch ~/sts2-ai/mac_worker.stop; launchctl unload $PLIST"
