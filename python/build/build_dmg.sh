#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m PyInstaller --noconfirm --clean --windowed --name Remi \
  --add-data "ui:ui" remi.py
hdiutil create -volname "Remi Suite" -srcfolder dist/Remi.app -ov -format UDZO dist/RemiSuite.dmg
echo "Built dist/RemiSuite.dmg"
