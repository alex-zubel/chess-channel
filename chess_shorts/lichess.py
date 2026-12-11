"""Lichess as the primary source of chess facts.

1. Opening explorer (https://lichess.org/api#tag/Opening-Explorer): official opening
   names, how often each move is played, and how often players actually fall for a
   trap at the player level we target. Requires a free Lichess account token
   (LICHESS_TOKEN in .env, no scopes needed). Requests are sequential, cached on disk,
   and back off for a minute on HTTP 429, as Lichess asks of API clients.

2. Puzzle database (https://database.lichess.org/#puzzles, CC0): millions of rated
   puzzles tagged with themes. `import_puzzles` streams the .csv.zst dump, filters it
   and writes the chosen puzzles to data/puzzles_lichess.yaml.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import time
from pathlib import Path

import chess
import requests
import yaml

from .config import ROOT, env
from .lines import Line

EXPLORER = "https://explorer.lichess.ovh/lichess"
CACHE = ROOT / "data" / "cache" / "explorer"
PUZZLES_OUT = ROOT / "data" / "puzzles_lichess.yaml"

# Lichess rating buckets that match each audience level.
LEVEL_RATINGS = {
    "beginner": "1000,1200,1400",
    "intermediate": "1600,1800,2000",
    "advanced": "2200,2500",
}
SPEEDS = "blitz,rapid,classical"


class Explorer:
    def __init__(self, token: str | None = None, session: requests.Session | None = None):
        self.token = token if token is not None else env("LICHESS_TOKEN")
        self.http = session or requests.Session()
        self._last = 0.0

    def query(self, fen: str, ratings: str, play: str = "") -> dict:
        params = {"variant": "standard", "fen": fen, "play": play, "speeds": SPEEDS, "ratings": ratings,
                  "moves": 20, "topGames": 0, "recentGames": 0}
        key = hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()
        cached = CACHE / f"{key}.json"
        if cached.exists():
            return json.loads(cached.read_text(encoding="utf-8"))
        for attempt in range(3):
            wait = 1.0 - (time.time() - self._last)   # one request at a time, ~1 per second
            if wait > 0:
                time.sleep(wait)
            r = self.http.get(EXPLORER, params=params, headers={"Authorization": f"Bearer {self.token}"},
                              timeout=30)
            self._last = time.time()
            if r.status_code == 429:
                time.sleep(60)
                continue
            r.raise_for_status()
            data = r.json()
            CACHE.mkdir(parents=True, exist_ok=True)
            cached.write_text(json.dumps(data), encoding="utf-8")
            return data
        raise RuntimeError("Lichess explorer kept rate-limiting; try again later")


def _total(node: dict) -> int:
    return int(node.get("white", 0)) + int(node.get("draws", 0)) + int(node.get("black", 0))


def explorer_facts(line: Line, level: str, explorer: Explorer) -> dict:
    """Real-game statistics for a trap line at the audience's rating level."""
    if line.fen:  # puzzles start mid-game; the explorer only helps for opening lines
        return {}
    ratings = LEVEL_RATINGS.get(level, LEVEL_RATINGS["beginner"])
    boards, moves = line.boards(), line.uci_moves()
    name, eco = None, None
    for i in range(len(moves) + 1):          # deepest named position along the line
        data = explorer.query(boards[i].fen(), ratings)
        if data.get("opening"):
            name, eco = data["opening"]["name"], data["opening"]["eco"]
        if _total(data) == 0:
            break
    k = line.key_ply
    at_key = explorer.query(boards[k].fen(), ratings)  # cached from the loop above
    key_uci = moves[k].uci()
    games_at_key = _total(at_key)
    key_entry = next((m for m in at_key.get("moves", []) if m["uci"] == key_uci), None)
    fall_games = _total(key_entry) if key_entry else 0

    after = explorer.query(boards[k + 1].fen(), ratings)
    trap_side_white = line.side == "white"
    n_after = _total(after)
    score = None
    if n_after:
        wins = after["white"] if trap_side_white else after["black"]
        score = round(100 * (wins + 0.5 * after["draws"]) / n_after, 1)

    return {
        "source": "Lichess opening explorer",
        "rating_buckets": ratings,
        "opening_name": name,
        "eco": eco,
        "games_at_key_position": games_at_key,
        "key_move_played_pct": round(100 * fall_games / games_at_key, 1) if games_at_key else None,
        "games_after_key_move": n_after,
        "trap_side_score_pct_after_key_move": score,
    }


