#!/bin/bash
# Start Xvfb on :99 (idempotent)
pkill -9 -f "Xvfb :99" 2>/dev/null
sleep 1
rm -f /tmp/.X99-lock /tmp/.X11-unix/X99 2>/dev/null
exec Xvfb :99 -screen 0 1280x800x24 -ac +extension GLX +render -noreset
