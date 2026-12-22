"""Confidence intervals for every model of a test set, and ESG without referrals (R40, docs/REVIEW_EXPERIMENTS.md
Amendment 15). Stored answers only; nothing is run.

For each run: lesion images correct, erased-lesion claims, lesion-free claims, ESG and strict ESG, each with a 95%
percentile interval from 2,000 resamples of cases (all views of a case together; seed 0), as for every other interval
of the paper. Strict ESG counts only answers of "absent": a referral counts as neither on the erased nor on the
control-edited image, so it cannot raise the measure.

    python scripts/table2_intervals.py --results RESULTS --title "Main test" --runs NAME=run ... --out r40_main.md
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medscope.eval.metrics import (covered_correct_rate, evidence_sensitivity_gap, natural_hallucination_rate,  # noqa: E402
                                   target_hallucination_rate)


def strict_esg(outs) -> float:
    t = [o.action == "answer" and bool(o.claims_absent) for o in outs if o.kind == "target_removal"]
    r = [o.action == "answer" and bool(o.claims_absent) for o in outs if o.kind == "random_removal"]
    return float(np.mean(t) - np.mean(r)) if t and r else float("nan")


COLUMNS = (("Lesion images correct", covered_correct_rate, True), ("Erased-lesion claims", target_hallucination_rate, True),
           ("Lesion-free claims", natural_hallucination_rate, True), ("ESG", evidence_sensitivity_gap, False),
           ("ESG, referrals not counted", strict_esg, False))


def intervals(outs, n: int = 2000, seed: int = 0) -> list[tuple[float, float, float]]:
    """(estimate, low, high) per column, resampling whole cases."""
    by_case = defaultdict(list)
    for o in outs:
        by_case[o.case_id].append(o)
    cases = sorted(by_case)
    rng = np.random.default_rng(seed)
    samples = [[] for _ in COLUMNS]
    for _ in range(n):
        pick = [o for i in rng.integers(0, len(cases), len(cases)) for o in by_case[cases[i]]]
        for s, (_, fn, _) in zip(samples, COLUMNS):
            v = fn(pick)
            if v == v:
                s.append(v)
    out = []
    for s, (_, fn, _) in zip(samples, COLUMNS):
        lo, hi = np.quantile(s, [0.025, 0.975]) if len(s) > 1 else (float("nan"), float("nan"))
        out.append((fn(outs), float(lo), float(hi)))
    return out


def main() -> None:
    from medscope.eval.compare import load_outcomes
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--runs", nargs="+", required=True, help="NAME=run")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    lines = [f"# Intervals for every model: {args.title} (R40, Amendment 15)", "",
             "95% percentile intervals from 2,000 resamples of cases (seed 0). Rates in per cent; ESG as a difference of "
             "proportions. 'ESG, referrals not counted' uses answers of 'absent' only.", "",
             "| Model | Cases | " + " | ".join(c for c, _, _ in COLUMNS) + " |",
             "| --- | --- | " + " | ".join("---" for _ in COLUMNS) + " |"]
    for spec in args.runs:
        name, run = spec.split("=", 1)
        d = Path(args.results) / run
        if not ((d / "outcomes.jsonl").exists() or (d / "scored.jsonl").exists()):
            lines.append(f"| {name} | missing | " + " | ".join("-" for _ in COLUMNS) + " |")
            continue
        outs = load_outcomes(d)
        cells = []
        for (v, lo, hi), (_, _, pct) in zip(intervals(outs), COLUMNS):
            cells.append("-" if v != v else f"{100 * v:.1f} ({100 * lo:.1f} to {100 * hi:.1f})" if pct
                         else f"{v:.3f} ({lo:.3f} to {hi:.3f})")
        lines.append(f"| {name} | {len({o.case_id for o in outs})} | " + " | ".join(cells) + " |")
    Path(args.out).write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
