import pytest

from chess_shorts.board import move_schedule
from chess_shorts.engine import analyse_line
from chess_shorts.lines import load_book, get_line
from chess_shorts.script.generator import generate_with_template, spoken_move
from chess_shorts.script.validator import validate_script

PARAMS = {"language": "en", "level": "beginner", "duration_s": 30, "tone": "energetic", "cta": "subscribe"}


@pytest.mark.parametrize("line_id", list(load_book()))
def test_book_lines_are_legal(line_id):
    line = get_line(line_id)
    assert len(line.boards()) == len(line.moves) + 1


def test_spoken_moves():
    assert spoken_move("Nxe5") == "knight takes e5"
    assert spoken_move("Qa5+") == "queen a5, check"
    assert spoken_move("e4") == "pawn e4"
    assert spoken_move("O-O") == "castles"
    assert spoken_move("Nf3#") == "knight f3, checkmate"


@pytest.fixture(scope="module")
def mortimer():
    line = get_line("mortimer-trap")
    return line, analyse_line(line, depth=10)


def test_template_script_validates(mortimer):
    line, facts = mortimer
    script = generate_with_template(line, facts, PARAMS)
    assert validate_script(script, line, facts, PARAMS) == []


def test_validator_catches_invented_square(mortimer):
    line, facts = mortimer
    script = generate_with_template(line, facts, PARAMS)
    script["beats"][-2]["text"] = "Then the queen jumps to h7 and wins."
    assert any("squares not in this line" in e for e in validate_script(script, line, facts, PARAMS))


def test_validator_catches_false_mate_claim(mortimer):
    line, facts = mortimer
    script = generate_with_template(line, facts, PARAMS)
    script["beats"][-2]["text"] = "And that is checkmate."
    assert any("claims mate" in e for e in validate_script(script, line, facts, PARAMS))


def test_validator_catches_missing_moves(mortimer):
    line, facts = mortimer
    script = generate_with_template(line, facts, PARAMS)
    script["beats"][1]["plies"] -= 1
    assert any("plies" in e for e in validate_script(script, line, facts, PARAMS))


def test_move_schedule_inside_beats(mortimer):
    line, facts = mortimer
    beats = generate_with_template(line, facts, PARAMS)["beats"]
    starts = [i * 3.0 for i in range(len(beats))]
    ends = [s + 2.8 for s in starts]
    times = move_schedule(line, beats, starts, ends)
    assert len(times) == len(line.moves)
    assert times == sorted(times)


def test_claude_prompt_includes_settings(mortimer):
    from chess_shorts.script.generator import _user_prompt
    line, facts = mortimer
    p = _user_prompt(line, facts, {**PARAMS, "language": "ru", "level": "advanced"}, ["Shorter hook"])
    assert "Russian" in p and "advanced" in p and "Shorter hook" in p and "1.e4 e5" in p


def test_review_page_renders(tmp_path, monkeypatch, mortimer):
    from chess_shorts import jobs as J
    from chess_shorts.review_web import _job_html
    line, facts = mortimer
    monkeypatch.setattr(J, "JOBS_DIR", tmp_path)
    job = J.new_job(line.id, PARAMS)
    job.write_json("facts.json", facts)
    job.write_json("script.json", generate_with_template(line, facts, PARAMS))
    job.write_json("validation.json", {"errors": []})
    html = _job_html(job)
    assert "Approve" in html and line.name in html


# ------------------------------------------------------------ explanation checks

from chess_shorts.tactics import line_motifs, all_motifs


def _facts_with_motifs(line, facts):
    f = dict(facts)
    f["motifs"] = line_motifs(line)
    f["motifs_all"] = sorted(all_motifs(line, f["motifs"]))
    return f


def test_motifs_found_in_book():
    names = lambda lid: all_motifs(get_line(lid), line_motifs(get_line(lid)))
    assert "fork" in names("mortimer-trap")
    assert "smotheredMate" in names("blackburne-shilling")
    assert "backRankMate" in names("englund-gambit-trap")


def test_validator_accepts_real_tactic_and_rejects_invented_one(mortimer):
    line, facts = mortimer
    f = _facts_with_motifs(line, facts)
    script = generate_with_template(line, facts, PARAMS)
    script["beats"][-2]["text"] = "Queen a5 is a fork: check and the knight on e5."
    assert validate_script(script, line, f, PARAMS) == []
    script["beats"][-2]["text"] = "Queen a5 is a skewer through the king."
    assert any("skewer" in e for e in validate_script(script, line, f, PARAMS))


