"""Daily publishing: pick the next unused lines and give each Short a publish slot.

`chess-shorts plan --days 7` drafts a week of Shorts in one go (scripts only, which
cost cents), each with its own publish date at the channel's daily time. You review
the batch once, render the approved ones, and `upload` schedules each at its slot.
Lines are never reused on the same channel, and traps and puzzles alternate while
both are available, so consecutive videos differ (YouTube's spam policy)."""
from __future__ import annotations

import datetime as dt
from collections import defaultdict
from zoneinfo import ZoneInfo

from . import jobs as J
from .config import ROOT
from .lines import Line, load_book

TRAP_STATS = ROOT / "data" / "trap_stats.json"   # written by `chess-shorts rank-traps`

DEFAULT_TIME = "17:00"
DEFAULT_TZ = "America/Toronto"


def channel_cfg(cfg: dict, language: str) -> dict:
    return cfg.get("youtube", {}).get("channels", {}).get(language, {})


def used_line_ids(language: str) -> set[str]:
    """Lines already drafted for this channel (rejected drafts still count once redrafted)."""
    return {j.source_id for j in J.list_jobs() if j.params.get("language") == language}


def taken_slots(language: str) -> set[str]:
    return {j.params["publish_at"] for j in J.list_jobs()
            if j.params.get("language") == language and j.params.get("publish_at")}


def next_lines(n: int, language: str) -> list[Line]:
    """Unused lines, alternating trap / puzzle, puzzles rotating through themes."""
    used = used_line_ids(language)
    book = [l for l in load_book().values() if l.id not in used]
    traps = [l for l in book if l.kind == "trap"]
    if TRAP_STATS.exists():                              # most commonly fallen-for traps first
        import json
        order = {r["id"]: i for i, r in enumerate(json.loads(TRAP_STATS.read_text(encoding="utf-8"))["traps"])}
        traps.sort(key=lambda l: order.get(l.id, len(order)))
    by_theme: dict[str, list[Line]] = defaultdict(list)
    for p in (l for l in book if l.kind == "puzzle"):
        by_theme[_theme_key(p)].append(p)
    puzzles: list[Line] = []
    while any(by_theme.values()):                       # round-robin across themes
        for key in list(by_theme):
            if by_theme[key]:
                puzzles.append(by_theme[key].pop(0))
    out: list[Line] = []
    want_trap = True
    while len(out) < n and (traps or puzzles):
        pool = traps if (want_trap and traps) or not puzzles else puzzles
        out.append(pool.pop(0))
        want_trap = not want_trap
    return out


def _theme_key(p: Line) -> str:
    preferred = ("smotheredMate", "doubleCheck", "skewer", "backRankMate", "discoveredAttack",
                 "pin", "fork", "mateIn2", "hangingPiece")
    return next((t for t in preferred if t in (p.themes or [])), (p.themes or ["other"])[0])


def next_slots(cfg: dict, language: str, n: int, start: dt.date | None = None) -> list[str]:
    """The next n free daily slots, as UTC ISO timestamps for YouTube's publishAt."""
    ch = channel_cfg(cfg, language)
    tz = ZoneInfo(ch.get("timezone", DEFAULT_TZ))
    hh, mm = (int(x) for x in str(ch.get("publish_time", DEFAULT_TIME)).split(":"))
    taken = taken_slots(language)
    now = dt.datetime.now(tz)
    day = start or (now.date() + dt.timedelta(days=1))
    out: list[str] = []
    while len(out) < n:
        local = dt.datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz)
        iso = local.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if local > now and iso not in taken:
            out.append(iso)
        day += dt.timedelta(days=1)
    return out


def local_label(cfg: dict, language: str, iso: str | None) -> str:
    if not iso:
        return ""
    tz = ZoneInfo(channel_cfg(cfg, language).get("timezone", DEFAULT_TZ))
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(tz).strftime("%a %b %d %H:%M")


def stock(language: str) -> dict:
    """How many unused traps and puzzles are left for this channel."""
    used = used_line_ids(language)
    left = [l for l in load_book().values() if l.id not in used]
    return {"traps": sum(l.kind == "trap" for l in left), "puzzles": sum(l.kind == "puzzle" for l in left)}
