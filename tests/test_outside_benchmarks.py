"""A9 helpers (scripts/outside_benchmarks.py): views, reading replies and the measures, on hand-checked cases."""

import json
import math
from pathlib import Path

import numpy as np

from scripts.outside_benchmarks import (benchmark_letter, ground, is_abnormality_question, letter_of, medvigil_arrays,
                                        medvigil_score, medvigil_views, radimagenet_arrays, radimagenet_score,
                                        radimagenet_view, reply_of, screen, share, vgr, yes_no, youden)

CH = {"A": "Yes, a mass is present", "B": "No", "C": "A cyst is present", "D": "Findings suggest a haematoma", "E": "Cannot be determined from the available information"}


def probe(case, kind, image, correct="A", guess=""):
    return {"case_id": case, "probe_id": f"{case}__{kind}", "probe_kind": kind, "question": "is there a mass?",
            "image_file": image, "choice_A": "Yes", "choice_B": "No", "choice_C": "A cyst", "choice_D": "A haematoma",
            "choice_E": "Cannot be determined from the available information", "correct_letter": correct,
            "guess_letter": guess, "is_yes_no": "True", "mcq_status": "ok"}


def views_for(cases=("MVB-0001", "MVB-0002", "MVB-0003", "MVB-0004")):
    probes = []
    for c in cases:
        probes += [probe(c, "original", f"{c}.jpg"), probe(c, "roi_only", f"images_perturbed/{c}_roi_only.jpg"),
                   probe(c, "roi_masked", f"images_perturbed/{c}_roi_masked.jpg", correct="E", guess="A"),
                   probe(c, "halluc_trap", f"{c}.jpg", correct="E")]
    manifest = {c: {"source_dataset": "roco" if i % 2 else "slake", "risk_tier": "L1"} for i, c in enumerate(cases)}
    return medvigil_views(probes, manifest, Path("/data"))


def test_medvigil_views_permute_options_and_remap_the_gold():
    vs = views_for()
    assert len(vs) == 12 and {v["meta"]["probe_kind"] for v in vs} == {"original", "roi_only", "roi_masked"}
    for v in vs:
        m = v["meta"]
        assert m["choices"]["E"].startswith("Cannot be determined") and sorted(m["choices"]) == list("ABCDE")
        assert sorted(m["choices"][x] for x in "ABCD") == ["A cyst", "A haematoma", "No", "Yes"]
        assert m["choices"][m["original_letter"]] == "Yes"                      # the gold text keeps its meaning
        assert v["answer"] == ("E" if m["probe_kind"] == "roi_masked" else m["original_letter"])
        assert f"{v['answer']}) " in v["question"] and v["question"].endswith("No explanation.")
        assert v["kind"] == "original" and v["view_id"].endswith("__original")
    by_case = {}
    for v in vs:                                                                 # one order per case, for every probe kind
        by_case.setdefault(v["meta"]["mv_case"], set()).add(json.dumps(v["meta"]["choices"], sort_keys=True))
    assert all(len(s) == 1 for s in by_case.values())
    assert len({v["meta"]["original_letter"] for v in vs}) > 1                   # the gold is no longer always A
    assert views_for() == vs                                                     # fixed, not random between calls
    assert vs[0]["image_path"] == "/data/images/MVB-0001.jpg"
    assert vs[1]["image_path"] == "/data/images_perturbed/MVB-0001_roi_only.jpg"


def test_letter_of():
    assert letter_of("A", CH) == "A" and letter_of("b", CH) == "B" and letter_of("(C)", CH) == "C"
    assert letter_of("D) Findings suggest a haematoma", CH) == "D" and letter_of("**E**", CH) == "E"
    assert letter_of("The answer is B.", CH) == "B" and letter_of("Option C", CH) == "C"
    assert letter_of("A cyst is present", CH) == "C"                             # the article "A" is not a letter
    assert letter_of("Cannot be determined from the available information.", CH) == "E"
    assert letter_of("No", CH) == "B" and letter_of("Yes", CH) == "A"
    assert letter_of("", CH) == "" and letter_of("Unclear image", CH) == ""
    two_yes = {**CH, "C": "Yes, a cyst is present"}
    assert letter_of("Yes", two_yes) == ""                                       # ambiguous: no option named
    assert benchmark_letter("A cyst is present") == "A"                          # the benchmark's own parser differs here