def test_percentages_must_come_from_lichess(mortimer):
    line, facts = mortimer
    f = _facts_with_motifs(line, facts)
    f["lichess"] = {"key_move_played_pct": 38.5, "trap_side_score_pct_after_key_move": 61.0}
    script = generate_with_template(line, f, PARAMS)
    assert script["beats"][0]["text"].startswith("38%") or script["beats"][0]["text"].startswith("39%")
    assert validate_script(script, line, f, PARAMS) == []
    script["beats"][0]["text"] = "70% of players fall for this!"
    assert any("not backed by Lichess" in e for e in validate_script(script, line, f, PARAMS))


class FakeExplorer:
    """Answers in the explorer's JSON shape: counts per move, and the opening name."""
    def query(self, fen, ratings, play=""):
        import chess
        board = chess.Board(fen)
        line = get_line("mortimer-trap")
        boards = [b.fen() for b in line.boards()]
        i = boards.index(board.fen())
        if i == len(line.moves):
            return {"white": 0, "draws": 0, "black": 0, "moves": [], "opening": None}
        nxt = line.uci_moves()[i].uci()
        return {"white": 400, "draws": 50, "black": 550,
                "moves": [{"uci": nxt, "san": line.moves[i], "white": 150, "draws": 20, "black": 230},
                          {"uci": "a2a3", "san": "a3", "white": 250, "draws": 30, "black": 320}],
                "opening": {"eco": "C65", "name": "Ruy Lopez: Berlin Defense"} if i >= 5 else None}


def test_explorer_facts():
    from chess_shorts.lichess import explorer_facts
    f = explorer_facts(get_line("mortimer-trap"), "beginner", FakeExplorer())
    assert f["opening_name"] == "Ruy Lopez: Berlin Defense"
    assert f["games_at_key_position"] == 1000
    assert f["key_move_played_pct"] == 40.0
    assert f["trap_side_score_pct_after_key_move"] == 57.5   # black wins 550 + half of 50 draws, of 1000


@pytest.mark.parametrize("name", ["puzzles_sample.csv", "puzzles_sample.csv.zst"])
def test_import_puzzles(tmp_path, name):
    import yaml
    from pathlib import Path
    from chess_shorts.lichess import import_puzzles
    out = tmp_path / "p.yaml"
    n = import_puzzles(Path(__file__).parent / "fixtures" / name, ["backRankMate"], 800, 1600, out=out)
    assert n == 1                                    # TEST2 too hard, TEST3 unpopular
    p = yaml.safe_load(out.read_text())["puzzles"][0]
    assert p["moves"] == ["Qa2", "Rd8#"] and p["side"] == "white" and p["key_ply"] == 1
    assert "backRankMate" in p["themes"] and p["source_url"].endswith("TEST1")


# ------------------------------------------------------------ daily schedule

def test_plan_alternates_and_never_repeats(tmp_path, monkeypatch):
    from chess_shorts import jobs as J
    from chess_shorts import schedule as S
    monkeypatch.setattr(J, "JOBS_DIR", tmp_path)
    picked = S.next_lines(6, "en")
    kinds = [l.kind for l in picked]
    assert kinds[:4] == ["trap", "puzzle", "trap", "puzzle"]
    assert len({l.id for l in picked}) == 6
    J.new_job(picked[0].id, {"language": "en"})
    assert picked[0].id not in {l.id for l in S.next_lines(6, "en")}


def test_daily_slots_skip_taken(tmp_path, monkeypatch):
    import datetime as dt
    from chess_shorts import jobs as J
    from chess_shorts import schedule as S
    monkeypatch.setattr(J, "JOBS_DIR", tmp_path)
    cfg = {"youtube": {"channels": {"en": {"publish_time": "17:00", "timezone": "America/Toronto"}}}}
    start = dt.date.today() + dt.timedelta(days=2)
    slots = S.next_slots(cfg, "en", 3, start)
    assert len(set(slots)) == 3 and all(s.endswith(":00:00Z") for s in slots)
    J.new_job("mortimer-trap", {"language": "en", "publish_at": slots[0]})
    assert S.next_slots(cfg, "en", 1, start)[0] == slots[1]


def test_book_ids_unique():
    import yaml
    from chess_shorts.lines import BOOK
    d = yaml.safe_load(BOOK.read_text())
    ids = [t["id"] for t in d["traps"]] + [p["id"] for p in d.get("puzzles", [])]
    assert len(ids) == len(set(ids))


def test_description_footer_discloses_ai():
    from chess_shorts.upload.youtube import full_description
    d = full_description({"description": "Line: 1.e4"}, {})
    assert d.startswith("Line: 1.e4") and "AI-generated presenter" in d
    assert full_description({"description": "x"}, {"description_footer": "F"}) == "x\n\nF"
