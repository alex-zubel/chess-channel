"""chess-shorts command line.

  chess-shorts lines                         list curated traps and puzzles
  chess-shorts check-book                    verify every line with Stockfish
  chess-shorts draft mortimer-trap --duration 40 --level beginner --language en
  chess-shorts queue                         jobs and their status
  chess-shorts review [JOB]                  approve/edit/reject in the terminal
  chess-shorts review-web                    approval page at http://localhost:8765
  chess-shorts render JOB                    voice + board + avatar + compose
  chess-shorts upload JOB [--at ISO_TIME]    upload to the language's channel
  chess-shorts auth en                       store the OAuth token for a channel
  chess-shorts plan --days 7                  draft a week: next unused lines, one per day
  chess-shorts render-approved               render every approved script
  chess-shorts run mortimer-trap --auto-approve   draft + render in one go (testing)
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

from . import jobs as J
from . import pipeline
from .config import load_config
from .lines import load_book


def _params(cfg, a):
    return pipeline.default_params(cfg, language=a.language, level=a.level, duration_s=a.duration,
                                   tone=a.tone, cta=a.cta)


def _add_params(p):
    p.add_argument("line_id")
    p.add_argument("--language")
    p.add_argument("--level", choices=["beginner", "intermediate", "advanced"])
    p.add_argument("--duration", type=int, help="target length in seconds (20-60)")
    p.add_argument("--tone", choices=["energetic", "calm", "teacher"])
    p.add_argument("--cta", choices=["subscribe", "lead_magnet", "none"])


def _print_script(job: J.Job) -> None:
    s = job.read_json("script.json")
    print(f"\n=== {job.id} ===\nTitle:   {s['title']}\nCaption: {s['screen_title']}\n")
    from .lines import get_line
    line = get_line(job.source_id)
    ply = 0
    for i, b in enumerate(s["beats"]):
        mv = " ".join(line.moves[ply:ply + int(b["plies"])])
        ply += int(b["plies"])
        print(f"  {i + 1}. {b['text']}" + (f"   [{mv}]" if mv else ""))
    v = job.read_json("validation.json")
    print("\nValidator: " + ("OK" if not v["errors"] else "; ".join(v["errors"])))
    for w in v.get("warnings", []):
        print("Check:     " + w)


def cmd_review(cfg, job_id):
    queue = [J.load_job(job_id)] if job_id else J.list_jobs("drafted")
    if not queue:
        print("Nothing waiting for review.")
    for job in queue:
        while True:
            _print_script(job)
            choice = input("\n[a]pprove  [e]dit in $EDITOR  [r]eject with note  [s]kip > ").strip().lower()
            if choice == "a":
                try:
                    pipeline.approve(job)
                    print("Approved.")
                    break
                except RuntimeError as e:
                    print(e)
            elif choice == "e":
                subprocess.call([os.environ.get("EDITOR", "nano"), str(job.path("script.json"))])
                pipeline.revalidate(job)
            elif choice == "r":
                note = input("What should change? > ").strip()
                pipeline.reject(job, note)
                pipeline.draft(cfg, job.source_id, job.params, job=job)
            elif choice == "s":
                break


def main(argv=None):
    ap = argparse.ArgumentParser(prog="chess-shorts")
    ap.add_argument("--config")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("lines")
    sub.add_parser("check-book")
    _add_params(sub.add_parser("draft"))
    sub.add_parser("queue")
    sub.add_parser("review").add_argument("job_id", nargs="?")
    sub.add_parser("review-web").add_argument("--port", type=int, default=8765)
    sub.add_parser("render").add_argument("job_id")
    up = sub.add_parser("upload")
    up.add_argument("job_id")
    up.add_argument("--at", help="publish time, ISO 8601 e.g. 2027-01-05T17:00:00Z")
    sub.add_parser("auth").add_argument("language")
    ip = sub.add_parser("import-puzzles", help="pick puzzles from the Lichess puzzle dump")
    ip.add_argument("dump", help="path to lichess_db_puzzle.csv.zst (or an unpacked .csv)")
    ip.add_argument("--themes", default="", help="comma list, e.g. fork,pin,backRankMate")
    ip.add_argument("--rating", default="800-1600", help="min-max puzzle rating")
    ip.add_argument("--min-popularity", type=int, default=80)
    ip.add_argument("--min-plays", type=int, default=500)
    ip.add_argument("--max-plies", type=int, default=8)
    ip.add_argument("--limit", type=int, default=100)
    ip.add_argument("--per-theme", type=int, help="take this many puzzles per listed theme (even mix)")
    sub.add_parser("lichess-stats", help="real-game stats for a trap").add_argument("line_id")
    rk = sub.add_parser("rank-traps", help="rank all traps by how often real players fall for them")
    rk.add_argument("--level", default="beginner", choices=["beginner", "intermediate", "advanced"])
    pl = sub.add_parser("plan", help="draft the next N days of Shorts, one publish slot per day")
    pl.add_argument("--days", type=int, default=7)
    pl.add_argument("--language")
    pl.add_argument("--start", help="first day YYYY-MM-DD (default: tomorrow)")
    sub.add_parser("render-approved", help="render every approved script")
    run = sub.add_parser("run")
    _add_params(run)
    run.add_argument("--auto-approve", action="store_true", help="skip human review (testing only)")
    a = ap.parse_args(argv)
    cfg = load_config(a.config)

    if a.cmd == "lines":
        for line in load_book().values():
            print(f"{line.id:24} {line.kind:7} {line.level:13} {line.name}")
    elif a.cmd == "check-book":
        from .engine import verify_book
        problems = verify_book(list(load_book().values()))
        print("All lines verified." if not problems else "\n".join(problems))
        sys.exit(1 if problems else 0)
    elif a.cmd == "draft":
        job = pipeline.draft(cfg, a.line_id, _params(cfg, a))
        _print_script(job)
        print(f"\nReview with: chess-shorts review {job.id}")
    elif a.cmd == "queue":
        from .schedule import local_label, stock
        for j in J.list_jobs():
            when = local_label(cfg, j.params.get("language", "en"), j.params.get("publish_at"))
            print(f"{j.status:10} {when:17} {j.id}" + (f"  https://youtube.com/shorts/{j.youtube_id}" if j.youtube_id else ""))
        lang = cfg.get("defaults", {}).get("language", "en")
        s = stock(lang)
        print(f"\nUnused lines for '{lang}': {s['traps']} traps, {s['puzzles']} puzzles "
              f"(about {s['traps'] + s['puzzles']} days of daily Shorts)")
    elif a.cmd == "review":
        cmd_review(cfg, a.job_id)
    elif a.cmd == "review-web":
        from .review_web import serve
        serve(cfg, a.port)
    elif a.cmd == "render":
        pipeline.render(cfg, J.load_job(a.job_id))
    elif a.cmd == "upload":
        pipeline.publish(cfg, J.load_job(a.job_id), a.at)
    elif a.cmd == "auth":
        from .upload.youtube import authorize
        print("Authorised channel:", authorize(cfg, a.language))
    elif a.cmd == "import-puzzles":
        from pathlib import Path
        from .lichess import import_puzzles
        lo, hi = (int(x) for x in a.rating.split("-"))
        n = import_puzzles(Path(a.dump), [t for t in a.themes.split(",") if t], lo, hi, a.min_popularity,
                           a.min_plays, a.max_plies, a.limit, per_theme=a.per_theme)
        print(f"Added {n} puzzles to data/puzzles_lichess.yaml. List them with: chess-shorts lines")
    elif a.cmd == "lichess-stats":
        import json as _json
        from .lichess import Explorer, explorer_facts
        from .lines import get_line
        line = get_line(a.line_id)
        for level in ("beginner", "intermediate", "advanced"):
            print(level, _json.dumps(explorer_facts(line, level, Explorer()), indent=2))
    elif a.cmd == "rank-traps":
        import json as _json
        from .lichess import Explorer, explorer_facts
        from .schedule import TRAP_STATS
        ex, rows = Explorer(), []
        for line in (l for l in load_book().values() if l.kind == "trap"):
            f = explorer_facts(line, a.level, ex)
            rows.append({"id": line.id, "name": line.name, "games": f.get("games_at_key_position") or 0,
                         "fall_pct": f.get("key_move_played_pct") or 0.0})
            print(f"  {line.name:36} {rows[-1]['fall_pct']:5.1f}% of {rows[-1]['games']:>7,} games")
        rows.sort(key=lambda r: (r["fall_pct"] * min(r["games"], 5000)), reverse=True)
        TRAP_STATS.write_text(_json.dumps({"level": a.level, "traps": rows}, indent=2), encoding="utf-8")
        print(f"\nSaved to {TRAP_STATS.name}; plan now uses the most common traps first.")
    elif a.cmd == "plan":
        import datetime as _dt
        from .schedule import local_label, next_lines, next_slots
        lang = a.language or cfg.get("defaults", {}).get("language", "en")
        start = _dt.date.fromisoformat(a.start) if a.start else None
        lines = next_lines(a.days, lang)
        if len(lines) < a.days:
            print(f"Only {len(lines)} unused lines left: add traps or import more puzzles.")
        slots = next_slots(cfg, lang, len(lines), start)
        for line, slot in zip(lines, slots):
            dur = 40 if line.kind == "trap" else 30
            params = pipeline.default_params(cfg, language=lang, duration_s=dur, level=line.level)
            params["publish_at"] = slot
            job = pipeline.draft(cfg, line.id, params, log=lambda *x: None)
            errs = job.read_json("validation.json")["errors"]
            print(f"{local_label(cfg, lang, slot):17} {line.kind:6} {line.name:32} "
                  f"{'needs edit: ' + errs[0] if errs else 'ready for review'}")
        print("\nReview the batch with: chess-shorts review-web   (then: chess-shorts render-approved)")
    elif a.cmd == "render-approved":
        for job in J.list_jobs("approved"):
            pipeline.render(cfg, job)
    elif a.cmd == "run":
        job = pipeline.draft(cfg, a.line_id, _params(cfg, a))
        _print_script(job)
        if not a.auto_approve:
            cmd_review(cfg, job.id)
            job = J.load_job(job.id)
        else:
            try:
                pipeline.approve(job, "auto-approved (testing)")
            except RuntimeError as e:
                print(f"Not rendered: {e}")
                return
        if job.status == "approved":
            pipeline.render(cfg, job)


if __name__ == "__main__":
    main()
