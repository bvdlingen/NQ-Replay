#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "Build this app on a Mac with Xcode Command Line Tools installed." >&2
  exit 1
fi

mkdir -p .build src-tauri/binaries
npm ci
PYTHON="$(command -v python3.11 || command -v python3)"
"$PYTHON" -m venv .build/pyinstaller-venv
.build/pyinstaller-venv/bin/python -m pip install --upgrade pip pyinstaller
.build/pyinstaller-venv/bin/pyinstaller \
  --noconfirm --clean --onefile --name nq-replay-server \
  --paths backend --distpath src-tauri/binaries --workpath .build/pyinstaller \
  --specpath .build/pyinstaller \
  scripts/desktop_server.py
npm run build
npx tauri build --bundles app
