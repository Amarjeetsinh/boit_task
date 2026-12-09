#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ ! -d "venv" ]; then
  echo "Creating Python virtual environment in backend/venv..."
  python3 -m venv venv
fi

echo "Installing dependencies from requirements.txt..."
export PYO3_USE_ABI3_FORWARD_COMPATIBILITY=1
./venv/bin/python -m pip install --upgrade pip
./venv/bin/pip install -r requirements.txt

echo "Done! Activate with: source venv/bin/activate"
