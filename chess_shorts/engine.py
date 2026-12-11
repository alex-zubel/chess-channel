"""Stockfish checks. The engine produces the facts a script is allowed to claim."""
from __future__ import annotations

import chess
import chess.engine

from .config import stockfish_path
from .lines import Line

DEPTH = 16


def _score(info: dict, pov: chess.Color) -> dict:
    s = info["score"].pov(pov)
    if s.is_mate():
        return {"mate": s.mate(), "cp": None}
    return {"mate": None, "cp": s.score()}


def analyse_line(line: Line, depth: int = DEPTH) -> dict:
    """Return engine facts: eval before the key move, after the line, and the outcome."""
    pov = chess.WHITE if line.side == "white" else chess.BLACK
    boards = line.boards()
    final = boards[-1]
    with chess.engine.SimpleEngine.popen_uci(stockfish_path()) as eng:
        before = _score(eng.analyse(boards[line.key_ply], chess.engine.Limit(depth=depth)), pov)
        after = ({"mate": 0, "cp": None} if final.is_checkmate()
                 else _score(eng.analyse(final, chess.engine.Limit(depth=depth)), pov))
        best = eng.play(boards[line.key_ply], chess.engine.Limit(depth=depth)).move
    best_san = boards[line.key_ply].san(best) if best else None

    material = _material(final, pov)
    if final.is_checkmate():
        outcome = "checkmate"
    elif after["mate"] is not None and after["mate"] > 0:
        outcome = f"forced mate in {after['mate']}"
    elif after["cp"] is not None and after["cp"] >= 150:
        outcome = f"winning, about +{after['cp'] / 100:.1f} pawns"
    else:
        outcome = "unclear"

    return {
        "side": line.side,
        "key_move": line.moves[line.key_ply],
        "key_move_is_engine_choice": best_san == line.moves[line.key_ply],
        "engine_best_at_key_move": best_san,
        "eval_before_key_move": before,
        "eval_final": after,
        "material_balance_final": material,
        "outcome": outcome,
    }


VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


def _material(board: chess.Board, pov: chess.Color) -> int:
    total = 0
    for piece_type, v in VALUES.items():
        total += v * (len(board.pieces(piece_type, pov)) - len(board.pieces(piece_type, not pov)))
    return total


def verify_book(lines: list[Line]) -> list[str]:
    """Legal-move and outcome check for every curated line. Returns problems found."""
    problems = []
    for line in lines:
        try:
            line.boards()
        except ValueError as e:
            problems.append(f"{line.id}: illegal move ({e})")
            continue
        facts = analyse_line(line, depth=12)
        if facts["outcome"] == "unclear":
            problems.append(f"{line.id}: engine does not confirm a clear win ({facts['eval_final']})")
    return problems
