"""Rejects scripts that would put wrong chess or a broken video on YouTube."""
from __future__ import annotations

import re

import chess

from ..lines import Line
from .generator import WORDS_PER_SECOND

MATE_WORDS = re.compile(r"\b(mate|checkmate|мат|mate|jaque mate)\b", re.I)
PIECE_WIN = {
    "queen": 9, "rook": 5, "knight": 3, "bishop": 3,
}
SQUARE = re.compile(r"\b([a-h][1-8])\b")


def validate_script(script: dict, line: Line, facts: dict, params: dict) -> list[str]:
    errors: list[str] = []
    for key in ("title", "screen_title", "beats", "description", "tags"):
        if key not in script:
            errors.append(f"missing field '{key}'")
    if errors:
        return errors

    beats = script["beats"]
    if not beats or not all(isinstance(b, dict) and "text" in b and "plies" in b for b in beats):
        return ["beats must be a list of {text, plies}"]

    total = sum(int(b["plies"]) for b in beats)
    if total != len(line.moves):
        errors.append(f"beats play {total} plies, the line has {len(line.moves)}")
    if any(int(b["plies"]) < 0 for b in beats):
        errors.append("negative plies in a beat")
    if beats[0]["plies"] != 0:
        errors.append("first beat (hook) must have plies = 0")

    words = sum(len(b["text"].split()) for b in beats)
    budget = params["duration_s"] * WORDS_PER_SECOND
    if words > budget * 1.15:
        errors.append(f"{words} words is over the budget of ~{int(budget)} for {params['duration_s']}s")
    if words < budget * 0.5:
        errors.append(f"{words} words is far under the budget of ~{int(budget)}")

    if len(script["title"]) > 100:
        errors.append("title over YouTube's 100-character limit")

    text = " ".join(b["text"] for b in beats)

    # Claims must match the engine.
    if MATE_WORDS.search(text) and "mate" not in facts["outcome"]:
        errors.append("script claims mate but the engine outcome is: " + facts["outcome"])
    for piece, value in PIECE_WIN.items():
        if re.search(rf"\bwins? (a |the |an extra )?{piece}\b", text, re.I) and facts["material_balance_final"] < value - 1 \
                and "mate" not in facts["outcome"]:
            errors.append(f"script says it wins a {piece}; final material is {facts['material_balance_final']:+d}")

    # Every square named must be part of the story (catches invented moves).
    # Allowed: squares the moves touch, the kings' squares, and pieces (not pawns) in the final position.
    allowed = set()
    boards = line.boards()
    for b, m in zip(boards, line.uci_moves()):
        allowed.update({m.uci()[:2], m.uci()[2:4]})
        allowed.update(sq_name(b.king(c)) for c in (chess.WHITE, chess.BLACK) if b.king(c) is not None)
    allowed.update(sq_name(sq) for sq, p in boards[-1].piece_map().items() if p.piece_type != chess.PAWN)
    bad = sorted({s for s in SQUARE.findall(text.lower()) if s not in allowed})
    if bad:
        errors.append(f"squares not in this line: {', '.join(bad)}")
    return errors


def sq_name(sq: int) -> str:
    return "abcdefgh"[sq % 8] + str(sq // 8 + 1)
