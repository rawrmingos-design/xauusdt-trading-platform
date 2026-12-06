#!/bin/bash
# Install Windows Python 3.11 into wine prefix (for MetaTrader5 pip pkg)
set -e
export WINEDEBUG=-all
export WINEARCH=win64
export WINEPREFIX=$HOME/.wine
export DISPLAY=:99

echo "[py311] installing Windows Python 3.11.9..."
wine /opt/mt5-setup/python311.exe /quiet InstallAllUsers=1 PrependPath=1 \
    TargetDir='C:\Python311' Include_pip=1 Include_launcher=0 \
    Shortcuts=0 Include_test=0 Include_doc=0 Include_tcltk=0 \
    2>&1 | tail -3 || true
wineserver -w || true

echo "[py311] verifying..."
wine 'C:\Python311\python.exe' --version 2>&1 | tail -1

echo "[py311] installing MetaTrader5..."
wine 'C:\Python311\python.exe' -m pip install --no-warn-script-location MetaTrader5 2>&1 | tail -3 || true

echo "[py311] verifying MetaTrader5..."
wine 'C:\Python311\python.exe' -c "import MetaTrader5; print('MT5_PKG_OK', MetaTrader5.__version__)" 2>&1 | tail -1
echo "[py311] DONE"
