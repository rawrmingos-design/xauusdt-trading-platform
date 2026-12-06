#!/bin/bash
# Start MT5 terminal under wine (idempotent, nohup-safe)
export WINEDEBUG=-all
export WINEARCH=win64
export WINEPREFIX="$HOME/.wine"
export DISPLAY=:99

# Ensure Xvfb
pgrep -f "Xvfb :99" >/dev/null || {
    nohup Xvfb :99 -screen 0 1280x800x24 -ac +extension GLX +render -noreset >/tmp/xvfb.log 2>&1 &
    sleep 2
}

# Kill existing terminal
pkill -f terminal64 2>/dev/null
sleep 2

cd "/home/fahmi/.wine/drive_c/Program Files/MetaTrader 5 EXNESS" || exit 1
nohup wine ./terminal64.exe >/tmp/mt5term.log 2>&1 &
echo "started pid=$!"
sleep 15
pgrep -f terminal64 >/dev/null && echo "TERMINAL RUNNING" || echo "TERMINAL DEAD"
