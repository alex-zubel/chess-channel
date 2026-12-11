"""Local approval page: http://localhost:8765 lists drafted scripts with the board,
the beats and their moves, and Approve / Reject buttons. Standard library only."""
from __future__ import annotations

import html
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

import chess
import chess.svg

from . import jobs as J
from . import pipeline
from .lines import get_line

CSS = """body{font:15px/1.5 system-ui,sans-serif;max-width:980px;margin:24px auto;padding:0 16px;color:#222}
.job{border:1px solid #ddd;border-radius:10px;padding:16px;margin:16px 0;display:grid;grid-template-columns:300px 1fr;gap:20px}
.beat{margin:6px 0}.mv{color:#8a5a00;font-family:monospace}.err{color:#b00020}.warn{color:#8a5a00;background:#fff6dd;padding:4px 8px;border-radius:6px;margin:4px 0}
textarea{width:100%;height:60px}button{padding:8px 16px;margin-right:8px;border-radius:6px;border:1px solid #888;cursor:pointer}
.ok{background:#1f7a3a;color:#fff;border-color:#1f7a3a}.no{background:#fff}"""


def _job_html(job: J.Job) -> str:
    line = get_line(job.source_id)
    script = job.read_json("script.json")
    facts = job.read_json("facts.json")
    validation = job.read_json("validation.json")
    errors, warnings = validation["errors"], validation.get("warnings", [])
    lich = facts.get("lichess") or {}
    stats = ""
    if lich.get("games_at_key_position"):
        stats = (f"<p>Lichess ({lich['rating_buckets']}): {html.escape(str(lich.get('opening_name')))}; "
                 f"{lich['games_at_key_position']:,} games reach the key position, "
                 f"{lich['key_move_played_pct']}% play the key move</p>")
    if line.source_url:
        stats += f"<p><a href='{html.escape(line.source_url)}'>Lichess puzzle</a>, rating {line.rating}</p>"
    motifs = ", ".join(facts.get("motifs_all", [])) or "none"
    from .schedule import local_label
    when = local_label(CFG, job.params.get("language", "en"), job.params.get("publish_at"))
    stats += f"<p><b>Publishes:</b> {html.escape(when)}</p>" if when else ""
    board = line.boards()[-1]
    svg = chess.svg.board(board, size=300, orientation=chess.BLACK if line.side == "black" else chess.WHITE,
                          lastmove=line.uci_moves()[-1] if line.moves else None)
    beats, ply = [], 0
    for b in script["beats"]:
        mv = " ".join(line.moves[ply:ply + int(b["plies"])])
        ply += int(b["plies"])
        beats.append(f"<div class=beat>{html.escape(b['text'])} <span class=mv>{html.escape(mv)}</span></div>")
    words = sum(len(b["text"].split()) for b in script["beats"])
    err = "".join(f"<div class=err>Validator: {html.escape(e)}</div>" for e in errors)
    err += "".join(f"<div class=warn>Check: {html.escape(w)}</div>" for w in warnings)
    return f"""<div class=job><div>{svg}<p><b>{html.escape(line.name)}</b><br>{html.escape(line.numbered())}</p>
<p>Engine: {html.escape(facts['outcome'])}<br>Motifs: {html.escape(motifs)}</p>{stats}</div><div>
<h3>{html.escape(script['title'])}</h3><p><i>Caption:</i> {html.escape(script['screen_title'])} ·
{job.params['language']} · {job.params['level']} · {job.params['duration_s']}s · {words} words</p>
{''.join(beats)}{err}
<details><summary>Description and tags</summary><pre>{html.escape(script['description'])}\n\n{html.escape(', '.join(script['tags']))}</pre></details>
<form method=post><input type=hidden name=job value="{job.id}"><textarea name=note placeholder="Note (required to reject; fed into the next draft)"></textarea><br>
<button class=ok name=action value=approve {'disabled' if errors else ''}>Approve</button>
<button class=no name=action value=reject>Reject and redraft</button></form></div></div>"""


CFG: dict = {}


def serve(cfg: dict, port: int = 8765) -> None:
    CFG.update(cfg)
    class Handler(BaseHTTPRequestHandler):
        def _page(self, msg=""):
            drafted = J.list_jobs("drafted")
            body = "".join(_job_html(j) for j in drafted) or "<p>No scripts waiting for review.</p>"
            out = f"<!doctype html><meta charset=utf-8><title>Review queue</title><style>{CSS}</style><h1>Review queue ({len(drafted)})</h1><p>{html.escape(msg)}</p>{body}"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(out.encode("utf-8"))

        def do_GET(self):
            self._page()

        def do_POST(self):
            form = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
            job = J.load_job(form["job"][0])
            note = form.get("note", [""])[0].strip()
            if form["action"][0] == "approve":
                pipeline.approve(job, note)
                msg = f"Approved {job.id}. Render it with: chess-shorts render {job.id}"
            elif not note:
                msg = "Add a note to reject, so the next draft can fix it."
            else:
                pipeline.reject(job, note)
                pipeline.draft(cfg, job.source_id, job.params, job=job)
                msg = f"Rejected and redrafted {job.id}."
            self._page(msg)

        def log_message(self, *args):
            pass

    print(f"Review queue at http://localhost:{port}  (Ctrl+C to stop)")
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":  # pragma: no cover
    from .config import load_config
    serve(load_config())
