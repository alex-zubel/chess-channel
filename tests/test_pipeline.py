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
