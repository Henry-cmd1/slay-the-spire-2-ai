#!/usr/bin/env bash
# Copy the monitor's data from the repo's `live` branch into the Claude project's files
# (/mnt/project-files/monitor-data), where the private claude.ai monitor page reads it.
# Run by an hourly scheduled task in a Claude cloud session. Usage: sync_monitor_files.sh [dest]
set -euo pipefail
DEST="${1:-/mnt/project-files/monitor-data}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
git clone -q --depth 1 -b live --single-branch https://github.com/Henry-cmd1/slay-the-spire-2-ai "$WORK/live"
mkdir -p "$DEST"
SOURCE="$WORK/live"
if [ ! -f "$WORK/live/monitor/index.json" ]; then
  # Training PC still on the older publish script: build the summary from the raw files,
  # keeping the best-three replays between runs in $DEST/top.
  git clone -q --depth 1 https://github.com/Henry-cmd1/slay-the-spire-2-ai "$WORK/main"
  [ -f "$WORK/main/simulator/monitor_data.py" ] || { rm -rf "$WORK/main"; \
    git clone -q --depth 1 -b monitor/rebuild https://github.com/Henry-cmd1/slay-the-spire-2-ai "$WORK/main"; }
  mkdir -p "$WORK/live/monitor"
  [ -d "$DEST/top" ] && cp -r "$DEST/top" "$WORK/live/monitor/top"
  python3 -I "$WORK/main/simulator/monitor_data.py" --local "$WORK/live" --out "$WORK/out" >/dev/null
  rm -rf "$DEST/top" && cp -r "$WORK/live/monitor/top" "$DEST/top"
  SOURCE="$WORK/out"
fi
rm -rf "$DEST/monitor.new"
cp -r "$SOURCE/monitor" "$DEST/monitor.new"
rm -rf "$DEST/monitor.old"
[ -d "$DEST/monitor" ] && mv "$DEST/monitor" "$DEST/monitor.old"
mv "$DEST/monitor.new" "$DEST/monitor"
rm -rf "$DEST/monitor.old"
echo "synced $(du -sh "$DEST/monitor" | cut -f1) at $(date -u +%FT%TZ)"
