#!/bin/zsh
# Double-click to open Manga pose finder. Other devices on your Wi-Fi: start-shared.command
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v uv >/dev/null; then echo "uv is not installed. See https://docs.astral.sh/uv/"; read -k1 "?Press any key to close."; exit 1; fi
[ -d .venv ] || uv sync
uv run --no-sync --with pypdfium2 python app/server.py "$@"
