#!/usr/bin/env bash
# install.sh — deploy code to the Pi.
#
# Run from the repo root. Assumes provision.sh already ran once and the Pi
# was rebooted.

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEPLOY_DIR="$REPO_DIR/deploy"
SOFTWARE_SRC="$REPO_DIR/software"
DEST=/opt/rescue-robot/software
VENV=/opt/rescue-robot/venv

if [[ $EUID -ne 0 ]]; then
    echo "Run as root: sudo bash $0"
    exit 1
fi

# --- 1. Sync code ---------------------------------------------------
echo "[1/6] Syncing code to $DEST"
rsync -av --delete --exclude '__pycache__' --exclude '*.pyc' \
    "$SOFTWARE_SRC/" "$DEST/"
chown -R rescue-robot:rescue-robot /opt/rescue-robot

# --- 2. Install Python deps --------------------------------------
echo "[2/6] Installing Python dependencies"
sudo -u rescue-robot "$VENV/bin/pip" install --upgrade pip >/dev/null
sudo -u rescue-robot "$VENV/bin/pip" install \
    -r "$DEST/p1_control_server/requirements.txt" \
    -r "$DEST/p2_media_server/requirements.txt" \
    -r "$DEST/p3_watchdog/requirements.txt"

# --- 3. Install systemd units ------------------------------------
echo "[3/6] Installing systemd units"
install -m 644 "$DEPLOY_DIR/systemd/rescue-robot-p3.service" /etc/systemd/system/
install -m 644 "$DEPLOY_DIR/systemd/cloudflared.service"     /etc/systemd/system/
systemctl daemon-reload

# --- 4. Install sudoers rule (for P3 -> cloudflared restart) --------
echo "[4/6] Installing sudoers rule"
install -m 440 "$DEPLOY_DIR/rescue-robot.sudoers" /etc/sudoers.d/rescue-robot
visudo -cf /etc/sudoers.d/rescue-robot >/dev/null

# --- 5. Chromium kiosk user service (for rescue-robot user) ------
echo "[5/6] Installing victim kiosk user service"
USER_HOME=/home/rescue-robot
install -d -o rescue-robot -g rescue-robot "$USER_HOME/.config/systemd/user"
install -m 644 -o rescue-robot -g rescue-robot \
    "$DEPLOY_DIR/systemd/victim-kiosk.service" \
    "$USER_HOME/.config/systemd/user/victim-kiosk.service"

# --- 6. Enable services ------------------------------------------
echo "[6/6] Enabling services"
systemctl enable --now rescue-robot-p3.service
systemctl enable --now cloudflared.service

# Enable the kiosk as the rescue-robot user
sudo -u rescue-robot XDG_RUNTIME_DIR=/run/user/$(id -u rescue-robot) \
    systemctl --user daemon-reload 2>/dev/null || true
sudo -u rescue-robot XDG_RUNTIME_DIR=/run/user/$(id -u rescue-robot) \
    systemctl --user enable victim-kiosk.service 2>/dev/null || true

echo
echo "=========================================================="
echo "  Install complete. Verifying services..."
echo "=========================================================="
sleep 15

check() {
    local url=$1 name=$2
    if curl -fs "$url" >/dev/null 2>&1; then
        echo "  [  OK  ] $name  ($url)"
    else
        echo "  [ FAIL ] $name  ($url)"
    fi
}

check http://127.0.0.1:8001/healthz "P1 control"
check http://127.0.0.1:8002/healthz "P2 media"
check http://127.0.0.1:8003/healthz "P3 watchdog"
check http://127.0.0.1:8088/        "Victim display"
check http://127.0.0.1:2000/ready   "cloudflared"

echo
echo "Tail logs:"
echo "  sudo journalctl -fu rescue-robot-p3.service"
echo "  sudo journalctl -fu cloudflared.service"
