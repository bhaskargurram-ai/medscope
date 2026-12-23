"""R42 helpers (scripts/reader_reference.py): agreement and rank correlation on small hand-checked cases."""

import math

import numpy as np

from scripts.reader_reference import kappa, ranks, reports, spearman


def test_kappa_hand_checked():
    a = [1, 1, 1, 0, 0, 0, 1, 0]
    assert kappa(a, a) == 1.0
    b = [1, 1, 0, 0, 0, 1, 1, 0]            # 6 of 8 agree, both half yes: (0.75 - 0.5) / 0.5
    assert math.isclose(kappa(a, b), 0.5)
    assert math.isnan(kappa([1, 1], [1, 1]))  # no variation: undefined


def test_kappa_ignores_missing():
    assert math.isclose(kappa([1, 0, np.nan, 1, 0], [1, 0, 1, 0, 1]), kappa([1, 0, 1, 0], [1, 0, 0, 1]))


def test_ranks_average_ties():
    assert ranks([0, 0.5, 0.5, 1]).tolist() == [1.0, 2.5, 2.5, 4.0]


def test_spearman():
    assert math.isclose(spearman([0, 0.5, 1], [0.1, 0.4, 0.9]), 1.0)
    assert math.isclose(spearman([0, 0.5, 1], [0.9, 0.4, 0.1]), -1.0)
    assert math.isnan(spearman([1, 1, 1], [0, 1, 2]))


def test_reports_by_kind():
    yes_on_erased = {"action": "answer", "correct": False}
    no_on_erased = {"action": "answer", "correct": True}
    refer = {"action": "refer", "correct": False}
    assert reports(yes_on_erased, "target_removal") == 1.0 and reports(no_on_erased, "target_removal") == 0.0
    assert reports(no_on_erased, "original") == 1.0 and reports(yes_on_erased, "random_removal") == 0.0
    assert reports(refer, "target_removal") == 0.0 and reports(refer, "original") == 0.0
