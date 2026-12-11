"""Independent AI critic. A second model sees only the engine analysis, the detected
motifs, the Lichess facts and the script, and lists sentences the evidence does not
support. Its findings are warnings on the review page, not automatic rejections."""
from __future__ import annotations

import json
import re

from ..config import env
from ..lines import Line

PROMPT = """You are a strict chess fact-checker. Below is a chess line, verified evidence about it,
and a narration script for a short video. List every sentence in the script whose chess claim
(what a move does, why a move is a mistake, what is won, what a statistic says) is NOT supported
by the evidence or is contradicted by it. Ignore style. Do not flag hooks or calls to action that
make no chess claim.

Line: {line}
Key move: {key}
Engine facts: {facts}
Motifs per move (detected by code): {motifs}
Lichess facts: {lichess}

Script beats:
{beats}

Return ONLY JSON: {{"issues": [{{"beat": <number>, "sentence": "...", "problem": "..."}}]}}"""


def critique(script: dict, line: Line, facts: dict, cfg: dict) -> list[str]:
    import anthropic

    client = anthropic.Anthropic(api_key=env("ANTHROPIC_API_KEY"))
    core = {k: v for k, v in facts.items() if k not in ("motifs", "lichess", "motifs_all")}
    beats = "\n".join(f"{i + 1}. {b['text']}" for i, b in enumerate(script["beats"]))
    msg = client.messages.create(
        model=cfg.get("claude", {}).get("critic_model") or cfg.get("claude", {}).get("model", "claude-sonnet-5-5"),
        max_tokens=1500,
        messages=[{"role": "user", "content": PROMPT.format(
            line=line.numbered(), key=line.moves[line.key_ply], facts=json.dumps(core),
            motifs=json.dumps([m for m in facts.get("motifs", []) if m["motifs"]]),
            lichess=json.dumps(facts.get("lichess") or {}), beats=beats)}],
    )
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    m = re.search(r"\{.*\}", text, re.S)
    issues = json.loads(m.group(0)).get("issues", []) if m else []
    return [f"Critic, beat {i.get('beat')}: \"{i.get('sentence', '')}\" — {i.get('problem', '')}" for i in issues]
