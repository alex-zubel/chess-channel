"""The steps, each runnable on its own: draft -> review -> render -> upload."""
from __future__ import annotations

import os
from pathlib import Path

from . import jobs as J
from .lichess import Explorer, explorer_facts
from .script.critic import critique
from .script.validator import soft_warnings
from .tactics import all_motifs, line_motifs
from .avatar import get_avatar
from .board import BoardRenderer, move_schedule
from .compose import compose, title_png
from .subtitles import SubtitleTrack
from .movelog import MoveLog
from .engine import analyse_line
from .lines import get_line
from .script import generate_script, validate_script
from .voice import Narration, get_voice

MAX_ATTEMPTS = 3


def default_params(cfg: dict, **overrides) -> dict:
    p = dict(cfg.get("defaults", {}))
    p.update({k: v for k, v in overrides.items() if v is not None})
    p["duration_s"] = int(p.get("duration_s", 45))
    return p


def draft(cfg: dict, line_id: str, params: dict, job: J.Job | None = None, log=print) -> J.Job:
    """Engine facts + script, retried until it validates. No paid rendering happens here."""
    line = get_line(line_id)
    job = job or J.new_job(line_id, params)
    log(f"[{job.id}] analysing with Stockfish ...")
    facts = analyse_line(line)
    facts["motifs"] = line_motifs(line)
    facts["motifs_all"] = sorted(all_motifs(line, facts["motifs"]))
    facts["lichess"] = None
    if line.kind == "trap":
        if os.environ.get("LICHESS_TOKEN"):
            log(f"[{job.id}] querying the Lichess opening explorer ...")
            facts["lichess"] = explorer_facts(line, job.params.get("level", "beginner"), Explorer())
        else:
            log(f"[{job.id}] LICHESS_TOKEN not set: no real-game statistics for this script")
    job.write_json("facts.json", facts)

    notes = list(job.review_notes)
    errors: list[str] = []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        log(f"[{job.id}] writing script (attempt {attempt}) ...")
        script = generate_script(line, facts, job.params, cfg, notes)
        errors = validate_script(script, line, facts, job.params)
        if not errors:
            break
        log(f"[{job.id}] validator: " + "; ".join(errors))
        notes = notes + [f"Previous draft was rejected by the validator: {e}" for e in errors]
    job.write_json("script.json", script)
    warnings = soft_warnings(script, line, facts) if not errors else []
    if not errors and cfg.get("providers", {}).get("critic", "none") == "claude":
        log(f"[{job.id}] independent critic reviewing the explanation ...")
        warnings += critique(script, line, facts, cfg)
    job.write_json("validation.json", {"errors": errors, "warnings": warnings})
    job.set_status("drafted", "validator errors: " + "; ".join(errors) if errors else "valid")
    return job


def approve(job: J.Job, note: str = "") -> None:
    errs = job.read_json("validation.json")["errors"] if job.path("validation.json").exists() else []
    if errs:
        raise RuntimeError("Script still fails validation; edit it or redraft: " + "; ".join(errs))
    job.set_status("approved", note)


def reject(job: J.Job, note: str) -> None:
    job.review_notes.append(note)
    job.set_status("rejected", note)


def revalidate(job: J.Job) -> list[str]:
    """After a human edits script.json by hand."""
    line = get_line(job.source_id)
    script, facts = job.read_json("script.json"), job.read_json("facts.json")
    errors = validate_script(script, line, facts, job.params)
    job.write_json("validation.json", {"errors": errors,
                                       "warnings": soft_warnings(script, line, facts) if not errors else []})
    return errors


def render(cfg: dict, job: J.Job, log=print) -> Path:
    if job.status not in ("approved", "rendered"):
        raise RuntimeError(f"Job is '{job.status}'. Only approved scripts are rendered.")
    line = get_line(job.source_id)
    script = job.read_json("script.json")
    beats = script["beats"]
    work = job.dir / "work"
    work.mkdir(exist_ok=True)

    log(f"[{job.id}] narration ...")
    narration_file = job.path("narration.json")
    if narration_file.exists():
        nar = Narration.load(narration_file)
    else:
        nar = get_voice(cfg).narrate([b["text"] for b in beats], work / "voice", job.params["language"])
        nar.save(narration_file)

    log(f"[{job.id}] board animation and move log ...")
    times = move_schedule(line, beats, nar.beat_starts, nar.beat_ends, nar.words)
    rc = cfg.get("render", {})
    fps = rc.get("fps", 30)
    length = nar.duration + 0.6
    board_mp4 = BoardRenderer(line, rc.get("board_theme", "classic")).render(times, length, work / "board.mp4", fps)
    movelog_mov = MoveLog(line).render(times, length, work / "movelog.mov", fps)

    log(f"[{job.id}] avatar ...")
    avatar_mp4 = work / "avatar.mp4"
    if not avatar_mp4.exists():
        get_avatar(cfg).make_clip(nar.audio, avatar_mp4)

    log(f"[{job.id}] composing ...")
    kicker = "Opening trap" if line.kind == "trap" else "Chess puzzle"
    title = title_png(script["screen_title"], work / "title.png", kicker)
    subs = SubtitleTrack(nar.words).render(length, work / "subs.mov", fps)
    out = job.path("short.mp4")
    compose(avatar_mp4, board_mp4, movelog_mov, title, subs, nar.audio, out, length,
            rc.get("music", ""), rc.get("music_volume", 0.08))
    job.set_status("rendered")
    log(f"[{job.id}] done: {out}")
    return out


def publish(cfg: dict, job: J.Job, publish_at: str | None = None, log=print) -> str:
    from .upload.youtube import upload

    if job.status != "rendered":
        raise RuntimeError("Render the job first.")
    # default to the slot `plan` gave this job; a slot already in the past means "now"
    publish_at = publish_at or job.params.get("publish_at")
    if publish_at:
        import datetime as dt
        if dt.datetime.fromisoformat(publish_at.replace("Z", "+00:00")) <= dt.datetime.now(dt.timezone.utc):
            publish_at = None
    vid = upload(cfg, job.params["language"], job.path("short.mp4"), job.read_json("script.json"), publish_at)
    job.youtube_id = vid
    job.set_status("published", f"https://youtube.com/shorts/{vid}" + (f" scheduled {publish_at}" if publish_at else ""))
    log(f"[{job.id}] uploaded: https://youtube.com/shorts/{vid}")
    return vid
