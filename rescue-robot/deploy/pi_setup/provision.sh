#!/usr/bin/env bash
# Raspberry Pi provisioning — run ONCE on a fresh Raspberry Pi OS Bookworm 64-bit.
#
# Steps it performs:
#   1. Create rescue-robot system user with device group access
#   2. Enable hardware UART (for GPS), disable serial console
#   3. Install OS packages (Python, ffmpeg, v4l-utils, Chromium)
#   4. Create /opt/rescue-robot tree + venv
#   5. Install cloudflared binary
#   6. Install sudoers rule for P3 -> cloudflared restart
#
# After this, run install.sh from the repo root to deploy the code.

set -euo pipefail

if [[ $EUID -ne 0 ]]; then
    echo "Run as root: sudo bash $0"
    exit 1
fi

# --- 1. User ---------------------------------------------------------
if ! id rescue-robot &>/dev/null; then
    useradd -m -s /bin/bash rescue-robot
    echo "Created rescue-robot user"
fi
usermod -aG dialout,video,audio,plugdev rescue-robot

# Enable linger so the user-level Chromium kiosk service survives reboots
loginctl enable-linger rescue-robot

# --- 2. Pi firmware config ---------------------------------------
CONFIG_TXT=/boot/firmware/config.txt
[[ ! -f "$CONFIG_TXT" ]] && CONFIG_TXT=/boot/config.txt

if ! grep -q "^enable_uart=1" "$CONFIG_TXT"; then
    echo "enable_uart=1" >> "$CONFIG_TXT"
    echo "Enabled hardware UART in $CONFIG_TXT"
fi

# Disable serial console (frees /dev/serial0 for GPS)
systemctl disable --now serial-getty@ttyAMA0.service 2>/dev/null || true
systemctl disable --now serial-getty@ttyS0.service 2>/dev/null || true

# Strip console=serial0 from cmdline.txt
CMDLINE=/boot/firmware/cmdline.txt
[[ ! -f "$CMDLINE" ]] && CMDLINE=/boot/cmdline.txt
sed -i 's/console=serial0,[0-9]\+ //g' "$CMDLINE"
sed -i 's/console=ttyAMA0,[0-9]\+ //g' "$CMDLINE"

# --- 3. OS packages ----------------------------------------------
apt-get update
apt-get install -y --no-install-recommends \
    python3 python3-venv python3-pip \
    build-essential libssl-dev libffi-dev \
    libopus0 libvpx7 libsrtp2-dev libavdevice59 libavformat59 libavcodec59 libavfilter8 libswscale6 libswresample4 \
    ffmpeg v4l-utils alsa-utils \
    chromium-browser \
    curl wget git

# --- 4. Directory tree ---------------------------------------
install -d -o rescue-robot -g rescue-robot /opt/rescue-robot
install -d -o rescue-robot -g rescue-robot /opt/rescue-robot/software
install -d -o root         -g root         /etc/rescue-robot
install -d -o rescue-robot -g rescue-robot /var/log/rescue-robot
install -d -o rescue-robot -g rescue-robot /run/rescue-robot

# Python venv
sudo -u rescue-robot python3 -m venv /opt/rescue-robot/venv
sudo -u rescue-robot /opt/rescue-robot/venv/bin/pip install --upgrade pip setuptools wheel

# --- 5. cloudflared ---------------------------------------------
if ! command -v cloudflared &>/dev/null; then
    ARCH=$(dpkg --print-architecture)
    case "$ARCH" in
        arm64) URL=https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64.deb ;;
        armhf) URL=https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-armhf.deb ;;
        *)     echo "Unsupported arch: $ARCH"; exit 1 ;;
    esac
    TMP=$(mktemp -d)
    wget -O "$TMP/cf.deb" "$URL"
    dpkg -i "$TMP/cf.deb"
    rm -rf "$TMP"
fi
install -d -o root -g root /etc/cloudflared

# --- 6. Verify hardware encoder ---------------------------------
if v4l2-ctl -d /dev/video11 --list-formats 2>/dev/null | grep -q H264; then
    echo "Hardware H.264 encoder: OK (/dev/video11)"
else
    echo "WARN: /dev/video11 not reporting H264. P2 will fall back to libx264."
    echo "      On Bookworm with bcm2835-codec you should not see this."
fi

# --- 7. Hint ------------------------------------------------------
cat <<EOF

================================================================
Provisioning complete. Reboot now so UART config takes effect:

    sudo reboot

After reboot:
    1. Copy deploy/.env.example to /etc/rescue-robot/.env and fill in secrets
       sudo cp deploy/.env.example /etc/rescue-robot/.env
       sudo chown rescue-robot:rescue-robot /etc/rescue-robot/.env
       sudo chmod 600 /etc/rescue-robot/.env
       sudo nano /etc/rescue-robot/.env

    2. Configure cloudflared tunnel
       sudo cloudflared tunnel login
       sudo cloudflared tunnel create rescue-robot
       sudo cloudflared tunnel route dns rescue-robot robot.example.com
       sudo nano /etc/cloudflared/config.yml    # replace UUID

    3. Deploy the code
       sudo bash deploy/install.sh

    4. Flash Arduino firmware
       See hardware/arduino/rescue_robot/README.md
================================================================
EOF
