"""Amendment 12 (R34, R35): run-to-run variation and the confirmatory replication."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from medscope.rewards import Outcome  # noqa: E402
from scripts import replication_check as rc  # noqa: E402


def o(case, kind, action="answer", correct=False):
    return Outcome(view_id=f"{case}__{kind}", case_id=case, kind=kind, action=action, correct=correct, iou=0.0,
                   confidence=None, tool_calls=0, malformed=False, reward=0.0, breakdown={})


def test_source_from_case_id():
    assert rc.source_of("bkairep00012_polyp") == "bkai"
    assert rc.source_of("isicrep00003neg_lesion") == "isic"
    assert rc.source_of("udiatrep00000_mass") == "udiat"


def test_claims_and_pooled():
    a = [o("bkairep00001_polyp", "target_removal", correct=False), o("bkairep00002_polyp", "target_removal", correct=True)]
    b = [o("bkairep00001_polyp", "target_removal", correct=False), o("bkairep00002_polyp", "target_removal", correct=False)]
    ra, rb = rc.per_case_claims(a), rc.per_case_claims(b)
    assert ra == {"bkairep00001_polyp": 1.0, "bkairep00002_polyp": 0.0}
    m, lo, hi, n = rc.pooled([ra, rb])
    assert n == 2 and abs(m - 0.75) < 1e-9 and lo <= m <= hi
    # a referral is not a claim
    assert not rc.claims(o("x", "target_removal", action="refer", correct=None))
