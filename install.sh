#!/bin/sh
# Mesh Station: make its venv (.venv) beside this file and say how to start it.
#   ./install.sh            # uses python3.12+ from PATH; PYTHON=/path/to/python3 to pick one
set -eu
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' \
  || { echo "mesh-station needs Python 3.12 or newer ($PY is $("$PY" -V 2>&1))." >&2; exit 1; }
[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt
chmod +x mesh-station
echo
echo "Installed. Next:"
echo "  ./mesh-station --demo                     # try the page with a simulated node"
echo "  ./mesh-station scan                       # list the Meshtastic nodes in reach"
echo "  ./mesh-station --node /dev/cu.usbmodem1101   # your node (USB, ble:NAME or tcp:HOST)"
echo "then open http://$(hostname):8740/ on any device on your network."
