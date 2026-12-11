"""Stacks avatar, caption and board into the final 1080x1920 Short with burned-in subtitles."""
from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from .board import _font

W, H = 1080, 1920
AVATAR_H = 720
CAPTION_H = 120
BOARD_Y = AVATAR_H + CAPTION_H   # 840; board is 1080 tall, ends at 1920
BG = (244, 239, 230)


def caption_png(text: str, out: Path) -> Path:
    """Black word boxes with white text, like the format the channel copies."""
    img = Image.new("RGB", (W, CAPTION_H), BG)
    d = ImageDraw.Draw(img)
    font = _font(56)
    words = text.split()
    gap, pad = 12, 14
    widths = [int(d.textlength(w, font=font)) + 2 * pad for w in words]
    # wrap into at most two rows
    rows, cur, cur_w = [], [], 0
    for w, wd in zip(words, widths):
        if cur and cur_w + wd + gap > W - 80:
            rows.append(cur)
            cur, cur_w = [], 0
        cur.append((w, wd))
        cur_w += wd + gap
    rows.append(cur)
    if len(rows) > 2:  # shrink if it does not fit
        return caption_png(" ".join(words[: max(2, len(words) * 2 // len(rows))]), out)
    row_h = 54 if len(rows) == 2 else 76
    y = (CAPTION_H - row_h * len(rows)) // 2
    for row in rows:
        total = sum(wd for _, wd in row) + gap * (len(row) - 1)
        x = (W - total) // 2
        for w, wd in row:
            d.rectangle([x, y, x + wd, y + row_h - 6], fill=(15, 15, 15))
            d.text((x + pad, y + (row_h - 6) / 2), w, font=_font(46 if len(rows) == 2 else 56),
                   fill=(255, 255, 255), anchor="lm")
            x += wd + gap
        y += row_h
    img.save(out)
    return out


def _ass_time(t: float) -> str:
    h, rem = divmod(max(t, 0), 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def subtitles_ass(words: list[dict], out: Path, chunk: int = 3) -> Path:
    """Short word groups, bottom of the avatar panel, current group only."""
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,DejaVu Sans,64,&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,1,0,0,0,100,100,0,0,1,6,0,2,60,60,{H - AVATAR_H + 40},1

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


def compose(avatar_mp4: Path, board_mp4: Path, caption: Path, subs: Path, audio_wav: str,
            out_mp4: Path, duration: float, music: str = "", music_volume: float = 0.08) -> Path:
    inputs = ["-f", "lavfi", "-i", f"color=c=0x{BG[0]:02x}{BG[1]:02x}{BG[2]:02x}:s={W}x{H}:r=30:d={duration:.3f}",
              "-i", str(avatar_mp4), "-i", str(board_mp4), "-i", str(caption), "-i", audio_wav]
    subs_path = str(subs).replace("\\", "/").replace(":", r"\:")
    vf = (
        "[1:v]scale=1080:720[av];[2:v]scale=1080:1080[bd];"
        f"[0:v][av]overlay=0:0:shortest=1[a];[a][3:v]overlay=0:{AVATAR_H}[b];"
        f"[b][bd]overlay=0:{BOARD_Y}:eof_action=repeat[c];"
        + (f"[c]subtitles=filename='{subs_path}'[v]" if _has_subtitles_filter() else "[c]null[v]")
    )
    if music:
        inputs += ["-stream_loop", "-1", "-i", music]
        af = f"[5:a]volume={music_volume}[m];[4:a][m]amix=inputs=2:duration=first:dropout_transition=0[aout]"
        amap = ["-filter_complex", vf + ";" + af, "-map", "[v]", "-map", "[aout]"]
    else:
        amap = ["-filter_complex", vf, "-map", "[v]", "-map", "4:a"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, *amap, "-t", f"{duration:.3f}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_mp4)], check=True)
    return out_mp4
