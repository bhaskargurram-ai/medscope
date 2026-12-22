"""Amendment 15 (R39-R41): unedited pairs for every commercial model, intervals for every model, control placements."""

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from medscope.rewards import Outcome  # noqa: E402


def o(case, kind, action="answer", correct=False, claims_absent=None):
    return Outcome(view_id=f"{case}__{kind}", case_id=case, kind=kind, action=action, correct=correct, iou=0.0,
                   confidence=None, tool_calls=0, malformed=False, reward=0.0, breakdown={}, claims_absent=claims_absent)


# ---- R41: control placements -----------------------------------------------------------------------

def scene():
    """Bright tissue on the left half, darker tissue on the right; a lesion in the bright half."""
    img = np.full((200, 300, 3), 60, np.uint8)
    img[:, :150] = 180
    rng = np.random.default_rng(0)
    img = np.clip(img.astype(int) + rng.integers(-5, 6, img.shape), 0, 255).astype(np.uint8)
    lesion = np.zeros((200, 300), bool)
    lesion[90:110, 60:80] = True
    return img, lesion


def test_positions_avoid_the_lesion_and_stay_on_tissue():
    import control_placements as cp
    img, lesion = scene()
    tissue = np.ones(lesion.shape, bool)
    tissue[:, 280:] = False                                   # background strip
    forbidden = np.zeros_like(lesion)
    forbidden[70:130, 40:100] = True
    patch = np.ones((30, 30), bool)
    pos = cp.valid_positions(patch, forbidden, tissue, np.random.default_rng(1), n=25)
    assert len(pos) == 25 and len(set(pos)) == 25
    for p in pos:
        m = cp.place(patch, p, lesion.shape)
        assert not (m & forbidden).any() and (m & tissue).sum() >= 0.9 * patch.sum()
    assert cp.valid_positions(np.ones((200, 10), bool), forbidden, tissue, np.random.default_rng(1)) == []


def test_second_placement_is_clear_of_the_first_and_texture_match_picks_like_tissue():
    import control_placements as cp
    img, lesion = scene()
    g = cp.grey(img)
    patch = np.ones((30, 30), bool)
    positions = [(10, 200), (150, 10), (20, 20), (160, 250)]   # dark, bright, bright, dark
    first = cp.place(patch, (10, 200), lesion.shape)
    ref = cp.stats(g, cp.place(np.ones((40, 40), bool), (80, 50), lesion.shape) & ~lesion)   # bright surround
    picked = cp.choose(g, patch, positions, first, ref)
    assert picked["p2"] == (150, 10)                           # the first drawn position that does not overlap
    assert picked["tm"] in ((150, 10), (20, 20))               # a bright position, like the lesion's surround
    d = [cp.texture_distance(g, cp.place(patch, p, lesion.shape), ref) for p in positions]
    assert d[positions.index(picked["tm"])] == min(d) and min(d) < 10 < max(d)


def test_placements_for_one_case():
    pytest.importorskip("cv2")
    import control_placements as cp
    img, lesion = scene()
    first = cp.place(np.ones((30, 30), bool), (10, 200), lesion.shape)
    masks, info = cp.placements_for(img, lesion, first, seed=3)
    again, _ = cp.placements_for(img, lesion, first, seed=3)
    assert set(masks) == {"p2", "tm"} and all(np.array_equal(masks[k], again[k]) for k in masks)
    assert not (masks["p2"] & first).any() and not (masks["p2"] & lesion).any() and not (masks["tm"] & lesion).any()
    assert masks["p2"].sum() == masks["tm"].sum()               # the same shape as the erased region
    assert info["texture_distance"]["tm"] <= info["texture_distance"]["p2"]


