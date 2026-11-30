#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
python3 -m pip install --user -r "$ROOT/python/requirements.txt"
python3 "$ROOT/python/remi.py" autostart on
echo "Remi installed and systemd user autostart enabled."
