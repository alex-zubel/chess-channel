"""Move log panel shown next to the presenter, styled like a chess site's move list:
numbered rows, White and Black columns, figurines for pieces, the latest move
highlighted. Rendered as a transparent video so it can sit over any background."""
from __future__ import annotations

import subprocess
from pathlib import Path

import chess
from PIL import Image, ImageDraw

from .board import SLIDE_S, _font
from .lines import Line

WIDTH = 400
ROW_H = 60
PAD = 10
MAX_ROWS = 10
RADIUS = 18
ROW_BG = ((38, 36, 33, 232), (46, 44, 41, 232))
NUM = (150, 146, 140, 255)
TEXT = (222, 218, 210, 255)
LATEST_BG = (255, 214, 64, 70)
LATEST_TEXT = (255, 255, 255, 255)

# White moves get solid figurines, Black moves outlined ones (as on chess sites).
FIG_WHITE = {"K": "♚", "Q": "♛", "R": "♜", "B": "♝", "N": "♞"}
FIG_BLACK = {"K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘"}


def figurine(san: str, white: bool) -> str:
    table = FIG_WHITE if white else FIG_BLACK
    return table[san[0]] + san[1:] if san and san[0] in table else san


def rows_for(line: Line) -> list[dict]:
    """[{num, white: (ply, text) | None, black: (ply, text) | None}] in game order."""
    board = line.start_board()
    rows: list[dict] = []
    for ply, san in enumerate(line.moves):
        white = board.turn == chess.WHITE
        if white or not rows:
            rows.append({"num": board.fullmove_number, "white": None, "black": None})
        rows[-1]["white" if white else "black"] = (ply, figurine(san, white))
        board.push_san(san)
    return rows


class MoveLog:
    def __init__(self, line: Line):
        self.rows = rows_for(line)
        n = min(len(self.rows), MAX_ROWS)
        self.height = PAD * 2 + ROW_H * max(n, 1)
        self.f_num = _font(28, bold=False)
        self.f_move = _font(32)

    def frame(self, shown: int) -> Image.Image:
        """Panel with the first `shown` plies visible; the last one highlighted."""
        img = Image.new("RGBA", (WIDTH, self.height), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        visible = [r for r in self.rows if (r["white"] or r["black"])[0] < shown]
        visible = visible[-MAX_ROWS:]
        if not visible:
            return img                       # nothing played yet: no panel
        # the panel grows a row at a time as moves are played
        d.rounded_rectangle([0, 0, WIDTH - 1, PAD * 2 + ROW_H * len(visible) - 1], radius=RADIUS, fill=ROW_BG[0])
        col_num, col_w, col_b = 18, 96, 252
        for i, row in enumerate(visible):
            y = PAD + i * ROW_H
            if i % 2:
                d.rectangle([4, y, WIDTH - 5, y + ROW_H - 1], fill=ROW_BG[1])
            d.text((col_num, y + ROW_H / 2), f"{row['num']}.", font=self.f_num, fill=NUM, anchor="lm")
            for col, cell in ((col_w, row["white"]), (col_b, row["black"])):
                if cell is None:
                    if col == col_w and row["black"]:
                        d.text((col, y + ROW_H / 2), "…", font=self.f_move, fill=NUM, anchor="lm")
                    continue
                ply, text = cell
                if ply >= shown:
                    continue
                latest = ply == shown - 1
                if latest:
                    w = d.textlength(text, font=self.f_move)
                    d.rounded_rectangle([col - 10, y + 8, col + w + 10, y + ROW_H - 8], radius=8, fill=LATEST_BG)
                d.text((col, y + ROW_H / 2), text, font=self.f_move,
                       fill=LATEST_TEXT if latest else TEXT, anchor="lm")
        return img

    def render(self, times: list[float], duration: float, out_mov: Path, fps: int = 30) -> Path:
        """A move appears in the log the moment its piece starts to move."""
        proc = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba",
             "-s", f"{WIDTH}x{self.height}", "-r", str(fps), "-i", "-", "-c:v", "qtrle", str(out_mov)],
            stdin=subprocess.PIPE,
        )
        cache: dict[int, bytes] = {}
        for i in range(int(duration * fps) + 1):
            t = i / fps
            shown = sum(1 for s in times if t >= s)
            if shown not in cache:
                cache[shown] = self.frame(shown).tobytes()
            proc.stdin.write(cache[shown])
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg failed while encoding the move log")
        return out_mov


__all__ = ["MoveLog", "SLIDE_S"]
