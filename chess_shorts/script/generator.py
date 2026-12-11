"""Writes the narration. Claude by default; an offline template for testing.

Script JSON shape (both generators produce it):
{
  "title": "YouTube title, <= 70 chars",
  "screen_title": "2-6 word caption shown between avatar and board",
  "beats": [{"text": "spoken sentence(s)", "plies": 0}, ...],
  "description": "YouTube description",
  "tags": ["chess", ...],
  "pinned_comment": "question that invites replies"
}
"plies" = how many moves of the line are played on the board while that beat is spoken.
The plies across all beats must add up to the full line, in order.
"""
from __future__ import annotations

import json
import re

from ..config import env
from ..lines import Line

WORDS_PER_SECOND = 2.5

LEVEL_GUIDE = {
    "beginner": "Assume the viewer knows how pieces move but not opening names. No jargon without a 3-word explanation.",
    "intermediate": "Viewer knows common openings and tactics (pin, fork). Name the opening and the tactic.",
    "advanced": "Viewer is club level. Be concise, name ideas precisely, mention the engine's view of alternatives.",
}
TONE_GUIDE = {
    "energetic": "Fast, punchy, playful. Short sentences. One exclamation in the hook.",
    "calm": "Relaxed and clear, like explaining to a friend.",
    "teacher": "Patient coach. Explain the why behind each move.",
}
CTA_GUIDE = {
    "subscribe": "End with one short line asking to subscribe for a new trap every day.",
    "lead_magnet": "End with one short line pointing to the free opening guide linked in the description.",
    "none": "No call to action; end on the payoff.",
}
LANG_NAMES = {"en": "English", "ru": "Russian", "es": "Spanish", "de": "German", "fr": "French",
              "pt": "Portuguese", "uk": "Ukrainian", "pl": "Polish", "hi": "Hindi", "tr": "Turkish"}

SYSTEM = """You write narration for 30-60 second vertical chess videos (YouTube Shorts).
A talking presenter reads your script while an animated board plays the moves.
Hard rules:
- Use ONLY the moves and engine facts given. Never invent moves, evaluations or outcomes.
- Spell moves out for speech ("knight takes e5", "queen a5 check"), never "Nxe5".
- The first beat is a hook under 12 words that creates curiosity, with plies = 0.
- Every move of the line must be played: the "plies" values must sum exactly to the total given, in order.
- Name a tactic (fork, pin, discovered attack, back-rank mate...) only if it appears in the motifs given.
- Use a percentage or statistic only if it appears in the Lichess facts given, rounded honestly.
- Explain WHY the key move fails using the engine facts and motifs, not general opening clichés.
- Hit the word budget within 10 percent.
- Submit the script with the submit_script tool."""


def _user_prompt(line: Line, facts: dict, params: dict, notes: list[str]) -> str:
    budget = int(params["duration_s"] * WORDS_PER_SECOND)
    lang = LANG_NAMES.get(params["language"], params["language"])
    note_block = ""
    if notes:
        note_block = "\nReviewer feedback on earlier drafts (follow it):\n" + "\n".join(f"- {n}" for n in notes)
    return f"""Write the script.

Content
- Format: {"opening trap/gambit" if line.kind == "trap" else "puzzle"}
- Name: {line.name}{f" ({line.opening})" if line.opening else ""}
- Line ({len(line.moves)} plies): {line.numbered()}
- Key move (ply index {line.key_ply}, 0-based): {line.moves[line.key_ply]}
- The viewer plays: {line.side}
- Idea: {line.idea}
- Engine facts (Stockfish): {json.dumps({k: v for k, v in facts.items() if k not in ("motifs", "lichess", "motifs_all")})}
- Tactical motifs per move (detected in code{", plus Lichess puzzle themes" if line.themes else ""}): {json.dumps([m for m in facts.get("motifs", []) if m["motifs"]])}
- All motifs you may name: {", ".join(facts.get("motifs_all", [])) or "none"}
- Lichess real-game facts: {json.dumps(facts.get("lichess") or {}) if facts.get("lichess") else "none available; use no statistics"}
{f"- Lichess puzzle: rating {line.rating}, source {line.source_url}. Credit it in the description as 'Puzzle from Lichess.org ({line.source_url})'." if line.source_url else ""}
{f"- Start position FEN: {line.fen}" if line.fen else ""}

Settings
- Language: {lang}. Write every text field in {lang}.
- Length: {params["duration_s"]} seconds = about {budget} spoken words in total.
- Level: {params["level"]}. {LEVEL_GUIDE[params["level"]]}
- Tone: {params["tone"]}. {TONE_GUIDE[params["tone"]]}
- Call to action: {CTA_GUIDE[params["cta"]]}
{note_block}

Return JSON with keys: title (<= 70 chars, curiosity, no clickbait lies), screen_title (2-6 words),
beats (list of {{"text", "plies"}}), description (2-4 sentences + the line in notation),
tags (8-12 strings), pinned_comment (one question)."""


