#!/usr/bin/env bash
# Stops and removes the Task Scheduler Dashboard systemd service.
# config.json, auth.json, audit.sqlite3 and your systemd user timers are kept, and
# lingering stays on (turn it off with: sudo loginctl disable-linger <user>).
set -euo pipefail

SERVICE=task-scheduler-dashboard
UNIT=/etc/systemd/system/$SERVICE.service

[ "$(id -u)" -eq 0 ] || { echo "Run with sudo: sudo $0" >&2; exit 1; }
if [ ! -f "$UNIT" ]; then echo "Not installed."; exit 0; fi
systemctl disable --now "$SERVICE"
rm -f "$UNIT"
systemctl daemon-reload
systemctl reset-failed "$SERVICE" 2>/dev/null || true
echo "Removed. config.json, auth.json, audit.sqlite3 and your timers are kept."
