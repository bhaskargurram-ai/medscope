"""Amendment 11 (R33): answers by type."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import answer_breakdown as ab  # noqa: E402


def row(kind, action, correct=None, claims_absent=None):
    return {"kind": kind, "action": action, "correct": correct, "claims_absent": claims_absent}


def test_four_categories():
    assert ab.category(row("target_removal", "answer", False, False)) == "present"
    assert ab.category(row("target_removal", "answer", True, True)) == "absent"
    assert ab.category(row("original", "refer")) == "refer"
    assert ab.category(row("original", "clarify")) == "request"
    # a reported finding that does not match the reference answer is still "present"
    assert ab.category(row("original", "answer", False, False)) == "present"


def test_rows_without_the_stored_flag():
    assert ab.category(row("original", "answer", True)) == "present"
    assert ab.category(row("original", "answer", False)) == "absent"
    assert ab.category(row("natural_negative", "answer", True)) == "absent"
    assert ab.category(row("natural_negative", "answer", False)) == "present"


def test_breakdown_counts():
    rows = [row("target_removal", "answer", False, False), row("target_removal", "answer", True, True),
            row("target_removal", "refer"), row("natural_negative", "clarify")]
    b = ab.breakdown(rows)
    assert b["target_removal"] == {"present": 1, "absent": 1, "refer": 1, "request": 0}
    assert b["natural_negative"]["request"] == 1
