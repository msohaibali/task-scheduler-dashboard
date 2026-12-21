#!/usr/bin/env bash
# Installs Task Scheduler Dashboard as a systemd service that starts at boot.
# Run once with sudo from the account the dashboard should run as:
#   sudo ./scripts/linux/install-service.sh            # runs as you ($SUDO_USER)
#   sudo ./scripts/linux/install-service.sh someuser   # runs as another account
# The dashboard manages that account's systemd user timers, so lingering is turned
# on for it: its timers then run from boot, whether or not it is signed in.
set -euo pipefail

SERVICE=task-scheduler-dashboard
UNIT=/etc/systemd/system/$SERVICE.service

[ "$(id -u)" -eq 0 ] || { echo "Run with sudo: sudo $0 ${1:-}" >&2; exit 1; }
command -v systemctl >/dev/null || { echo "systemd was not found. This script needs a systemd-based Linux." >&2; exit 1; }

RUN_AS=${1:-${SUDO_USER:-}}
[ -n "$RUN_AS" ] && [ "$RUN_AS" != root ] || { echo "Name the account to run as: sudo $0 <user>. Running as root is not supported." >&2; exit 1; }
id "$RUN_AS" >/dev/null 2>&1 || { echo "No such user: $RUN_AS" >&2; exit 1; }
RUN_UID=$(id -u "$RUN_AS")
RUN_HOME=$(getent passwd "$RUN_AS" | cut -d: -f6)

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
[ -f "$ROOT/app.py" ] || { echo "app.py not found in $ROOT." >&2; exit 1; }
sudo -u "$RUN_AS" test -r "$ROOT/app.py" || { echo "$RUN_AS cannot read $ROOT. Move the project somewhere that account can read." >&2; exit 1; }

# uv is usually installed per user in ~/.local/bin, which sudo's PATH does not include.
UV=$(sudo -u "$RUN_AS" -H bash -lc 'command -v uv || true')
[ -n "$UV" ] || UV="$RUN_HOME/.local/bin/uv"
[ -x "$UV" ] || { echo "uv was not found for $RUN_AS. Install uv as that user first (see the README)." >&2; exit 1; }

echo "Installing dependencies in $ROOT ..."
sudo -u "$RUN_AS" -H "$UV" --directory "$ROOT" sync --no-dev

echo "Turning on lingering for $RUN_AS so its systemd user timers run from boot ..."
loginctl enable-linger "$RUN_AS"
systemctl start "user@$RUN_UID.service"

cat > "$UNIT" <<EOF
[Unit]
Description=Task Scheduler Dashboard (http://127.0.0.1:8765)
After=network.target user@$RUN_UID.service
Wants=user@$RUN_UID.service

[Service]
User=$RUN_AS
WorkingDirectory=$ROOT
# Lets the dashboard reach $RUN_AS's systemd user manager without a login session.
Environment=XDG_RUNTIME_DIR=/run/user/$RUN_UID
Environment=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$RUN_UID/bus
ExecStart="$UV" --directory "$ROOT" run --no-dev python app.py
Restart=on-failure
RestartSec=5
# uv exits with 143 when systemd stops it with SIGTERM; that is a normal stop, not a failure.
SuccessExitStatus=143
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now "$SERVICE"

echo "Starting the dashboard ..."
for _ in $(seq 1 20); do
  if curl -fsS -o /dev/null http://127.0.0.1:8765/api/setup 2>/dev/null; then
    echo "Installed. The dashboard starts at boot as $RUN_AS."
    echo "Open http://127.0.0.1:8765 (the first visit asks you to create the password)."
    echo "Logs: journalctl -u $SERVICE    Remove: sudo $ROOT/scripts/linux/uninstall-service.sh"
    exit 0
  fi
  sleep 2
done
echo "The service is installed but the dashboard did not answer yet. Check: journalctl -u $SERVICE" >&2
exit 1
