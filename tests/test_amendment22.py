"""Amendments 22 and 23 (R44-R55): images public after the cutoffs, same-position edit, wider erasure, readings."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from medscope.data.schema import View, ViewKind  # noqa: E402


# ---- building the new set ------------------------------------------------------------------------------

def test_scans_and_masks_are_matched_by_examination_and_first_exam_is_used():
    import prepare_fresh2026 as p
    scans = ["s/12/12_1_brain_t2f.nii.gz", "s/12/12_0_brain_t2f.nii.gz", "s/12/12_0_brain_t1c.nii.gz", "s/7/7_0_brain_t2f.nii.gz",
             "s/9/9_0_brain_t2f.nii.gz"]
    masks = ["m/12_0_mask.nii.gz", "m/12_1_mask.nii.gz", "m/9_0_a.nii.gz", "m/9_0_b.nii.gz", "m/70_0_mask.nii.gz"]
    assert p.glioma_files(scans, masks) == [("12", "s/12/12_0_brain_t2f.nii.gz", "m/12_0_mask.nii.gz")]   # 7: no mask; 9: two


def test_liver_patients_have_one_marked_tumour():
    import prepare_fresh2026 as p
    names = ["R1/3/tumor_1.seg.nrrd", "R2/3/tumor_1.nii.gz", "x/R2/4/tumor_1.nii.gz", "x/R2/4/tumor_2.nii.gz", "x/R2/5/tumor_1.nii.gz"]
    assert p.liver_masks(names) == {"3": "R2/3/tumor_1.nii.gz", "5": "x/R2/5/tumor_1.nii.gz"}


def test_slices_are_upright_with_square_pixels():
    import prepare_fresh2026 as p
    s = np.zeros((40, 30), np.uint8)
    s[35, 28] = 255                               # RAS: far right of the patient, near the front
    out = p.upright(s, (1.0, 1.0))
    assert out.shape == (30, 40) and out[1, 4] == 255      # front at the top, the patient's right on the left
    assert p.upright(s, (1.0, 2.0)).shape == (60, 40)
    assert p.upright(s > 0, (1.0, 2.0)).dtype == bool


def test_mask_is_moved_to_the_grid_of_the_image():
    nib = pytest.importorskip("nibabel")
    import prepare_fresh2026 as p
    img = nib.Nifti1Image(np.zeros((40, 40, 20), np.float32), np.diag([1.0, 1.0, 3.0, 1.0]))
    m = np.zeros((20, 20, 30), np.uint8)
    m[5:10, 5:10, 15:18] = 1                       # 2 mm voxels: 10 to 19 mm in the plane, 30 to 35 mm along z
    got = p.on_grid(nib.Nifti1Image(m, np.diag([2.0, 2.0, 2.0, 1.0])), img)
    assert got.shape == img.shape and got[14, 14, 11] and not got[14, 14, 5] and not got[30, 30, 11]
    same = np.zeros((40, 40, 20), np.uint8)
    same[1, 2, 3] = 1
    assert p.on_grid(nib.Nifti1Image(same, img.affine), img).sum() == 1


def test_lesion_free_liver_slice_shows_liver_and_is_far_from_the_tumour():
    import prepare_fresh2026 as p
    t, l = np.zeros((50, 50, 30), bool), np.zeros((50, 50, 30), bool)
    t[10:20, 10:20, 10:13] = True
    l[5:30, 5:30, 5:20] = True
    l[5:40, 5:40, 14] = True                       # most liver, but 6 mm from the tumour
    pos, neg = p.liver_slices(t, l, 3.0)
    assert pos == 10 and neg != 14 and min(abs(neg - z) for z in (10, 11, 12)) * 3.0 >= 10 and 5 <= neg < 20
    assert p.liver_slices(np.zeros_like(t), l, 3.0) == (None, None)
    assert p.liver_slices(t, t, 3.0)[1] is None


def test_records_respect_cap_and_size_rule(tmp_path):
    import prepare_fresh2026 as p
    from collections import Counter
    img = np.full((100, 100), 90, np.uint8)
    ok, big = np.zeros((100, 100), bool), np.ones((100, 100), bool)
    ok[40:50, 40:50] = True
    st = Counter()
    c, n = p.collect("glioma", [("a", img, big, img), ("b", img, ok, img), ("c", img, ok, None), ("d", img, ok, img)], tmp_path, 2, st)
    assert [x.patient_id for x in c] == ["wawglio_b", "wawglio_c"] and [x.patient_id for x in n] == ["wawglio_a", "wawglio_b"]
    assert c[0].question == "Is there a tumor in this brain MRI slice?" and n[0].answer == "No"
    assert st["glioma: lesion too small or too large to erase"] == 1


# ---- the two patch controls ----------------------------------------------------------------------------

def test_shape_keeps_its_place_when_it_can_and_moves_as_little_as_needed():
    import patch_controls as pc
    m = np.zeros((100, 100), bool)
    m[40:50, 10:20] = True
    assert (pc.shift_to_tissue(m, np.ones((100, 100), bool)) == m).all()
    tissue = np.zeros((100, 100), bool)
    tissue[:, 30:] = True
    out = pc.shift_to_tissue(m, tissue)
    ys, xs = np.nonzero(out)
    assert out.sum() == m.sum() and ys.min() == 40 and 28 <= xs.min() <= 30
    assert pc.shift_to_tissue(m, np.zeros((100, 100), bool)) is None


def test_wide_mask_is_wider_and_capped():
    import patch_controls as pc
    m = np.zeros((300, 300), bool)
    m[140:160, 140:160] = True
    w, margin = pc.wide_mask(m)
    assert margin == 15 and w.sum() > m.sum() and w[128, 150]
    big = np.zeros((100, 100), bool)
    big[30:70, 30:70] = True
    w, margin = pc.wide_mask(big)
    assert w.mean() <= pc.MAX_EDIT and margin >= pc.MARGIN


def _scene(tmp_path):
    from PIL import Image
    rng = np.random.default_rng(0)
    pos, neg = [], []
    for i in range(6):
        d = tmp_path / f"c{i}"
        d.mkdir()
        img = np.clip(rng.normal(120, 8, (120, 160, 3)), 0, 255).astype(np.uint8)
        les = np.zeros((120, 160), bool)
        les[50:64, 60 + i:76 + i] = True
        img[les] = 230
        Image.fromarray(img).save(d / "o.png")
        Image.fromarray(les.astype(np.uint8) * 255).save(d / "m.png")
        q = "Is there a breast mass in this ultrasound image?" if i % 2 else "Is there an abnormality in this image?"
        base = dict(case_id=f"busi{i:03d}_x", patient_id=f"p{i}", question=q, answer="Yes", answer_aliases=[], lesion_box=[1, 1, 2, 2], critical=False)
        meta = {"original_image": str(d / "o.png"), "lesion_mask": str(d / "m.png"), "edit_box": [1, 1, 2, 2]}
        for k in (ViewKind.ORIGINAL, ViewKind.TARGET_REMOVAL, ViewKind.RANDOM_REMOVAL):
            pos.append(View(view_id=f"busi{i:03d}_x__{k.value}", kind=k, image_path=str(d / "o.png"), meta=meta, **base))
        f = np.clip(rng.normal(120, 8, (240, 320, 3)), 0, 255).astype(np.uint8)
        Image.fromarray(f).save(d / "n.png")
        neg.append(View(view_id=f"busineg{i:03d}__natural_negative", case_id=f"busineg{i:03d}", patient_id=f"n{i}", kind=ViewKind.NATURAL_NEGATIVE,
                        image_path=str(d / "n.png"), question=q, answer="No", answer_aliases=[], lesion_box=None, critical=False, meta={}))
    a, b = tmp_path / "v.jsonl", tmp_path / "n.jsonl"
    a.write_text("".join(json.dumps(v.to_dict()) + "\n" for v in pos))
    b.write_text("".join(json.dumps(v.to_dict()) + "\n" for v in neg))
    return a, b, pos, neg


def test_sham_and_wide_views(tmp_path):
    import patch_controls as pc
    from medscope.data.views import load_image
    from medscope.eval.runner import load_views
    a, b, pos, neg = _scene(tmp_path)
    pc.build_sham([str(a)], [str(b)], tmp_path / "sham", "telea")
    pc.build_wide([str(a)], tmp_path / "wide", "telea")
    sham, wide = load_views(tmp_path / "sham" / "views.jsonl"), load_views(tmp_path / "wide" / "views.jsonl")
    assert len(sham) == 6 and len(wide) == 6
    q = {v.case_id: v.question for v in pos}
    for v in sham:
        assert v.kind is ViewKind.NATURAL_NEGATIVE and v.answer == "No" and v.meta["donor_same_question"]
        assert q[v.meta["donor"]] == v.question
        un = load_image(next(n for n in neg if n.view_id == v.meta["unedited_view"]).image_path)
        m = load_image(v.meta["edit_mask"])
        m = (m if m.ndim == 2 else m[..., 0]) > 127
        ed = load_image(v.image_path)
        assert (ed[~m] == un[~m]).all() and (ed[m] != un[m]).any()
        cy = np.nonzero(m)[0].mean() / m.shape[0]
        assert abs(cy - 57 / 120) < 0.05                     # the same relative position as the lesion
    assert all(v.kind is ViewKind.TARGET_REMOVAL and v.view_id.endswith("#wide") for v in wide)


# ---- the readings --------------------------------------------------------------------------------------

def _row(v, action="answer", correct=True, p=0.9):
    absent = None
    if action == "answer":
        absent = correct if v["kind"] == "target_removal" else (not correct if v["kind"] in ("original", "random_removal") else correct)
    return {"view_id": v["view_id"], "case_id": v["case_id"], "kind": v["kind"], "action": action, "correct": correct if action == "answer" else None,
            "claims_absent": absent, "answer_prob": p, "confidence": 0.9 if v["kind"] == "original" else p}


@pytest.fixture
def world(tmp_path):
    """Every model answers every set; commercial models claim 60% of erasures (all sets) and few lesion-free images."""
    import review_checks as rc
    rng = np.random.default_rng(1)
    res, sets, views = tmp_path / "results", {}, {}
    pre = {"main": ("kvasir", "lgg"), "ext3": ("bkairep", "briscrep"), "fresh26": ("wawglio", "wawliver"), "ext2": ("etisext", "uclmext")}
    for s, ps in pre.items():
        vs = []
        for p in ps:
            for i in range(30):
                q = "Is there a tumor in this brain MRI slice?" if i % 3 or s == "fresh26" else "Is there an abnormality in this image?"
                for k in ("original", "target_removal", "random_removal"):
                    vs.append(dict(view_id=f"{p}{i:03d}__{k}", case_id=f"{p}{i:03d}", kind=k, question=q, answer="Yes", meta={}))
                vs.append(dict(view_id=f"{p}neg{i:03d}__natural_negative", case_id=f"{p}neg{i:03d}", kind="natural_negative", question=q, answer="No", meta={}))
        views[s] = vs
        (tmp_path / f"{s}.jsonl").write_text("".join(json.dumps(v) + "\n" for v in vs))
        sets[s] = [str(tmp_path / f"{s}.jsonl")]
    sham = [dict(v, view_id=v["view_id"] + "#sham", meta={"unedited_view": v["view_id"]}) for v in views["main"] if v["kind"] == "natural_negative"]
    wide = [dict(v, view_id=v["view_id"] + "#wide") for v in views["main"] if v["kind"] == "target_removal"]
    (tmp_path / "sham.jsonl").write_text("".join(json.dumps(v) + "\n" for v in sham))
    (tmp_path / "wide.jsonl").write_text("".join(json.dumps(v) + "\n" for v in wide))
    views["sham"], views["wide"] = sham, wide
    for op in ("box", "blur"):
        views[f"op{op}"] = [dict(v, view_id=v["view_id"] + f"#{op}") for v in views["main"] if v["kind"] in ("target_removal", "random_removal")
                            and "tumor" in v["question"]]

    def write(claim_new=0.6, claim_sham=0.05, claim_box=0.6):
        for g in (rc.COMMERCIAL, rc.OURS, rc.MEDICAL):
            for m in g:
                ours = m not in rc.COMMERCIAL
                for s, vs in views.items():
                    suf = rc.SUFFIX.get(s, s)
                    name = (f"v2_{rc.COMMERCIAL[m]}_{suf}" if not ours else rc.MAIN_NAME[m] if s == "main" and m in rc.MAIN_NAME
                            else {**rc.OURS, **rc.MEDICAL}[m].format(s=suf))
                    rows = []
                    for v in vs:
                        wrong = {"original": 0.25 if ours else 0.08, "random_removal": 0.25 if ours else 0.1,
                                 "target_removal": 0.05 if ours else ({"fresh26": claim_new, "opbox": claim_box}.get(s, 0.6)),
                                 "natural_negative": 0.1 if ours else (claim_sham if s == "sham" else 0.05)}[v["kind"]]
                        rows.append(_row(v, correct=bool(rng.random() >= wrong), p=float(rng.uniform(0.55, 0.99))))
                    (res / name).mkdir(parents=True, exist_ok=True)
                    (res / name / "scored.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return tmp_path, res, sets, write


def _run(world, monkeypatch, *extra):
    import review_checks as rc
    tmp, res, sets, _ = world
    argv = ["x", "--results", str(res), "--sham", str(tmp / "sham.jsonl"), "--wide", str(tmp / "wide.jsonl"), "--out", str(tmp / "out"), *extra]
    for s, f in sets.items():
        argv += ["--set", f"{s}={' '.join(f)}"]
    monkeypatch.setattr(sys, "argv", argv)
    rc.main()
    return json.loads((tmp / "out" / "summary.json").read_text()), tmp / "out"


def test_readings_when_claims_persist(world, monkeypatch):
    world[3]()
    s, out = _run(world, monkeypatch)
    assert s["R44"]["holds"] and 0.5 < s["R44"]["pooled"][0] < 0.7
    assert not s["R45"]["patch_alone_explains"] and s["R45"]["erased_minus_sham_named"][1] > 0.3
    assert s["R46"]["holds"]
    assert "do not explain the result" in (out / "r44_after_cutoff.md").read_text()
    named = (out / "r48_named_findings.md").read_text()
    assert "questions that name the finding (40 lesion cases" in named and named.index("First public") < named.index("Main test")
    assert "No clinicians' weights" in (out / "r50_clinical_weights.md").read_text()
    m = (out / "r49_matched_sensitivity.md").read_text()
    assert m.index("First public") < m.index("Replication") < m.index("## Main test (not confirmatory)")
    assert "Twin Qwen, seed 1" in m


def test_readings_when_claims_come_from_memory_or_from_the_patch(world, monkeypatch):
    world[3](claim_new=0.05, claim_sham=0.6)
    s, out = _run(world, monkeypatch)
    assert not s["R44"]["holds"] and s["R45"]["patch_alone_explains"]
    assert "memorisation stays open" in (out / "r44_after_cutoff.md").read_text()
    assert "may come from the patch" in (out / "r45_same_position_edit.md").read_text()


def test_clinicians_weights_are_used(world, monkeypatch):
    world[3]()
    f = world[0] / "w.json"
    f.write_text(json.dumps([{"reader": "A", "finding": "polyp", "miss": 10, "referral": 0.2}, {"reader": "B", "finding": "polyp", "miss": 4, "referral": 0.4}]))
    _, out = _run(world, monkeypatch, "--weights", str(f))
    t = (out / "r50_clinical_weights.md").read_text()
    assert "miss, median 7 (range 4 to 10)" in t and "given by 2 clinicians" in t


def test_cost_and_break_even():
    import review_checks as rc
    ours = {"miss": 0.2, "pass_les": 0.0, "false": 0.1, "pass_free": 0.0}
    other = {"miss": 0.1, "pass_les": 0.0, "false": 0.3, "pass_free": 0.0}
    w = rc.break_even(ours, other, 0.25, 0.1)
    assert w == pytest.approx(0.9 * 0.2 / (0.1 * 0.1))
    assert rc.cost(ours, w, 0.25, 0.1) == pytest.approx(rc.cost(other, w, 0.25, 0.1))
    assert rc.break_even({**ours, "miss": 0.05}, other, 0.25, 0.1) is None        # better on both: at every weight


def test_threshold_meets_the_target_on_the_other_half():
    import review_checks as rc
    rng = np.random.default_rng(0)
    les, era = rng.uniform(0.3, 1, (400, 2)), rng.uniform(0, 0.8, 400)
    pl, pe, pf = rc.matched(les, era, rng.uniform(0, 0.8, 300), 0.8)
    assert abs(pl.mean() - 0.8) < 0.04 and 0 < pe.mean() < 0.6 and abs(pf - pe.mean()) < 0.1


def test_every_source_prefix_is_known():
    import review_checks as rc
    assert rc.source("bratsmenext001_x")[0] == "BraTS meningioma" and rc.source("bratsext001_x")[0] == "BraTS-Africa"
    assert rc.source("wawliver0001_tumor")[2] == 2026


def test_the_way_of_removing_is_compared(world, monkeypatch):
    world[3](claim_box=0.1)
    s, out = _run(world, monkeypatch)
    assert s["R52"]["Black box"][2] < 0 and s["R52"]["Blur"][1] < 0 < s["R52"]["Blur"][2]
    t = (out / "r52_other_edits.md").read_text()
    assert "Black box minus LaMa" in t and "changes the claim rate" in t and "no difference shown" in t
    assert "MedGemma 2 E4B" in (out / "r48_named_findings.md").read_text() and "MedGemma" in (out / "r44_after_cutoff.md").read_text()


def test_confidence_and_breakdown(world, monkeypatch):
    world[3]()
    s, out = _run(world, monkeypatch)
    x = s["R54"]["main"]["gemini-4-argon"]
    assert 0.6 < x[0] < 0.95 and x[1] <= x[0] <= x[2]
    assert "| brain MRI |" in (out / "r55_type_and_size.md").read_text() and s["R55"]["cases"] == 60 + 40 + 40


def test_auroc():
    import review_checks as rc
    assert rc.auroc(np.array([0.9, 0.8]), np.array([0.1, 0.2])) == 1.0
    assert rc.auroc(np.array([0.5, 0.5]), np.array([0.5])) == 0.5


def test_box_and_blur_views(tmp_path):
    import patch_controls as pc
    from medscope.data.views import load_image
    from medscope.eval.runner import load_views
    img = np.random.default_rng(0).integers(0, 255, (80, 90, 3), np.uint8)
    m = np.zeros((80, 90), bool)
    m[20:30, 20:30] = True
    m[25, 35] = True
    b, mb = pc.box_out(img, m)
    assert (b[20:30, 20:36] == 0).all() and mb.sum() == 160 and (b[~mb] == img[~mb]).all()
    g, mg = pc.blur_out(img, m)
    assert (g[~m] == img[~m]).all() and g[20:30, 20:30].std() < 0.5 * img[20:30, 20:30].std()
    a, _, pos, _ = _scene(tmp_path)
    rows = [json.loads(l) for l in a.read_text().splitlines()]
    for r in rows:                                    # a control place away from the lesion
        if r["kind"] == "random_removal":
            r["meta"]["edit_mask"] = str(tmp_path / "ctl.png")
    from PIL import Image
    c = np.zeros((120, 160), np.uint8)
    c[5:20, 5:20] = 255
    Image.fromarray(c).save(tmp_path / "ctl.png")
    a.write_text("".join(json.dumps(r) + "\n" for r in rows))
    pc.build_operator("box", [str(a)], tmp_path / "op")
    vs = load_views(tmp_path / "op" / "views.jsonl")
    assert len(vs) == 6 and {v.kind for v in vs} == {ViewKind.TARGET_REMOVAL, ViewKind.RANDOM_REMOVAL}      # three named cases, both views
    t = next(v for v in vs if v.kind is ViewKind.TARGET_REMOVAL)
    assert (load_image(t.image_path)[55, 65 + 1] == 0).all()
