"""Finds the tactical motifs that actually occur in a line, named like Lichess puzzle
themes, so the validator can check every "fork", "pin" or "smothered mate" the
script mentions. For Lichess puzzles the database's own themes are added on top."""
from __future__ import annotations

import chess

from .lines import Line

VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}


def _undefended(board: chess.Board, sq: int) -> bool:
    piece = board.piece_at(sq)
    return piece is not None and not board.attackers(piece.color, sq)


def _targets(board: chess.Board, from_sq: int, mover: chess.Color) -> list[int]:
    """Enemy pieces the piece on from_sq attacks that are worth attacking:
    the king, anything more valuable, or anything undefended."""
    attacker = board.piece_at(from_sq)
    out = []
    for sq in board.attacks(from_sq):
        victim = board.piece_at(sq)
        if victim and victim.color != mover:
            if victim.piece_type == chess.KING or VALUE[victim.piece_type] > VALUE[attacker.piece_type] \
                    or _undefended(board, sq):
                out.append(sq)
    return out


def motifs_after(before: chess.Board, move: chess.Move) -> list[str]:
    mover = before.turn
    after = before.copy()
    after.push(move)
    found = []
    if after.is_checkmate():
        found.append("mate")
        king = after.king(after.turn)
        ring = [sq for sq in chess.SQUARES if chess.square_distance(sq, king) == 1]
        if after.piece_at(move.to_square).piece_type == chess.KNIGHT and all(
                after.piece_at(s) is not None and after.piece_at(s).color == after.turn
                or after.is_attacked_by(mover, s) for s in ring) and any(
                after.piece_at(s) and after.piece_at(s).color == after.turn for s in ring):
            if all((after.piece_at(s) and after.piece_at(s).color == after.turn) for s in ring
                   if not after.is_attacked_by(mover, s) or after.piece_at(s)):
                found.append("smotheredMate")
        if chess.square_rank(king) in (0, 7) and chess.square_rank(move.to_square) == chess.square_rank(king):
            found.append("backRankMate")
    if after.is_check():
        found.append("check")
        if len(after.checkers()) >= 2:
            found.append("doubleCheck")
    if before.is_capture(move):
        victim = before.piece_at(move.to_square) or chess.Piece(chess.PAWN, not mover)
        if _undefended(before, move.to_square) and victim.piece_type != chess.PAWN:
            found.append("hangingPiece")
    if len(_targets(after, move.to_square, mover)) >= 2:
        found.append("fork")
    # discovered attack: another of our pieces now hits a king/queen/rook it did not hit before
    for sq, piece in after.piece_map().items():
        if piece.color != mover or sq == move.to_square:
            continue
        new = set(_targets(after, sq, mover)) - set(_targets(before, sq, mover) if before.piece_at(sq) == piece else [])
        if any(VALUE[after.piece_at(t).piece_type] >= 5 for t in new):
            found.append("discoveredAttack")
            break
    # pin: an enemy piece is newly pinned to its king
    enemy = not mover
    for sq, piece in after.piece_map().items():
        if piece.color == enemy and piece.piece_type != chess.KING and after.is_pinned(enemy, sq) \
                and not before.is_pinned(enemy, sq):
            found.append("pin")
            break
    return found


def line_motifs(line: Line) -> list[dict]:
    """[{ply, san, by: 'white'|'black', motifs: [...]}] for every move of the line."""
    out = []
    for i, (board, move) in enumerate(zip(line.boards(), line.uci_moves())):
        out.append({"ply": i, "san": line.moves[i], "by": "white" if board.turn else "black",
                    "motifs": motifs_after(board, move)})
    return out


def all_motifs(line: Line, motifs: list[dict]) -> set[str]:
    names = {m for entry in motifs for m in entry["motifs"]}
    if line.themes:
        names |= set(line.themes)
    return names