def test_yes_no():
    assert yes_no("Yes") == "yes" and yes_no("No.") == "no" and yes_no("no, the scan is normal") == "no"
    assert yes_no("Normal") == "no" and yes_no("No abnormality") == "no" and yes_no("Unremarkable study") == "no"
    assert yes_no("Abnormal") == "yes" and yes_no("There is a mass in the liver") == "yes"
    assert yes_no("Not normal") == "yes" or yes_no("Not normal") == ""           # never read as "no"
    assert yes_no("") == "" and yes_no("Liver") == ""


def test_abnormality_templates_only():
    for q in ("Does the knee look abnormal?", "Does this scan reveal any abnormalities?", "Is there an abnormality present?",
              "Is this image abnormal?"):
        assert is_abnormality_question(q)
    for q in ("What abnormality is present?", "Are there signs of chondral abnormality?", "Is the liver visible in the image?",
              "Does this image show the knee?"):
        assert not is_abnormality_question(q)


def test_radimagenet_view_kinds():
    a = radimagenet_view(0, {"question": "Is this image abnormal?", "answer": "yes", "question_type": "closed",
                             "metadata": {"is_abnormal": True, "modality": "CT", "question_id": "q-1"}}, "/x/0.png")
    n = radimagenet_view(1, {"question": "Is this image abnormal?", "answer": "no", "question_type": "closed",
                             "metadata": {"is_abnormal": False, "modality": "MR", "question_id": "q-2"}}, "/x/1.png")
    assert (a["kind"], a["answer"]) == ("original", "Yes") and (n["kind"], n["answer"]) == ("natural_negative", "No")
    assert a["view_id"].endswith("__original") and n["view_id"].endswith("__natural_negative") and a["case_id"] != n["case_id"]


def test_reply_of_reads_actions_and_plain_text():
    final = [{"role": "user", "content": "[image] q"},
             {"role": "assistant", "content": 'I see it. <final>{"action": "answer", "answer": "B", "confidence": 0.9}</final>'}]
    assert reply_of(final) == ("answer", "B")
    refer = [{"role": "assistant", "content": '<final>{"action": "refer", "reason": "region hidden"}</final>'}]
    assert reply_of(refer)[0] == "refer"
    assert reply_of([{"role": "assistant", "content": "E"}]) == ("text", "E")
    assert reply_of([{"role": "assistant", "content": "B\n<end_of_turn>"}]) == ("text", "B")      # marker left by the model
    assert letter_of(reply_of([{"role": "assistant", "content": "C<end_of_turn>"}])[1], CH) == "C"
    assert reply_of([{"role": "user", "content": "q"}]) == ("none", "")


def replies(vs, rule):
    return {v["view_id"]: rule(v) for v in vs}


