#!/bin/bash
# Saves your databases (names, poses) into the private git on this Mac. Nothing is uploaded. It is fine to do this while the app is open.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if [ -x .venv/bin/python ]; then .venv/bin/python code/save_data.py; else uv run --no-sync python code/save_data.py; fi
