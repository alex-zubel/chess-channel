"""Builds the final 1080x1920 Short.

Layout
  0-840     top panel: the presenter at full height on the left, a blurred and darkened
            copy of the same footage filling the rest, the move log on the right, the
            title fading in and out at the start, subtitles along the bottom edge
  840-1920  the board panel (board with coordinates)
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from .board import FONTS, _font

W, H = 1080, 1920
TOP_H = 840
BOARD_Y = TOP_H
AVATAR_W = 630                  # presenter column; a 3:4 portrait at 840 tall is exactly 630 wide
LOG_X, LOG_Y = 652, 56          # move log position (it is 400 wide)
TITLE_Y = 600
TITLE_IN, TITLE_OUT = 0.25, 2.9  # seconds: title fades in, then out
SUB_BASELINE = 815
CANVAS = (38, 36, 33)


def title_png(text: str, out: Path) -> Path:
    """Transparent title card: black word boxes with white text."""
    font = _font(64)
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    words = text.split()
    gap, pad, row_h = 14, 18, 92
    widths = [int(probe.textlength(w, font=font)) + 2 * pad for w in words]
    rows, cur, cur_w = [], [], 0
    for w, wd in zip(words, widths):
        if cur and cur_w + wd + gap > W - 100:
            rows.append(cur)
            cur, cur_w = [], 0
        cur.append((w, wd))
        cur_w += wd + gap
    rows.append(cur)
    if len(rows) > 2:
        return title_png(" ".join(words[: max(2, len(words) * 2 // len(rows))]), out)
    img = Image.new("RGBA", (W, row_h * len(rows) + 12), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    y = 6
    for row in rows:
        total = sum(wd for _, wd in row) + gap * (len(row) - 1)
        x = (W - total) // 2
        for w, wd in row:
            d.rectangle([x, y, x + wd, y + row_h - 10], fill=(12, 12, 12, 255))
            d.text((x + pad, y + (row_h - 10) / 2), w, font=font, fill=(255, 255, 255, 255), anchor="lm")
            x += wd + gap
        y += row_h
    img.save(out)
    return out


def _ass_time(t: float) -> str:
    h, rem = divmod(max(t, 0), 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def subtitles_ass(words: list[dict], out: Path, chunk: int = 3) -> Path:
    """Short word groups along the bottom of the top panel, one group at a time."""
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,DejaVu Sans,62,&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,1,0,0,0,100,100,0,0,1,6,0,2,60,60,{H - SUB_BASELINE},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for i in range(0, len(words), chunk):
        group = words[i:i + chunk]
        nxt = words[i + chunk]["s"] if i + chunk < len(words) else group[-1]["e"] + 0.3
        text = " ".join(w["w"] for w in group).upper().replace("{", "").replace("}", "")
        lines.append(f"Dialogue: 0,{_ass_time(group[0]['s'])},{_ass_time(min(nxt, group[-1]['e'] + 0.4))},Sub,,0,0,0,,{text}")
    out.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    return out


def _has_subtitles_filter() -> bool:
    """Burned-in subtitles need an FFmpeg built with libass; skip them (with a note) if missing."""
    out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    if " subtitles " in out:
        return True
    print("Note: this FFmpeg has no libass, so subtitles are skipped. "
          "On macOS: brew reinstall ffmpeg (Homebrew builds include libass).")
    return False


def content_box(video: Path, tol: int = 14) -> tuple[int, int, int, int]:
    """(w, h, x, y) of the picture inside any flat-colour padding (HeyGen pads portrait
    photo avatars out to 16:9). Returns the full frame when there is no padding."""
    probe = video.with_suffix(".probe.png")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1", "-i", str(video), "-frames:v", "1", str(probe)],
                   check=True)
    im = Image.open(probe).convert("RGB")
    w, h = im.size
    bg = im.getpixel((2, 2))
    px = im.load()

    def differs(x, y):
        p = px[x, y]
        return max(abs(p[0] - bg[0]), abs(p[1] - bg[1]), abs(p[2] - bg[2])) > tol

    step = max(1, h // 60)
    cols = [x for x in range(w) if sum(differs(x, y) for y in range(0, h, step)) > 3]
    step = max(1, w // 60)
    rows = [y for y in range(h) if sum(differs(x, y) for x in range(0, w, step)) > 3]
    if not cols or not rows:
        return w, h, 0, 0
    x0, x1, y0, y1 = cols[0], cols[-1] + 1, rows[0], rows[-1] + 1
    cw, ch = (x1 - x0) // 2 * 2, (y1 - y0) // 2 * 2
    return cw, ch, x0, y0


def compose(avatar_mp4: Path, board_mp4: Path, movelog_mov: Path, title: Path, subs: Path, audio_wav: str,
            out_mp4: Path, duration: float, music: str = "", music_volume: float = 0.08) -> Path:
    cw, ch, cx, cy = content_box(avatar_mp4)
    c = f"0x{CANVAS[0]:02x}{CANVAS[1]:02x}{CANVAS[2]:02x}"
    inputs = ["-f", "lavfi", "-i", f"color=c={c}:s={W}x{H}:r=30:d={duration:.3f}",
              "-i", str(avatar_mp4), "-i", str(board_mp4), "-i", str(movelog_mov),
              "-loop", "1", "-t", f"{duration:.3f}", "-i", str(title), "-i", audio_wav]
    subs_path = str(subs).replace("\\", "/").replace(":", r"\:")
    fonts_path = str(FONTS).replace("\\", "/").replace(":", r"\:")
    vf = (
        f"[1:v]crop={cw}:{ch}:{cx}:{cy},split[a1][a2];"
        # background: the same footage, enlarged, blurred and darkened, filling the whole top panel
        f"[a1]scale={W}:{TOP_H}:force_original_aspect_ratio=increase,crop={W}:{TOP_H},"
        f"boxblur=24:2,eq=brightness=-0.07:saturation=0.9[blur];"
        # presenter at full panel height in the left column
        f"[a2]scale=-2:{TOP_H},crop='min(iw,{AVATAR_W})':{TOP_H}[sharp];"
        f"[0:v][blur]overlay=0:0:eof_action=repeat[c1];"
        f"[c1][sharp]overlay=x=({AVATAR_W}-w)/2:y=0:eof_action=repeat[c2];"
        f"[c2][3:v]overlay=x={LOG_X}:y={LOG_Y}:eof_action=repeat[c3];"
        f"[4:v]format=rgba,fade=in:st={TITLE_IN}:d=0.35:alpha=1,fade=out:st={TITLE_OUT}:d=0.45:alpha=1[t];"
        f"[c3][t]overlay=x=0:y={TITLE_Y}[c4];"
        f"[2:v]scale={W}:{W}[bd];[c4][bd]overlay=0:{BOARD_Y}:eof_action=repeat[c5];"
        + (f"[c5]subtitles=filename='{subs_path}':fontsdir='{fonts_path}'[v]" if _has_subtitles_filter()
           else "[c5]null[v]")
    )
    audio_in = 5
    if music:
        inputs += ["-stream_loop", "-1", "-i", music]
        af = f"[6:a]volume={music_volume}[m];[{audio_in}:a][m]amix=inputs=2:duration=first:dropout_transition=0[aout]"
        amap = ["-filter_complex", vf + ";" + af, "-map", "[v]", "-map", "[aout]"]
    else:
        amap = ["-filter_complex", vf, "-map", "[v]", "-map", f"{audio_in}:a"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, *amap, "-t", f"{duration:.3f}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_mp4)], check=True)
    return out_mp4
