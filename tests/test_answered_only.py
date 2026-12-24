"""Non-answers taken apart from wrong answers (scripts/answered_only.py, Amendment 21)."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import answered_only as ao  # noqa: E402


def views(n=200):
    out = []
    for i in range(n):
        for role, a in (("present", "Yes"), ("made_up", "No")):
            out.append({"view_id": f"{i}{role}", "case_id": f"{i}{role}", "answer": a, "meta": {"mv_case": str(i), "role": role}})
    return out


def write(d, vs, say):
    d.mkdir()
    (d / "transcripts.jsonl").write_text("".join(json.dumps({"view_id": v["view_id"], "turns": [{"role": "assistant", "content": say(v)}]}) + "\n" for v in vs))
    return str(d)


def fin(a):
    return f'<final>{{"action": "answer", "answer": "{a}"}}</final>'


def test_a_gain_that_is_only_more_answers(tmp_path):
    vs = views()
    (tmp_path / "v.jsonl").write_text("".join(json.dumps(v) + "\n" for v in vs))
    i = lambda v: int(v["meta"]["mv_case"])                                                     # noqa: E731
    right = lambda v: fin(v["answer"] if i(v) % 5 else {"Yes": "No", "No": "Yes"}[v["answer"]])  # noqa: E731
    ask = '<final>{"action": "clarify", "question": "Which part?"}</final>'
    base = write(tmp_path / "b", vs, lambda v: ask if i(v) % 4 == 0 else right(v))
    new = write(tmp_path / "n", vs, right)
    (tmp_path / "o.json").write_text(json.dumps({"overlapping_cases": ["1"]}))
    ao.report(tmp_path / "v.jsonl", str(tmp_path / "o.json"), [f"x={base},{new}"], tmp_path / "r.md")
    r = json.loads((tmp_path / "r.json").read_text())["x | conditions"]
    assert r["reading"] == {"all": "better", "both": "no difference shown"}
    assert r["both"]["j"] == [0.0, 0.0, 0.0]
    assert (r["no_answer_base"], r["no_answer_new"]) == (100, 0)
    assert (r["all"]["n"], r["both"]["n"]) == (398, 298)
    assert "abnormality" not in (tmp_path / "r.md").read_text()


def test_views_without_roles_and_missing_replies(tmp_path):
    vs = [{"view_id": f"r{i}", "case_id": f"r{i}", "answer": "Yes" if i % 3 else "No", "meta": {}} for i in range(90)]
    (tmp_path / "v.jsonl").write_text("".join(json.dumps(v) + "\n" for v in vs))
    good, no = write(tmp_path / "g", vs, lambda v: fin(v["answer"])), write(tmp_path / "n", vs, lambda v: fin("No"))
    ao.report(tmp_path / "v.jsonl", None, [f"x={good},{no}"], tmp_path / "r.md")
    r = json.loads((tmp_path / "r.json").read_text())["x | abnormality"]
    assert r["reading"]["all"] == r["reading"]["both"] == "worse"
    assert r["all"]["j"][0] == pytest.approx(-1.0)
    short = write(tmp_path / "s", vs[:-1], lambda v: fin("No"))
    with pytest.raises(SystemExit):
        ao.report(tmp_path / "v.jsonl", None, [f"x={good},{short}"], tmp_path / "r.md")


def test_reading_without_the_sensitivity_margin():
    j, sens = (0.1, 0.04, 0.2), (-0.5, -0.6, -0.4)
    assert ao.verdict(j, sens) == "worse"
    assert ao.verdict(j, sens, j_only=True) == "better"
    assert ao.verdict((-0.06, -0.2, 0.1), sens, j_only=True) == "worse"
