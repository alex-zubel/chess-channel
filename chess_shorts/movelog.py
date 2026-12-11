"""Move log panel shown next to the presenter, styled like a chess site's move list:
numbered rows, White and Black columns, piece icons drawn with the same artwork as
the board, the latest move highlighted. Rendered as a transparent video so it can
sit over any background."""
from __future__ import annotations

import subprocess
from pathlib import Path

import chess
from PIL import Image, ImageDraw, ImageFilter

from .board import SLIDE_S, PieceSet
from .fonts import inter
from .lines import Line

WIDTH = 400
ROW_H = 60
PAD = 10
MAX_ROWS = 10
RADIUS = 18
ICON = 38
ROW_BG = ((30, 29, 27, 235), (42, 40, 37, 235))
NUM = (140, 136, 130, 255)
TEXT = (226, 222, 214, 255)
LATEST_BG = (255, 200, 60, 90)
LATEST_TEXT = (255, 255, 255, 255)
HALO = (225, 220, 210)


def _with_halo(icon: Image.Image) -> Image.Image:
    """Black pieces get a light outline so they read on the dark panel."""
    alpha = icon.split()[3].filter(ImageFilter.MaxFilter(5))
    out = Image.new("RGBA", icon.size, HALO + (0,))
    out.putalpha(alpha)
    out.alpha_composite(icon)
    return out


def rows_for(line: Line) -> list[dict]:
    """[{num, white: (ply, text) | None, black: (ply, text) | None}] in game order."""
    board = line.start_board()
    rows: list[dict] = []
    for ply, san in enumerate(line.moves):
        white = board.turn == chess.WHITE
        if white or not rows:
            rows.append({"num": board.fullmove_number, "white": None, "black": None})
        rows[-1]["white" if white else "black"] = (ply, san, white)
        board.push_san(san)
    return rows


class MoveLog:
    def __init__(self, line: Line):
        self.rows = rows_for(line)
        n = min(len(self.rows), MAX_ROWS)
        self.height = PAD * 2 + ROW_H * max(n, 1)
        self.f_num = inter(26, "Medium")
        self.f_move = inter(31, "SemiBold")
        pieces = PieceSet(ICON * 2)
        self.icons = {}
        for sym in "KQRBNkqrbn":
            icon = pieces.get(chess.Piece.from_symbol(sym)).resize((ICON, ICON), Image.LANCZOS)
            self.icons[sym] = icon if sym.isupper() else _with_halo(icon)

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
        col_num, col_w, col_b = 20, 86, 240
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
                ply, san, white = cell
                if ply >= shown:
                    continue
                latest = ply == shown - 1
                piece = san[0] if san[0] in "KQRBN" else None
                text = san[1:] if piece else san
                width = (ICON + 2 if piece else 0) + d.textlength(text, font=self.f_move)
                if latest:
                    d.rounded_rectangle([col - 10, y + 9, col + width + 10, y + ROW_H - 9], radius=8, fill=LATEST_BG)
                x = col
                if piece:
                    img.alpha_composite(self.icons[piece if white else piece.lower()], (int(x - 2), int(y + (ROW_H - ICON) / 2)))
                    x += ICON + 2
                d.text((x, y + ROW_H / 2), text, font=self.f_move, fill=LATEST_TEXT if latest else TEXT, anchor="lm")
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
