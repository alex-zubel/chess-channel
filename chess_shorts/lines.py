"""Loads curated traps and puzzles and turns them into python-chess positions."""
from __future__ import annotations

from dataclasses import dataclass

import chess
import yaml

from .config import ROOT

BOOK = ROOT / "data" / "openings.yaml"


@dataclass
class Line:
    id: str
    name: str
    kind: str            # trap | puzzle
    moves: list[str]     # SAN
    key_ply: int
    idea: str
    level: str
    side: str
    opening: str = ""
    fen: str | None = None
    themes: list[str] | None = None      # Lichess puzzle themes (ground truth for explanations)
    rating: int | None = None
    source_url: str | None = None

    def start_board(self) -> chess.Board:
        return chess.Board(self.fen) if self.fen else chess.Board()

    def boards(self) -> list[chess.Board]:
        """Board before each ply, plus the final position (len = plies + 1)."""
        b = self.start_board()
        out = [b.copy()]
        for san in self.moves:
            b.push_san(san)
            out.append(b.copy())
        return out

    def uci_moves(self) -> list[chess.Move]:
        b = self.start_board()
        out = []
        for san in self.moves:
            m = b.parse_san(san)
            out.append(m)
            b.push(m)
        return out

    def numbered(self) -> str:
        """'1.e4 e5 2.Nf3 ...' notation, respecting the start position."""
        b = self.start_board()
        parts = []
        for san in self.moves:
            if b.turn == chess.WHITE:
                parts.append(f"{b.fullmove_number}.{san}")
            elif not parts:
                parts.append(f"{b.fullmove_number}...{san}")
            else:
                parts.append(san)
            b.push_san(san)
        return " ".join(parts)


LICHESS_PUZZLES = ROOT / "data" / "puzzles_lichess.yaml"


def load_book() -> dict[str, Line]:
    """Curated traps + hand-picked puzzles, then puzzles imported from the Lichess database."""
    sources = [yaml.safe_load(BOOK.read_text(encoding="utf-8"))]
    if LICHESS_PUZZLES.exists():
        sources.append(yaml.safe_load(LICHESS_PUZZLES.read_text(encoding="utf-8")) or {})
    lines: dict[str, Line] = {}
    for data in sources:
        for kind, key in (("trap", "traps"), ("puzzle", "puzzles")):
            for item in data.get(key, []):
                lines[item["id"]] = Line(
                    id=item["id"], name=item["name"], kind=kind, moves=list(item["moves"]),
                    key_ply=int(item.get("key_ply", 0)), idea=" ".join(item["idea"].split()),
                    level=item.get("level", "beginner"), side=item.get("side", "white"),
                    opening=item.get("opening", ""), fen=item.get("fen"),
                    themes=item.get("themes"), rating=item.get("rating"), source_url=item.get("source_url"),
                )
    return lines


def get_line(line_id: str) -> Line:
    book = load_book()
    if line_id not in book:
        raise KeyError(f"Unknown line '{line_id}'. Known: {', '.join(book)}")
    return book[line_id]
