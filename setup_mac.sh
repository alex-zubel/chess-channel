#!/bin/bash
# One-time setup on macOS, then renders a first Short with the real voice.
set -e
cd "$(dirname "$0")"
command -v brew >/dev/null || { echo "Install Homebrew first: https://brew.sh"; exit 1; }
brew install ffmpeg stockfish python@3.12 >/dev/null
[ -d .venv ] || "$(brew --prefix)/bin/python3.12" -m venv .venv
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -e ".[dev]"
pytest -q
echo
echo "Setup done. Making a first Short (Mortimer Trap) with the real voice..."
chess-shorts run mortimer-trap --auto-approve
echo
echo "Your video: $(ls -t jobs/*/short.mp4 | head -1)"
open "$(ls -t jobs/*/short.mp4 | head -1)"