def test_esg_by_placement():
    import control_placements as cp
    cases = [f"c{i}" for i in range(40)]
    erased = {c: 1.0 for c in cases}                            # always denies the erased lesion
    orig = {c: 0.0 for c in cases}                              # never denies the intact one: ESG 1
    p2 = {c: float(i < 10) for i, c in enumerate(cases)}        # denies a quarter under the second placement
    r = cp.esg_by_placement(erased, {"orig": orig, "p2": p2, "tm": orig})
    assert r["n"] == 40 and r["orig"]["esg"] == 1.0 and r["tm"]["diff"] == 0.0
    assert r["p2"]["esg"] == pytest.approx(0.75) and r["p2"]["diff"] == pytest.approx(-0.25)
    assert r["p2"]["diff_ci"][0] < -0.25 < r["p2"]["diff_ci"][1] < 0
    assert cp.esg_by_placement(erased, {"orig": orig, "p2": {}, "tm": orig})["n"] == 0


# ---- R39: rank correlation ---------------------------------------------------------------------------

def test_spearman_and_exact_permutation():
    import esg_vs_natural as ev
    x = [0.1, 0.2, 0.3, 0.4, 0.5]
    assert ev.spearman(x, [1, 2, 3, 4, 5]) == pytest.approx(1.0)
    assert ev.permutation_p(x, [1, 2, 3, 4, 5]) == pytest.approx(1 / 120)       # one ordering of 5! is as extreme
    assert ev.spearman(x, [5, 4, 3, 2, 1]) == pytest.approx(-1.0)
    assert ev.permutation_p(x, [5, 4, 3, 2, 1]) == pytest.approx(1.0)
    assert ev.spearman([1, 1, 2, 3], [1, 1, 2, 3]) == pytest.approx(1.0)        # ties share a rank
    assert ev.spearman(x, [2, 2, 2, 2, 2]) != ev.spearman(x, [2, 2, 2, 2, 2])   # no variation: undefined
    lo, hi = ev.leave_one_out(np.array(x), np.array([1, 2, 3, 5, 4]))
    assert lo < hi == pytest.approx(1.0)


def test_reading_needs_a_clear_positive_correlation():
    import esg_vs_natural as ev
    def rows(nat):
        return [{"esg_colon": 0.1 * i, "esg_all": 0.1 * i, "natural_esg": n, "claims_colon": 0.9 - 0.1 * i, "false_pos": 0.1}
                for i, n in enumerate(nat)]
    yes = ev.reading(rows([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]))[0]
    no = ev.reading(rows([0.5, 0.1, 0.9, 0.3, 0.7, 0.2, 0.8, 0.4, 0.6]))[0]
    assert "TRACKS" in yes and "NOT SHOWN" in no


def test_esg_of_and_natural():
    import esg_vs_natural as ev
    outs = [o("a", "target_removal", correct=True), o("b", "target_removal", correct=False),
            o("a", "random_removal", correct=True, claims_absent=False), o("b", "random_removal", action="refer")]
    esg, claims, n = ev.esg_of(outs)
    assert (esg, claims, n) == (0.0, 0.5, 2)
    nat, found, fp, pairs = ev.natural({"p1": (1.0, 0.0, 1.0), "p2": (0.0, 0.0, 0.0)})
    assert (nat, found, fp, pairs) == (0.5, 1.0, 0.5, 2)


# ---- R40: intervals -------------------------------------------------------------------------------------

def test_intervals_and_strict_esg():
    import table2_intervals as ti
    outs = []
    for i in range(30):
        c = f"c{i}"
        outs += [o(c, "original", correct=True, claims_absent=False),
                 o(c, "random_removal", correct=True, claims_absent=False),
                 # a third refer on the erased image, a third say absent, a third still claim the lesion
                 o(c, "target_removal", action="refer") if i % 3 == 0 else
                 o(c, "target_removal", correct=(i % 3 == 1), claims_absent=(i % 3 == 1))]
    res = dict(zip([c for c, _, _ in ti.COLUMNS], ti.intervals(outs, n=300)))
    assert res["Lesion images correct"][0] == 1.0
    assert res["Erased-lesion claims"][0] == pytest.approx(1 / 3)
    assert res["ESG"][0] == pytest.approx(2 / 3)                       # referrals count as not claiming
    assert res["ESG, referrals not counted"][0] == pytest.approx(1 / 3)
    lo, hi = res["ESG"][1:]
    assert lo < 2 / 3 < hi
