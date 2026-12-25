"""Amendment 24: choose the blend on the development sets, then read it once on the confirmation sets.

    python scripts/blend_check.py choose --results R --set val=FILES ... --out DIR
    python scripts/blend_check.py confirm --results R --set ext3=FILES --set fresh26=FILES --set main=FILES --out DIR
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from medscope.eval.runner import read_jsonl  # noqa: E402
from posthoc_analyses import claims, found  # noqa: E402
from review_checks import B, SEED, Run, boot, denies, pc, pts, safe  # noqa: E402

SHARES = (0.25, 0.5, 0.75)
FAMILY = {"v4": "MedScope-4B", "v6": "MedScope-4B-N"}
DEV, CONFIRM = ("val", "ext", "ext2", "fresh"), ("ext3", "fresh26")
KINDS = {"original", "target_removal", "random_removal"}
MARGIN = 0.05                      # lesions found: at most 5 points below the base model


def run_name(model: str, s: str) -> str:
    """model: 'base', 'v4', 'v6' (stored runs outside `val`), or a blend such as 'v4@0.50'."""
    suf = "test" if s == "main" else s
    if "@" in model or s == "val":
        return f"v16_{model.replace('@', '_b').replace('.', '')}_{suf}"
    return {"base": "v2_base_qwen35_", "v4": "v4_final_", "v6": "v6_"}[model] + suf


def label(model: str) -> str:
    if model == "base":
        return "Qwen3.5-4B (base)"
    fam, _, share = model.partition("@")
    return FAMILY[fam] + (f", {float(share):.0%} of the training" if share else "")


def blends() -> list[str]:
    return [f"{f}@{a:.2f}" for f in FAMILY for a in SHARES]


def values(results: Path, model: str, s: str, views: list[dict]) -> dict[str, np.ndarray]:
    """Per lesion case: found, erased claim, ESG part; per lesion-free image: claim. Every planned view must have an answer."""
    run = Run(results / run_name(model, s))
    kinds: dict[str, set] = {}
    for v in views:
        kinds.setdefault(v["case_id"], set()).add(v["kind"])
    cases = sorted(c for c, k in kinds.items() if KINDS <= k)
    free = sorted(v["view_id"] for v in views if v["kind"] == "natural_negative")
    gone = [c for c in cases if not KINDS <= set(run.case.get(c, {}))] + [i for i in free if i not in run.rows]
    if gone:
        raise SystemExit(f"{run_name(model, s)}: {len(gone)} planned answers missing (first: {gone[0]})")
    return {"found": np.array([found(run.case[c]["original"]) for c in cases], float),
            "erased": np.array([claims(run.case[c]["target_removal"]) for c in cases], float),
            "esg": np.array([safe(run.case[c]["target_removal"]) - denies(run.case[c]["random_removal"]) for c in cases], float),
            "free": np.array([claims(run.rows[i]) for i in free], float)}


def score(v: dict[str, np.ndarray]) -> float:
    """Lesions found minus the mean of the two false-claim rates."""
    return float(v["found"].mean() - (v["erased"].mean() + v["free"].mean()) / 2)


def choose(per: dict[str, dict[str, float]]) -> dict:
    """per[model][set] = score. The blend with the highest mean over the sets (ties: the smaller share); it goes on only if it
    beats the base model and both trained models."""
    mean = {m: float(np.mean(list(x.values()))) for m, x in per.items()}
    best = max(blends(), key=lambda m: (round(mean[m], 9), -float(m.split("@")[1])))
    return {"chosen": best, "goes_on": all(mean[best] > mean[m] for m in ("base", *FAMILY)), "mean": mean}


def false_diff(a: list[dict], b: list[dict]) -> tuple[float, float, float]:
    """Mean change of the two false-claim rates, a minus b (same cases and images), with its 95% interval."""
    e = np.concatenate([x["erased"] - y["erased"] for x, y in zip(a, b)])
    f = np.concatenate([x["free"] - y["free"] for x, y in zip(a, b)])
    rng = np.random.default_rng(SEED)
    d = (e[rng.integers(0, len(e), (B, len(e)))].mean(axis=1) + f[rng.integers(0, len(f), (B, len(f)))].mean(axis=1)) / 2
    return float((e.mean() + f.mean()) / 2), float(np.quantile(d, 0.025)), float(np.quantile(d, 0.975))


def found_diff(a: list[dict], b: list[dict]) -> tuple[float, float, float]:
    return boot(np.concatenate([x["found"] - y["found"] for x, y in zip(a, b)]))


def verdict(vs_base_found, vs_base_false, vs_parent_found) -> dict[str, bool]:
    r = {"keeps_the_lesions": vs_base_found[1] > -MARGIN, "fewer_false_claims": vs_base_false[2] < 0,
         "finds_more_than_trained": vs_parent_found[1] > 0}
    return {**r, "passed": all(r.values())}


def table(results: Path, s: str, views: list[dict], models: list[str]) -> list[str]:
    out = ["| Model | Lesions found | Erased finding still reported | Lesion-free images: finding reported | ESG | Score |",
           "| --- | --- | --- | --- | --- | --- |"]
    for m in models:
        v = values(results, m, s, views)
        out.append(f"| {label(m)} | {pc(v['found'].mean())} | {pc(v['erased'].mean())} | {pc(v['free'].mean())} | {v['esg'].mean():.3f} | {score(v):.3f} |")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["choose", "confirm"])
    ap.add_argument("--results", required=True, type=Path)
    ap.add_argument("--set", action="append", required=True, help="name=FILE [FILE ...]")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    sets = {k: [v for f in files.split() for v in read_jsonl(Path(f))] for k, files in (x.split("=", 1) for x in a.set)}
    if a.step == "choose":
        if tuple(sets) != DEV:
            ap.error(f"the development sets are {DEV}")
        models = ["base", *FAMILY, *blends()]
        res = choose({m: {s: score(values(a.results, m, s, v)) for s, v in sets.items()} for m in models})
        out = ["# Blends of the trained models with their base: the choice", ""]
        for s, v in sets.items():
            out += [f"## {s}", "", *table(a.results, s, v, models), ""]
        out += ["## Mean score over the four sets", "", "| Model | Score |", "| --- | --- |"]
        out += [f"| {label(m)} | {res['mean'][m]:.3f} |" for m in models]
        out += ["", f"Best blend: **{label(res['chosen'])}**. " + ("It beats the base model and both trained models, so it is tested."
                if res["goes_on"] else "It does not beat the base model and both trained models: **stop here, no blend is tested.**")]
        (a.out / "choice.json").write_text(json.dumps(res, indent=1))
        name = "r56_choice.md"
    else:
        res = json.loads((a.out / "choice.json").read_text())
        if not res["goes_on"]:
            raise SystemExit("no blend goes on")
        new, parent = res["chosen"], res["chosen"].split("@")[0]
        val = {m: [values(a.results, m, s, sets[s]) for s in CONFIRM] for m in ("base", parent, new)}
        fb, cb = found_diff(val[new], val["base"]), false_diff(val[new], val["base"])
        fp, cp = found_diff(val[new], val[parent]), false_diff(val[new], val[parent])
        v = verdict(fb, cb, fp)
        yes = lambda x: "yes" if x else "no"  # noqa: E731
        out = [f"# {label(new)}: the test", "", "Replication and 2026 images together. Differences in points (95% CI).", "",
               "| Question | Result | Met |", "| --- | --- | --- |",
               f"| Lesions found, against the base model (lower limit above -5) | {pts(fb)} | {yes(v['keeps_the_lesions'])} |",
               f"| False claims, against the base model (upper limit below 0) | {pts(cb)} | {yes(v['fewer_false_claims'])} |",
               f"| Lesions found, against {label(parent)} (lower limit above 0) | {pts(fp)} | {yes(v['finds_more_than_trained'])} |",
               f"| False claims, against {label(parent)} (described only) | {pts(cp)} | |", "",
               "**" + ("Passed: fewer false claims without missing more lesions." if v["passed"] else "Not passed.") + "**", ""]
        for s, x in sets.items():
            out += [f"## {s}" + (" (described only)" if s == "main" else ""), "", *table(a.results, s, x, ["base", parent, new]), ""]
        (a.out / "test.json").write_text(json.dumps({"chosen": new, **v, "found_vs_base": fb, "false_vs_base": cb,
                                                     "found_vs_trained": fp, "false_vs_trained": cp}, indent=1))
        name = "r56_test.md"
    (a.out / name).write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