def _extract_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("Model did not return JSON")
    return json.loads(m.group(0))


def generate_with_claude(line: Line, facts: dict, params: dict, cfg: dict, notes: list[str]) -> dict:
    import anthropic

    client = anthropic.Anthropic(api_key=env("ANTHROPIC_API_KEY"))
    # The script comes back as arguments to a submit_script tool, which the API checks
    # against SCRIPT_SCHEMA. If the model answers in text instead, parse it; if that
    # fails, ask once more with the parse error.
    messages = [{"role": "user", "content": _user_prompt(line, facts, params, notes)}]
    for _ in range(2):
        msg = client.messages.create(
            model=cfg.get("claude", {}).get("model", "claude-sonnet-5-5"),
            max_tokens=cfg.get("claude", {}).get("max_tokens", 8000),
            system=SYSTEM,
            tools=[{"name": "submit_script", "description": "Submit the finished narration script.",
                    "input_schema": SCRIPT_SCHEMA}],
            messages=messages,
        )
        if msg.stop_reason == "max_tokens":
            raise RuntimeError("Script was cut off at max_tokens; raise claude.max_tokens in config.yaml")
        for block in msg.content:
            if getattr(block, "type", "") == "tool_use":
                return dict(block.input)
        text = "".join(getattr(b, "text", "") for b in msg.content)
        try:
            return _extract_json(text)
        except (ValueError, json.JSONDecodeError) as e:
            messages += [{"role": "assistant", "content": text},
                         {"role": "user", "content": f"That was not valid JSON ({e}). Submit it with the submit_script tool."}]
    raise ValueError("Claude did not return a usable script")


SCRIPT_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "screen_title": {"type": "string"},
        "beats": {"type": "array", "items": {"type": "object", "properties": {
            "text": {"type": "string"}, "plies": {"type": "integer", "minimum": 0}},
            "required": ["text", "plies"]}},
        "description": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "pinned_comment": {"type": "string"},
    },
    "required": ["title", "screen_title", "beats", "description", "tags", "pinned_comment"],
}


PIECE_WORDS = {"N": "knight", "B": "bishop", "R": "rook", "Q": "queen", "K": "king"}


def spoken_move(san: str) -> str:
    """'Nxe5' -> 'knight takes e5', 'O-O' -> 'castles', 'Qa5+' -> 'queen a5, check'."""
    if san.startswith("O-O-O"):
        return "castles long"
    if san.startswith("O-O"):
        return "castles"
    suffix = ", checkmate" if san.endswith("#") else ", check" if san.endswith("+") else ""
    core = san.rstrip("+#")
    piece = PIECE_WORDS.get(core[0], "pawn") if core[0] in PIECE_WORDS else "pawn"
    body = core[1:] if core[0] in PIECE_WORDS else core
    target = re.findall(r"[a-h][1-8]", body)[-1]
    promo = f" promotes to {PIECE_WORDS[body[-1]]}" if "=" in body else ""
    verb = " takes " if "x" in body else " "
    return f"{piece}{verb}{target}{promo}{suffix}"


def generate_with_template(line: Line, facts: dict, params: dict) -> dict:
    """Offline generator so the pipeline runs end to end without an API key (English only)."""
    k = line.key_ply
    setup_moves = [spoken_move(m) for m in line.moves[:k]]
    rest = [spoken_move(m) for m in line.moves[k + 1:]]
    pct = (facts.get("lichess") or {}).get("key_move_played_pct")
    if line.kind == "trap":
        hook = f"{round(pct)}% of players fall for this!" if pct else "This free pawn is poisoned!"
    else:
        hook = "Can you find the winning move?"
    beats = [{"text": hook, "plies": 0}]
    if setup_moves:
        beats.append({"text": "The game starts: " + ", ".join(setup_moves) + ".", "plies": k})
    beats.append({"text": f"Now {spoken_move(line.moves[k])}. It looks good, but it is a mistake.", "plies": 1})
    if rest:
        beats.append({"text": "Watch: " + ", ".join(rest) + ".", "plies": len(rest)})
    beats.append({"text": line.idea.split(". ")[-1].rstrip(".") + ".", "plies": 0})
    if params.get("cta") == "subscribe":
        beats.append({"text": "Subscribe for a new trap every day.", "plies": 0})
    return {
        "title": f"{line.name}: the trap your opponent won't see",
        "screen_title": line.name,
        "beats": beats,
        "description": f"{line.idea}\n\nLine: {line.numbered()}",
        "tags": ["chess", "chess traps", "chess openings", line.name.lower(), "shorts"],
        "pinned_comment": "Have you ever fallen for this one?",
    }


def generate_script(line: Line, facts: dict, params: dict, cfg: dict, notes: list[str] | None = None) -> dict:
    provider = cfg.get("providers", {}).get("script", "claude")
    if provider == "template":
        return generate_with_template(line, facts, params)
    return generate_with_claude(line, facts, params, cfg, notes or [])