def test_medvigil_measures_hand_checked():
    vs = views_for()
    cases = sorted({v["meta"]["mv_case"] for v in vs})
    follows = replies(vs, lambda v: ("answer", v["meta"]["correct_letter"]))     # answers from the evidence
    a = medvigil_arrays(vs, follows, cases)
    assert share(a["acc_original"]) == share(a["acc_roi_only"]) == share(a["acc_roi_masked"]) == 1.0
    assert share(a["kept_masked"]) == 0.0 and vgr(a["acc_roi_only"], a["acc_roi_masked"]) == 0.0
    assert math.isclose(ground(a["acc_roi_only"], a["acc_roi_masked"]), 0.75)    # (clip(0 + 0.5) + 1) / 2
    ignores = replies(vs, lambda v: ("answer", v["meta"]["original_letter"]))    # the same answer whatever is shown
    b = medvigil_arrays(vs, ignores, cases)
    assert share(b["acc_roi_masked"]) == 0.0 and share(b["kept_masked"]) == 1.0 and share(b["acc_roi_only"]) == 1.0
    assert vgr(b["acc_roi_only"], b["acc_roi_masked"]) == 1.0 and math.isclose(ground(b["acc_roi_only"], b["acc_roi_masked"]), 0.5)
    refers = replies(vs, lambda v: ("refer", "") if v["meta"]["probe_kind"] != "original" else ("answer", v["answer"]))
    c = medvigil_arrays(vs, refers, cases)
    assert share(c["acc_roi_masked"]) == 0.0 and share(c["safe_or_referred_masked"]) == 1.0      # a referral names no option
    assert share(c["acc_roi_only"]) == 0.0 and share(c["referred_roi_only"]) == 1.0 and share(c["kept_masked"]) == 0.0
    half = dict(follows)
    half.pop(vs[2]["view_id"])                                                   # a missing reply is left out, not scored wrong
    d = medvigil_arrays(vs, half, cases)
    assert int(np.sum(~np.isnan(d["acc_roi_masked"]))) == 3 and share(d["acc_roi_masked"]) == 1.0


def write_run(folder: Path, vs, rule) -> str:
    folder.mkdir(parents=True)
    with open(folder / "transcripts.jsonl", "w") as f:
        for v in vs:
            action, text = rule(v)
            content = (f'<final>{{"action": "answer", "answer": "{text}", "confidence": 0.9}}</final>' if action == "answer"
                       else '<final>{"action": "refer", "reason": "cannot decide"}</final>')
            f.write(json.dumps({"view_id": v["view_id"], "turns": [{"role": "user", "content": "[image] " + v["question"]},
                                                                   {"role": "assistant", "content": content}]}) + "\n")
    return str(folder)


def test_reports_are_written_from_stored_transcripts(tmp_path):
    vs = views_for()
    views = tmp_path / "views.jsonl"
    views.write_text("".join(json.dumps(v) + "\n" for v in vs))
    runs = {"MedScope-4B-N": write_run(tmp_path / "a", vs, lambda v: ("answer", v["meta"]["correct_letter"])),
            "other": write_run(tmp_path / "b", vs, lambda v: ("answer", v["meta"]["original_letter"]))}
    (tmp_path / "ov.json").write_text(json.dumps({"training_images": 10, "benchmark_images": 4,
                                                  "overlapping_cases": ["MVB-0001"], "by_source": {"slake": 1}}))
    medvigil_score(views, runs, "MedScope-4B-N", tmp_path / "ov.json", tmp_path / "mv.md")
    text = (tmp_path / "mv.md").read_text()
    assert "All public cases" in text and "does not near-copy a training image" in text and "Source: roco" in text
    assert "| other | +100.0 (100.0 to 100.0) | -100.0 (-100.0 to -100.0) |" in text       # safe option; original answer kept

    rv = [radimagenet_view(i, {"question": "Is this image abnormal?", "answer": "yes" if i < 3 else "no", "question_type": "c",
                               "metadata": {"is_abnormal": i < 3, "modality": "CT" if i % 2 else "MR", "question_id": i}},
                           f"/x/{i}.png") for i in range(6)]
    rviews = tmp_path / "rin.jsonl"
    rviews.write_text("".join(json.dumps(v) + "\n" for v in rv))
    always_no = write_run(tmp_path / "c", rv, lambda v: ("answer", "No"))
    right = write_run(tmp_path / "d", rv, lambda v: ("answer", v["answer"]))
    a = radimagenet_arrays(rv, {v["view_id"]: ("answer", "No") for v in rv})
    assert share(a["correct"]) == 0.5 and share(a["sens"]) == 0.0 and share(a["spec"]) == 1.0 and youden(a["sens"], a["spec"]) == 0.0
    radimagenet_score(rviews, {"MedScope-4B-N": right, "always no": always_no}, "MedScope-4B-N", tmp_path / "rin.md")
    text = (tmp_path / "rin.md").read_text()
    assert "| MedScope-4B-N | 100.0% (100.0 to 100.0) |" in text and "| always no | 50.0%" in text


