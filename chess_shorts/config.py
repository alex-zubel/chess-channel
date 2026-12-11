"""Loads config.yaml (falling back to config.example.yaml) and .env."""
from __future__ import annotations

import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except ImportError:  # python-dotenv is optional
    pass


def load_config(path: str | os.PathLike | None = None) -> dict:
    candidates = [Path(path)] if path else [ROOT / "config.yaml", ROOT / "config.example.yaml"]
    for p in candidates:
        if p.exists():
            with open(p, encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
    raise FileNotFoundError("No config.yaml or config.example.yaml found")


def env(name: str, required: bool = True) -> str:
    value = os.environ.get(name, "")
    if required and not value:
        raise RuntimeError(f"{name} is not set. Add it to .env (see .env.example).")
    return value


def stockfish_path() -> str:
    for p in (os.environ.get("STOCKFISH_PATH"), "/usr/games/stockfish", "/usr/bin/stockfish",
              "/usr/local/bin/stockfish", "/opt/homebrew/bin/stockfish"):
        if p and Path(p).exists():
            return p
    raise RuntimeError("Stockfish not found. Install it and set STOCKFISH_PATH in .env.")
