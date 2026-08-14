#!/usr/bin/env bash
# MT5 terminal + Wine setup for headless Ubuntu 22.04 (PROJECT-MT5-002, VPS runtime)
# Run as root:  sudo bash deploy/mt5-terminal-setup.sh
#
# Installs:
#   - Wine (x86_64) + Xvfb (headless X server)
#   - MetaTrader5 terminal for Exness (Windows binary under Wine)
#   - systemd units: xvfb.service + mt5-terminal.service (autostart, restart)
#
# Post-install (manual, once): first login to Exness-MT5Trial via the terminal
# GUI (VNC) OR place a pre-configured terminal data dir at /opt/mt5/terminal.
set -euo pipefail

MT5_DIR="/opt/mt5"
MT5_DATA="$MT5_DIR/terminal_data"
WINE_PREFIX="/opt/mt5/wine"
DISPLAY_NUM=":99"
XVFB_RES="1280x800x24"

log() { echo -e "\033[1;32m[mt5-setup]\033[0m $*"; }
die() { echo -e "\033[1;31m[mt5-setup ERROR]\033[0m $*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "run as root (sudo bash $0)"

# --- 1. system packages ---
log "installing wine, xvfb, x11vnc (optional), wget, unzip..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
    wine64 wine \
    xvfb x11vnc \
    wget unzip cabextract \
    xauth x11-utils >/dev/null

# --- 2. Wine prefix (64-bit) ---
if [ ! -d "$WINE_PREFIX/drive_c" ]; then
    log "initializing wine prefix at $WINE_PREFIX (first run, may take minutes)..."
    install -d -o nobody -g nogroup "$WINE_PREFIX"
    WINEARCH=win64 WINEPREFIX="$WINE_PREFIX" wineboot -i >/dev/null 2>&1 || true
    WINEARCH=win64 WINEPREFIX="$WINE_PREFIX" wineserver -w >/dev/null 2>&1 || true
fi

# --- 3. MT5 terminal binary ---
MT5_INSTALLER="/tmp/exness5setup.exe"
if [ ! -f "$MT5_INSTALLER" ]; then
    log "downloading MT5 Exness terminal installer..."
    wget -q -O "$MT5_INSTALLER" \
        "https://download.mql5.com/cdn/web/exness.trade.ltd/mt5/exness5setup.exe" \
        || die "download failed (network blocked?)"
fi
log "installer downloaded: $(du -h "$MT5_INSTALLER" | cut -f1)"

# --- 4. systemd: Xvfb ---
log "writing /etc/systemd/system/xvfb.service..."
cat > /etc/systemd/system/xvfb.service <<EOF
[Unit]
Description=X virtual framebuffer for MT5 terminal
After=network.target

[Service]
ExecStart=/usr/bin/Xvfb $DISPLAY_NUM -screen 0 $XVFB_RES -nolisten tcp
Restart=always
RestartSec=3
User=nobody
Group=nogroup

[Install]
WantedBy=multi-user.target
EOF

# --- 5. systemd: MT5 terminal (headless under Xvfb) ---
log "writing /etc/systemd/system/mt5-terminal.service..."
cat > /etc/systemd/system/mt5-terminal.service <<EOF
[Unit]
Description=MetaTrader5 terminal (Exness, headless)
After=xvfb.service network-online.target
Wants=xvfb.service

[Service]
Type=simple
Environment=DISPLAY=$DISPLAY_NUM
Environment=WINEPREFIX=$WINE_PREFIX
Environment=WINEDEBUG=-all
Environment=WINEARCH=win64
ExecStartPre=/bin/sleep 5
ExecStart=/usr/bin/wine $MT5_DIR/terminal/terminal64.exe /portable
Restart=always
RestartSec=10
User=nobody
Group=nogroup

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now xvfb.service
systemctl enable mt5-terminal.service

# --- 6. notes ---
log "setup complete."
echo
echo "NEXT STEPS (manual):"
echo "  1. Place terminal data at $MT5_DATA (config + servers.ini + login state)"
echo "     OR first-run login via VNC:  sudo x11vnc -display $DISPLAY_NUM -forever -passwd <pw>"
echo "  2. systemctl start mt5-terminal   # after terminal data is ready"
echo "  3. Verify:  WINEPREFIX=$WINE_PREFIX wine $MT5_DIR/terminal/terminal64.exe /portable (should not crash)"
echo
echo "Python side: the MetaTrader5 pip package connects to this terminal via IPC"
echo "(same machine). Install with: /opt/xauusdt/.venv/bin/pip install MetaTrader5"
