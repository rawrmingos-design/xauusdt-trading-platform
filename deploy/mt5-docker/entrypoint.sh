#!/bin/bash
# MT5 container entrypoint: Xvfb -> install terminal -> login -> harness
set -e

echo "[entrypoint] starting Xvfb on :99"
Xvfb :99 -screen 0 1280x800x24 -nolisten tcp &
XVFB_PID=$!
sleep 2

export DISPLAY=:99
export WINEDEBUG=-all
export WINEARCH=win64
export WINEPREFIX=/opt/wine

# Wine prefix init
if [ ! -d "$WINEPREFIX/drive_c" ]; then
    echo "[entrypoint] initializing wine prefix"
    wineboot -i 2>/dev/null || true
    wineserver -w || true
fi

# Install MT5 terminal if not installed
MT5_INSTALL_DIR="$WINEPREFIX/drive_c/Program Files/MetaTrader 5"
if [ ! -f "$MT5_INSTALL_DIR/terminal64.exe" ]; then
    echo "[entrypoint] installing MT5 terminal (silent)"
    wine /opt/mt5setup.exe /verysilent /suppressmsgboxes /norestart \
        /dir="C:\\Program Files\\MetaTrader 5" 2>/dev/null || true
    wineserver -w || true
fi

# Copy MT5 data dir into wine AppData (server list + accounts)
APPDATA_DIR="$WINEPREFIX/drive_c/users/root/AppData/Roaming/MetaQuotes/Terminal"
if [ ! -f "$APPDATA_DIR/origin.txt" ]; then
    echo "[entrypoint] seeding MT5 terminal data dir"
    mkdir -p "$APPDATA_DIR"
    cp -r /opt/mt5_data/. "$APPDATA_DIR/"
    # Hash folder name = install path hash, need to create it
    # Terminal creates it on first run; we just need origin.txt + config
fi

echo "[entrypoint] wine: $(wine --version 2>/dev/null || echo 'no wine')"
echo "[entrypoint] terminal64: $([ -f "$MT5_INSTALL_DIR/terminal64.exe" ] && echo present || echo MISSING)"

# Start terminal (login happens via config/accounts.dat)
if [ -f "$MT5_INSTALL_DIR/terminal64.exe" ]; then
    echo "[entrypoint] starting MT5 terminal"
    (cd "$MT5_INSTALL_DIR" && wine ./terminal64.exe 2>/dev/null &)
    sleep 10
fi

echo "[entrypoint] ready"

# Keep container alive (or run harness if CMD given)
if [ $# -gt 0 ]; then
    exec "$@"
fi

wait $XVFB_PID
