"""Renders the animated board (1080x1080) synced to the narration beats.

Pieces come from python-chess's SVG set, rasterised once with cairosvg. Frames are
piped straight into FFmpeg, and unchanged frames are reused, so a 45 s board renders
in well under a minute on a laptop CPU.
"""
from __future__ import annotations

import io
import math
import subprocess
from pathlib import Path

import cairosvg
import chess
import chess.svg
from PIL import Image, ImageDraw, ImageFont

from .lines import Line

SIZE = 1080
SQ = SIZE // 8
SLIDE_S = 0.38           # piece slide duration
THEMES = {
    "classic": ((240, 217, 181), (181, 136, 99)),
    "blue": ((222, 227, 230), (140, 162, 173)),
    "green": ((238, 238, 210), (118, 150, 86)),
}
LAST_MOVE = (255, 214, 64, 110)
KEY_ARROW = (226, 62, 62, 200)
MATE_GLOW = (226, 62, 62, 150)


def _font(size: int):
    for name in ("Inter-SemiBold.otf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    for path in Path("/usr/share/fonts").rglob("*.tt*"):
        if "Bold" in path.name:
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


class PieceSet:
    def __init__(self, size: int = SQ):
        self.cache: dict[str, Image.Image] = {}
        self.size = size

    def get(self, piece: chess.Piece) -> Image.Image:
        key = piece.symbol()
        if key not in self.cache:
            png = cairosvg.svg2png(bytestring=chess.svg.piece(piece).encode(), output_width=self.size,
                                   output_height=self.size)
            self.cache[key] = Image.open(io.BytesIO(png)).convert("RGBA")
        return self.cache[key]


def move_schedule(line: Line, beats: list[dict], starts: list[float], ends: list[float],
                  words: list[dict] | None = None) -> list[float]:
    """Start time of each ply. Each move lands on the spoken word that names its target
    square ("knight takes E5" -> the moment "e5" is said); if the narration does not name
    it, the beat's remaining plies are spread evenly over what is left of the beat."""
    times, ply = [], 0
    moves = line.uci_moves()
    for beat, s, e in zip(beats, starts, ends):
        n = int(beat["plies"])
        beat_words = [w for w in (words or []) if s - 0.05 <= w["s"] < e + 0.05]
        cursor = 0                       # only search forward, so repeated squares keep order
        for j in range(n):
            target = chess.square_name(moves[ply].to_square)
            hit = None
            for idx in range(cursor, len(beat_words)):
                if target in beat_words[idx]["w"].lower():
                    hit = idx
                    break
            if hit is not None:
                times.append(max(beat_words[hit]["s"] - 0.15, times[-1] + SLIDE_S if times else 0))
                cursor = hit + 1
            else:
                last = times[-1] + SLIDE_S if times and times[-1] >= s else s
                times.append(last + (e - last) * 0.15 / max(n - j, 1))
            ply += 1
    return times[: len(line.moves)]


class BoardRenderer:
    def __init__(self, line: Line, theme: str = "classic"):
        self.line = line
        self.flip = line.side == "black"
        self.light, self.dark = THEMES.get(theme, THEMES["classic"])
        self.pieces = PieceSet()
        self.boards = line.boards()
        self.moves = line.uci_moves()
        self.base = self._base()
        self.coord_font = _font(26)
        self.badge_font = _font(44)

    def xy(self, sq: int) -> tuple[int, int]:
        f, r = chess.square_file(sq), chess.square_rank(sq)
        if self.flip:
            f, r = 7 - f, 7 - r
        return f * SQ, (7 - r) * SQ

    def _base(self) -> Image.Image:
        img = Image.new("RGBA", (SIZE, SIZE))
        d = ImageDraw.Draw(img)
        font = _font(26)
        for sq in chess.SQUARES:
            x, y = self.xy(sq)
            light = (chess.square_file(sq) + chess.square_rank(sq)) % 2 == 1
            d.rectangle([x, y, x + SQ, y + SQ], fill=self.light if light else self.dark)
        for i in range(8):
            files = "abcdefgh"[::-1] if self.flip else "abcdefgh"
            ranks = "12345678" if self.flip else "87654321"
            d.text((i * SQ + SQ - 24, SIZE - 32), files[i], font=font,
                   fill=self.dark if i % 2 == 0 else self.light)
            d.text((6, i * SQ + 4), ranks[i], font=font, fill=self.dark if i % 2 == 0 else self.light)
        return img

    def frame(self, t: float, times: list[float]) -> Image.Image:
        done = sum(1 for s in times if t >= s + SLIDE_S)
        moving = next((i for i, s in enumerate(times) if s <= t < s + SLIDE_S), None)
        board = self.boards[moving if moving is not None else done]
        img = self.base.copy()
        over = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        d = ImageDraw.Draw(over)

        last = moving if moving is not None else done - 1
        if last >= 0:
            m = self.moves[last]
            for sq in (m.from_square, m.to_square):
                x, y = self.xy(sq)
                d.rectangle([x, y, x + SQ, y + SQ], fill=LAST_MOVE)

        final = self.boards[-1]
        if done == len(self.moves) and final.is_checkmate():
            king = final.king(final.turn)
            x, y = self.xy(king)
            pulse = 0.6 + 0.4 * math.sin(t * 6)
            d.ellipse([x - 10, y - 10, x + SQ + 10, y + SQ + 10], fill=MATE_GLOW[:3] + (int(MATE_GLOW[3] * pulse),))

        img = Image.alpha_composite(img, over)

        # pieces at rest
        skip = self.moves[moving].from_square if moving is not None else None
        for sq, piece in board.piece_map().items():
            if sq == skip:
                continue
            img.alpha_composite(self.pieces.get(piece), self.xy(sq))

        # sliding piece
        if moving is not None:
            m = self.moves[moving]
            p = (t - times[moving]) / SLIDE_S
            p = p * p * (3 - 2 * p)  # ease in-out
            (x0, y0), (x1, y1) = self.xy(m.from_square), self.xy(m.to_square)
            piece = board.piece_at(m.from_square)
            img.alpha_composite(self.pieces.get(piece), (int(x0 + (x1 - x0) * p), int(y0 + (y1 - y0) * p)))

        # arrow on the key move, from the moment it is played until the next move
        k = self.line.key_ply
        if k < len(times) and times[k] <= t < (times[k + 1] if k + 1 < len(times) else t + 1):
            img = self._arrow(img, self.moves[k])

        if last >= 0:
            img = self._badge(img, self.line.moves[last])
        return img

    def _arrow(self, img: Image.Image, move: chess.Move) -> Image.Image:
        over = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        d = ImageDraw.Draw(over)
        (x0, y0), (x1, y1) = self.xy(move.from_square), self.xy(move.to_square)
        x0, y0, x1, y1 = x0 + SQ / 2, y0 + SQ / 2, x1 + SQ / 2, y1 + SQ / 2
        ang = math.atan2(y1 - y0, x1 - x0)
        head = 46
        bx, by = x1 - head * math.cos(ang), y1 - head * math.sin(ang)
        d.line([x0, y0, bx, by], fill=KEY_ARROW, width=26)
        left = (bx + 30 * math.cos(ang + math.pi / 2), by + 30 * math.sin(ang + math.pi / 2))
        right = (bx + 30 * math.cos(ang - math.pi / 2), by + 30 * math.sin(ang - math.pi / 2))
        d.polygon([(x1, y1), left, right], fill=KEY_ARROW)
        return Image.alpha_composite(img, over)

    def _badge(self, img: Image.Image, san: str) -> Image.Image:
        over = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        d = ImageDraw.Draw(over)
        w = int(d.textlength(san, font=self.badge_font)) + 40
        d.rounded_rectangle([SIZE - w - 12, 12, SIZE - 12, 76], radius=16, fill=(20, 20, 20, 120))
        d.text((SIZE - w + 8, 18), san, font=self.badge_font, fill=(255, 255, 255, 230))
        return Image.alpha_composite(img, over)

    def render(self, times: list[float], duration: float, out_mp4: Path, fps: int = 30) -> Path:
        proc = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{SIZE}x{SIZE}",
             "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
             "-pix_fmt", "yuv420p", str(out_mp4)],
            stdin=subprocess.PIPE,
        )
        last_key, last_bytes = None, None
        mate = self.boards[-1].is_checkmate()
        for i in range(int(duration * fps) + 1):
            t = i / fps
            done = sum(1 for s in times if t >= s + SLIDE_S)
            moving = any(s <= t < s + SLIDE_S for s in times)
            key = (done, round(t * fps) if moving or (mate and done == len(times)) else None)
            if key != last_key or last_bytes is None:
                last_bytes = self.frame(t, times).convert("RGB").tobytes()
                last_key = key
            proc.stdin.write(last_bytes)
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg failed while encoding the board")
        return out_mp4
