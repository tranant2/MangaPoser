#!/bin/bash
# Saves your databases (names, poses) into the private git on this Mac. Nothing is uploaded.
cd "$(dirname "$0")" || exit 1
g() { git --git-dir=.git-data --work-tree=. -c user.name=MangaPoser -c user.email=mangaposer@localhost "$@"; }
g add -f app.db mangaposer.db results/moved_files.json
if g diff --cached --quiet; then echo "Nothing new to save."; else g commit -q -m "Saved $(date '+%Y-%m-%d %H:%M')" && echo "Saved."; fi
g log --oneline | head -5
