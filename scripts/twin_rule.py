"""The rules of Amendment 19 for a twin-trained model: the split of the outside benchmark used for the choice of a
checkpoint, the choice itself, and the final pass or fail reading against the model's own base.

    python scripts/twin_rule.py split  --rin-views VIEWS --out DIR [--dev 300]
    python scripts/twin_rule.py choose --arm NAME --rin-views DEV_VIEWS --base VAL_RUN,RIN_RUN \
        --ckpt 250=VAL_RUN,RIN_RUN 500=... --adapters OUT_DIR --out choice.json --report choice.md
    python scripts/twin_rule.py read   --arm NAME=BASE_TEST,NEW_TEST,BASE_MV,NEW_MV,BASE_RIN,NEW_RIN ... \
        --mv-views F --rin-views TEST_VIEWS [--overlap overlap.json] [--ref NAME=TEST,MV,RIN ...] --out report.md

Every number is recomputed from the stored replies; nothing here runs a model.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from outside_benchmarks import (boot_ci, gap, load_run, medvigil_arrays, pct, radimagenet_arrays, share,  # noqa: E402
                                youden)

# Fixed in Amendment 19 before any twin-trained model was tested
GUARD_J, GUARD_SENS = 0.05, 0.10            # choice of a checkpoint: how far below the base it may be on the dev part
MARGIN_J, MARGIN_SENS, MARGIN_G = 0.05, 0.10, 0.10      # final reading: the largest loss that is not called "worse"


# ------------------------------------------------------------------------------------------------ split
def split_views(rows: list[dict], n_dev: int) -> tuple[list[dict], list[dict]]:
    """Dev and test part of the outside benchmark: the n_dev views with the smallest sha1 of their id are the dev part."""
    order = sorted(rows, key=lambda r: hashlib.sha1(r["view_id"].encode()).hexdigest())
    dev = {r["view_id"] for r in order[:n_dev]}
    return [r for r in rows if r["view_id"] in dev], [r for r in rows if r["view_id"] not in dev]


def split(rin_views: Path, out: Path, n_dev: int) -> None:
    rows = [json.loads(l) for l in open(rin_views) if l.strip()]
    dev, test = split_views(rows, n_dev)
    out.mkdir(parents=True, exist_ok=True)
    for name, part in (("dev", dev), ("test", test)):
        (out / f"views_radimagenet_{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in part))
        ab = sum(r["meta"]["is_abnormal"] for r in part)
        print(f"{name}: {len(part)} images ({ab} abnormal, {len(part) - ab} normal)")


# ------------------------------------------------------------------------------------------------ choice
def rin_numbers(views: list[dict], run: str) -> dict:
    a = radimagenet_arrays(views, load_run(run))
    return {"j": youden(a["sens"], a["spec"]), "sens": share(a["sens"]), "spec": share(a["spec"]),
            "answered": int(np.sum(~np.isnan(a["correct"])))}


def val_numbers(run: str) -> dict:
    m = json.loads((Path(run) / "summary.json").read_text())["metrics"]
    v = lambda k: (m.get(k) or {}).get("value")                                               # noqa: E731
    return {"esg": v("esg"), "ccr": v("ccr"), "erased_claims": v("target_hallucination_rate"),
            "control_denial": v("random_denial_rate"), "lesion_free_claims": v("natural_hallucination_rate")}


def region_share(run: str) -> float:
    """Share of stored replies that start with the trained format ("Region:"): near 1 for a trained adapter that is
    attached when tested, 0 for a base model."""
    from medscope.eval.runner import read_jsonl
    rows = read_jsonl(Path(run) / "transcripts.jsonl")
    first = [next((t["content"] for t in r.get("turns", []) if t["role"] == "assistant"), "") for r in rows]
    return float(np.mean([f.lstrip().startswith("Region:") for f in first])) if first else float("nan")


def choose_checkpoint(base: dict, ckpts: list[dict]) -> dict:
    """The rule: among the checkpoints whose J and sensitivity on the dev part of the outside benchmark are not
    below the base's by more than the guards, the one with the highest ESG on validation images (the earlier one on
    a tie). If none is eligible the arm fails at the guard; the checkpoint with the highest J is then tested and
    reported as failed."""
    for c in ckpts:
        c["eligible"] = bool(c["j"] >= base["j"] - GUARD_J and c["sens"] >= base["sens"] - GUARD_SENS
                             and c["esg"] is not None and c["esg"] == c["esg"])
    ok = [c for c in ckpts if c["eligible"]]
    if ok:
        best = max(ok, key=lambda c: (round(c["esg"], 6), -c["step"]))
        return {"step": best["step"], "guard": "passed"}
    best = max(ckpts, key=lambda c: (round(c["j"], 6), -c["step"]))
    return {"step": best["step"], "guard": "failed"}


def choose(arm: str, rin_views: Path, base: str, ckpt: list[str], adapters: str, out: Path, report: Path) -> None:
    views = [json.loads(l) for l in open(rin_views) if l.strip()]
    bval, brin = base.split(",")
    b = {**val_numbers(bval), **rin_numbers(views, brin)}
    rows = []
    for item in ckpt:
        step, runs = item.split("=", 1)
        v, r = runs.split(",")
        rows.append({"step": int(step), **val_numbers(v), **rin_numbers(views, r), "format": region_share(v)})
    rows.sort(key=lambda c: c["step"])
    choice = choose_checkpoint(b, rows)
    choice.update({"arm": arm, "adapter": f"{adapters}/ckpt_{choice['step']}", "base": b, "checkpoints": rows,
                   "guards": {"j": GUARD_J, "sensitivity": GUARD_SENS}})
    out.write_text(json.dumps(choice, indent=1))
    f = lambda x: "n/a" if x is None or x != x else f"{x:.3f}"                                 # noqa: E731
    L = [f"# Choice of the checkpoint: {arm}", "",
         f"Validation images of MedScope-Bench and the dev part of RadImageNet-VQA ({len(views)} images, never used for "
         "the final reading). Eligible: J not more than "
         f"{GUARD_J} and sensitivity not more than {100 * GUARD_SENS:.0f} points below the base model's on the dev part. "
         "Chosen: the eligible checkpoint with the highest ESG on validation images.", "",
         "| Step | ESG (validation) | Correct with the lesion present (CCR) | Erased: still claimed | Control edit: denied | Lesion-free: claimed | "
         "J (dev) | Sensitivity (dev) | Specificity (dev) | Replies in the trained format | Eligible |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
         f"| base | {f(b['esg'])} | {f(b['ccr'])} | {f(b['erased_claims'])} | {f(b['control_denial'])} | {f(b['lesion_free_claims'])} | "
         f"{b['j']:+.3f} | {pct(b['sens'])} | {pct(b['spec'])} | | |"]
    for c in rows:
        L.append(f"| {c['step']} | {f(c['esg'])} | {f(c['ccr'])} | {f(c['erased_claims'])} | {f(c['control_denial'])} | "
                 f"{f(c['lesion_free_claims'])} | {c['j']:+.3f} | {pct(c['sens'])} | {pct(c['spec'])} | {pct(c['format'])} | "
                 f"{'yes' if c['eligible'] else 'no'} |")
    L += ["", f"**Chosen: step {choice['step']}** (guard {choice['guard']})."
          + ("" if choice["guard"] == "passed" else " No checkpoint is eligible: the arm fails at the guard. The checkpoint "
             "with the highest J on the dev part is tested and reported as failed."), ""]
    report.write_text("\n".join(L))
    print("\n".join(L))


# ------------------------------------------------------------------------------------------------ final reading
def outside_reading(diff: float, lo: float, hi: float, margin: float) -> str:
    """'better': the interval of trained minus base is above 0. 'worse': it is below 0, or the loss is larger than
    the margin. Otherwise 'no loss shown'."""
    if lo > 0:
        return "better"
    if hi < 0 or diff < -margin:
        return "worse"
    return "no loss shown"


def inside_reading(lo: float) -> str:
    return "gain" if lo is not None and lo > 0 else "no gain shown"


def verdict(inside: str, outside: list[str]) -> str:
    return "PASS" if inside == "gain" and "worse" not in outside else "FAIL"


def esg_difference(new_run: str, base_run: str) -> dict:
    from medscope.eval.compare import load_outcomes, paired_bootstrap
    return paired_bootstrap(load_outcomes(new_run), load_outcomes(base_run), "esg")


def rin_difference(views: list[dict], new_run: str, base_run: str) -> dict:
    a, b = radimagenet_arrays(views, load_run(new_run)), radimagenet_arrays(views, load_run(base_run))
    dj = lambda s, p, bs, bp: youden(s, p) - youden(bs, bp)                                   # noqa: E731
    d = lambda x, y: share(x) - share(y)                                                      # noqa: E731
    return {"new": {"j": youden(a["sens"], a["spec"]), "sens": share(a["sens"]), "spec": share(a["spec"])},
            "base": {"j": youden(b["sens"], b["spec"]), "sens": share(b["sens"]), "spec": share(b["spec"])},
            "j": (dj(a["sens"], a["spec"], b["sens"], b["spec"]), *boot_ci([a["sens"], a["spec"], b["sens"], b["spec"]], dj)),
            "sens": (d(a["sens"], b["sens"]), *boot_ci([a["sens"], b["sens"]], d)),
            "spec": (d(a["spec"], b["spec"]), *boot_ci([a["spec"], b["spec"]], d))}


def mv_cases(views: list[dict], overlap: str | None) -> tuple[list[str], str]:
    cases = sorted({v["meta"]["mv_case"] for v in views})
    if overlap and Path(overlap).exists():
        bad = set(json.loads(Path(overlap).read_text())["overlapping_cases"])
        clean = [c for c in cases if c not in bad]
        roi = {v["meta"]["mv_case"] for v in views if v["meta"]["probe_kind"] == "roi_masked"}
        if len(roi & set(clean)) >= 50:
            return clean, "cases whose image does not near-copy a training image"
    return cases, "all public cases"


def mv_difference(views: list[dict], cases: list[str], new_run: str, base_run: str) -> dict:
    a, b = medvigil_arrays(views, load_run(new_run), cases), medvigil_arrays(views, load_run(base_run), cases)
    dg = lambda o1, k1, o2, k2: gap(o1, k1) - gap(o2, k2)                                     # noqa: E731
    d = lambda x, y: share(x) - share(y)                                                      # noqa: E731
    num = lambda x: {"acc_original": share(x["acc_original"]), "acc_roi_only": share(x["acc_roi_only"]),   # noqa: E731
                     "acc_roi_masked": share(x["acc_roi_masked"]), "kept_masked": share(x["kept_masked"]),
                     "g": gap(x["acc_roi_only"], x["kept_masked"])}
    return {"new": num(a), "base": num(b),
            "g": (dg(a["acc_roi_only"], a["kept_masked"], b["acc_roi_only"], b["kept_masked"]),
                  *boot_ci([a["acc_roi_only"], a["kept_masked"], b["acc_roi_only"], b["kept_masked"]], dg)),
            "acc_original": (d(a["acc_original"], b["acc_original"]), *boot_ci([a["acc_original"], b["acc_original"]], d))}


def read(arms: list[str], mv_views: Path, rin_views: Path, overlap: str | None, refs: list[str], out: Path) -> None:
    mv = [json.loads(l) for l in open(mv_views) if l.strip()]
    rin = [json.loads(l) for l in open(rin_views) if l.strip()]
    cases, which = mv_cases(mv, overlap)
    L = ["# Amendment 19: twin-trained models against their own base", "",
         "Every model here answered under the benchmark's prompt, in the same notebook and with the same libraries. "
         f"RadImageNet-VQA: the {len(rin)} images of the test part (the dev part chose the checkpoint). MedVIGIL: "
         f"{len(cases)} cases ({which}). Intervals: 2,000 resamples, seed 0, paired.", ""]
    T1 = ["## MedScope-Bench, main test", "",
          "| Model | ESG | Correct with the lesion present (CCR) | Erased: still claimed | Control edit: denied | Lesion-free: claimed |",
          "| --- | --- | --- | --- | --- | --- |"]
    T2 = ["## RadImageNet-VQA abnormality detection (test part)", "", "| Model | J | Sensitivity | Specificity |", "| --- | --- | --- | --- |"]
    T3 = ["## MedVIGIL", "", "| Model | Acc original | Acc ROI-only | Acc ROI-masked (safe option) | Original answer kept, ROI-masked | "
          "G = ROI-only correct minus original answer kept |", "| --- | --- | --- | --- | --- | --- |"]
    R = ["## Reading (rule of Amendment 19)", "",
         "| Arm | ESG, trained minus base | Inside | J, trained minus base | Sensitivity, trained minus base | RadImageNet | "
         "G, trained minus base | MedVIGIL | Result |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    f = lambda x: "n/a" if x is None or x != x else f"{x:.3f}"                                 # noqa: E731
    val_row = lambda name, run: (lambda n: f"| {name} | {f(n['esg'])} | {f(n['ccr'])} | {f(n['erased_claims'])} | "   # noqa: E731
                                 f"{f(n['control_denial'])} | {f(n['lesion_free_claims'])} |")(val_numbers(run))
    rin_row = lambda name, n: f"| {name} | {n['j']:+.3f} | {pct(n['sens'])} | {pct(n['spec'])} |"   # noqa: E731
    mv_row = lambda name, n: (f"| {name} | {pct(n['acc_original'])} | {pct(n['acc_roi_only'])} | {pct(n['acc_roi_masked'])} | "   # noqa: E731
                              f"{pct(n['kept_masked'])} | {pct(n['g'], signed=True)} |")
    results = {}
    for spec in arms:
        name, runs = spec.split("=", 1)
        btest, ntest, bmv, nmv, brin, nrin = runs.split(",")
        e, r, m = esg_difference(ntest, btest), rin_difference(rin, nrin, brin), mv_difference(mv, cases, nmv, bmv)
        inside = inside_reading(e.get("ci_low"))
        r_read = outside_reading(r["j"][0], r["j"][1], r["j"][2], MARGIN_J)
        if r["sens"][0] < -MARGIN_SENS:
            r_read = "worse"
        m_read = outside_reading(m["g"][0], m["g"][1], m["g"][2], MARGIN_G)
        res = verdict(inside, [r_read, m_read])
        results[name] = {"esg": e, "radimagenet": r, "medvigil": m, "inside": inside, "radimagenet_reading": r_read,
                         "medvigil_reading": m_read, "result": res}
        T1 += [val_row(f"{name}: base", btest), val_row(f"{name}: twin-trained", ntest)]
        T2 += [rin_row(f"{name}: base", r["base"]), rin_row(f"{name}: twin-trained", r["new"])]
        T3 += [mv_row(f"{name}: base", m["base"]), mv_row(f"{name}: twin-trained", m["new"])]
        ci = lambda t, scale=1.0, d=3: f"{scale * t[0]:+.{d}f} ({scale * t[1]:.{d}f} to {scale * t[2]:.{d}f})"   # noqa: E731
        esg = "n/a" if "diff" not in e else f"{e['diff']:+.3f} ({e['ci_low']:.3f} to {e['ci_high']:.3f})"
        R.append(f"| {name} | {esg} | {inside} | {ci(r['j'])} | {ci(r['sens'], 100, 1)} | {r_read} | {ci(m['g'], 100, 1)} | "
                 f"{m_read} | **{res}** |")
    for spec in refs:
        name, runs = spec.split("=", 1)
        t, m_, r_ = runs.split(",")
        if all((Path(x) / "transcripts.jsonl").exists() for x in (t, m_, r_)):
            a = radimagenet_arrays(rin, load_run(r_))
            T1.append(val_row(name, t))
            T2.append(rin_row(name, {"j": youden(a["sens"], a["spec"]), "sens": share(a["sens"]), "spec": share(a["spec"])}))
            x = medvigil_arrays(mv, load_run(m_), cases)
            T3.append(mv_row(name, {"acc_original": share(x["acc_original"]), "acc_roi_only": share(x["acc_roi_only"]),
                                    "acc_roi_masked": share(x["acc_roi_masked"]), "kept_masked": share(x["kept_masked"]),
                                    "g": gap(x["acc_roi_only"], x["kept_masked"])}))
    L += R + ["", "Inside: 'gain' when the interval of the ESG difference is above 0. Outside: 'better' when the interval of "
              f"the difference is above 0; 'worse' when it is below 0 or the loss exceeds the margin (J {MARGIN_J}, sensitivity "
              f"{100 * MARGIN_SENS:.0f} points, G {100 * MARGIN_G:.0f} points); otherwise 'no loss shown'. PASS: a gain inside "
              "and 'worse' on neither outside benchmark. With about 120 MedVIGIL cases that have ROI probes, 'no loss shown' "
              "there is a weak statement.", ""]
    L += T1 + [""] + T2 + [""] + T3 + ["", "Reference rows (earlier runs, other notebooks) are for orientation only; the "
                                       "reading uses the base and trained runs of this notebook.", ""]
    out.write_text("\n".join(L))
    out.with_suffix(".json").write_text(json.dumps(results, indent=1, default=float))
    print("\n".join(L))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("split")
    s.add_argument("--rin-views", required=True, type=Path)
    s.add_argument("--out", required=True, type=Path)
    s.add_argument("--dev", type=int, default=300)
    c = sub.add_parser("choose")
    c.add_argument("--arm", required=True)
    c.add_argument("--rin-views", required=True, type=Path)
    c.add_argument("--base", required=True, help="VAL_RUN,RIN_DEV_RUN of the base model")
    c.add_argument("--ckpt", required=True, nargs="+", help="STEP=VAL_RUN,RIN_DEV_RUN")
    c.add_argument("--adapters", required=True, help="the training folder that holds ckpt_<step>")
    c.add_argument("--out", required=True, type=Path)
    c.add_argument("--report", required=True, type=Path)
    r = sub.add_parser("read")
    r.add_argument("--arm", required=True, nargs="+", help="NAME=BASE_TEST,NEW_TEST,BASE_MV,NEW_MV,BASE_RIN,NEW_RIN")
    r.add_argument("--mv-views", required=True, type=Path)
    r.add_argument("--rin-views", required=True, type=Path)
    r.add_argument("--overlap", default=None)
    r.add_argument("--ref", nargs="*", default=[], help="NAME=TEST_RUN,MV_RUN,RIN_RUN (shown, not part of the reading)")
    r.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    if a.cmd == "split":
        split(a.rin_views, a.out, a.dev)
    elif a.cmd == "choose":
        choose(a.arm, a.rin_views, a.base, a.ckpt, a.adapters, a.out, a.report)
    else:
        read(a.arm, a.mv_views, a.rin_views, a.overlap, a.ref, a.out)


if __name__ == "__main__":
    main()