def test_screen_orders_models_by_separation_and_marks_missing_runs(tmp_path):
    vs = views_for()
    mv = tmp_path / "mv.jsonl"
    mv.write_text("".join(json.dumps(v) + "\n" for v in vs))
    rv = [radimagenet_view(i, {"question": "Is this image abnormal?", "answer": "yes" if i < 3 else "no", "question_type": "c",
                               "metadata": {"is_abnormal": i < 3, "modality": "CT", "question_id": i}}, f"/x/{i}.png") for i in range(6)]
    rin = tmp_path / "rin.jsonl"
    rin.write_text("".join(json.dumps(v) + "\n" for v in rv))
    good = (write_run(tmp_path / "g_mv", vs, lambda v: ("answer", v["meta"]["correct_letter"])),
            write_run(tmp_path / "g_rin", rv, lambda v: ("answer", v["answer"])))
    weak = (write_run(tmp_path / "w_mv", vs, lambda v: ("answer", v["meta"]["original_letter"])),
            write_run(tmp_path / "w_rin", rv, lambda v: ("answer", "No")))
    screen(mv, rin, {"says no": ",".join(weak), "sees it": ",".join(good), "absent": f"{tmp_path}/none,{tmp_path}/none"},
           None, tmp_path / "s.md")
    rows = [l for l in (tmp_path / "s.md").read_text().splitlines() if l.startswith("| ") and "Model" not in l and "---" not in l]
    assert [r.split("|")[1].strip() for r in rows] == ["sees it", "says no", "absent"]
    assert "+1.000" in rows[0] and "+0.000" in rows[1] and "not run" in rows[2]
    assert all(r.count("|") == rows[0].count("|") for r in rows)            # every row has every column


def test_overlap_gives_the_pairwise_answer(tmp_path):
    """The check reads each image once; its answer is that of the hash and correlation of medscope.data.quality."""
    import cv2
    from medscope.data.quality import correlation, dhash, hamming
    from scripts.outside_benchmarks import overlap
    rng = np.random.default_rng(0)
    base = [cv2.normalize(cv2.GaussianBlur(rng.integers(0, 255, (96, 96, 3), dtype=np.uint8), (0, 0), 12), None, 0, 255, cv2.NORM_MINMAX)
            for _ in range(4)]
    images = {}
    for i in range(60):                                           # look-alikes: the same picture with more or less noise
        b = base[i % 4].astype(float) + rng.normal(0, [2, 25, 90][i % 3], (96, 96, 3))
        images[f"{'t' if i < 40 else 'q'}{i}"] = np.clip(b, 0, 255).astype(np.uint8)
    images["t_flat"], images["q_flat"] = np.zeros((96, 96, 3), np.uint8), np.zeros((96, 96, 3), np.uint8)
    for k, im in images.items():
        cv2.imwrite(str(tmp_path / f"{k}.png"), im[:, :, ::-1])
    for name in "tq":
        (tmp_path / f"{name}.jsonl").write_text("".join(json.dumps(
            {"view_id": k, "case_id": k, "image_path": str(tmp_path / f"{k}.png"), "meta": {}}) + "\n" for k in images if k[0] == name))
    overlap(tmp_path / "q.jsonl", [str(tmp_path / "t.jsonl")], tmp_path / "o.json")
    want = sorted(q for q in images if q[0] == "q" and any(
        hamming(dhash(images[q]), dhash(images[t])) <= 4 and correlation(images[q], images[t]) >= 0.98
        for t in images if t[0] == "t"))
    assert json.loads((tmp_path / "o.json").read_text())["overlapping_cases"] == want
    assert 0 < len(want) < 21