# ---------------------------------------------------------------- puzzles

def _open_dump(path: Path):
    if path.suffix == ".zst":
        import zstandard
        fh = open(path, "rb")
        return io.TextIOWrapper(zstandard.ZstdDecompressor().stream_reader(fh), encoding="utf-8")
    return open(path, encoding="utf-8")


def puzzle_to_entry(row: dict) -> dict:
    """Lichess rows start one move early: Moves[0] is the opponent's move that sets up the puzzle."""
    board = chess.Board(row["FEN"])
    solver = not board.turn
    sans = []
    for uci in row["Moves"].split():
        move = chess.Move.from_uci(uci)
        sans.append(board.san(move))
        board.push(move)
    themes = row["Themes"].split()
    return {
        "id": f"lichess-{row['PuzzleId']}",
        "name": f"Lichess puzzle {row['PuzzleId']}",
        "fen": row["FEN"],
        "side": "white" if solver == chess.WHITE else "black",
        "level": "beginner" if int(row["Rating"]) < 1500 else "intermediate" if int(row["Rating"]) < 2100 else "advanced",
        "moves": sans,
        "key_ply": 1,                      # the solver's first move
        "idea": "Lichess themes: " + ", ".join(themes),
        "themes": themes,
        "rating": int(row["Rating"]),
        "plays": int(row["NbPlays"]),
        "popularity": int(row["Popularity"]),
        "opening": row.get("OpeningTags", "").replace("_", " "),
        "source_url": f"https://lichess.org/training/{row['PuzzleId']}",
        "game_url": row["GameUrl"],
    }


def import_puzzles(dump: Path, themes: list[str], min_rating: int, max_rating: int, min_popularity: int = 80,
                   min_plays: int = 500, max_plies: int = 8, limit: int = 100, out: Path = PUZZLES_OUT,
                   per_theme: int | None = None) -> int:
    """Stream the dump once and keep popular, well-tested puzzles matching the filters.
    With per_theme, each listed theme gets that many puzzles (a puzzle counts toward the
    first listed theme it has), so the selection is an even mix instead of first-come."""
    wanted = set(themes)
    quota = {t: per_theme for t in themes} if per_theme else None
    if quota:
        limit = per_theme * len(themes)
    existing = {}
    if out.exists():
        existing = {p["id"]: p for p in (yaml.safe_load(out.read_text(encoding="utf-8")) or {}).get("puzzles", [])}
    added = 0
    with _open_dump(dump) as fh:
        for row in csv.DictReader(fh):
            if added >= limit:
                break
            rating, pop, plays = int(row["Rating"]), int(row["Popularity"]), int(row["NbPlays"])
            if not (min_rating <= rating <= max_rating) or pop < min_popularity or plays < min_plays:
                continue
            row_themes = set(row["Themes"].split())
            if wanted and not wanted & row_themes:
                continue
            if len(row["Moves"].split()) > max_plies:
                continue
            slot = None
            if quota:
                slot = next((t for t in themes if t in row_themes and quota[t] > 0), None)
                if slot is None:
                    continue
            entry = puzzle_to_entry(row)
            if entry["id"] not in existing:
                if slot:
                    entry["selected_for"] = slot
                    quota[slot] -= 1
                existing[entry["id"]] = entry
                added += 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(yaml.safe_dump({"puzzles": list(existing.values())}, allow_unicode=True, sort_keys=False),
                   encoding="utf-8")
    return added
