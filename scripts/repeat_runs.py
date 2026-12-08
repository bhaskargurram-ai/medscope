"""Run-to-run variation of the commercial models (R34, docs/REVIEW_EXPERIMENTS.md Amendment 12).

Each of the three reference models was run once on the main test. Two more runs of each, with the same prompt, images
and settings, show how much its answers vary between runs, and whether MedScope-4B's advantage holds against every run.

Reading (fixed in Amendment 12 before the new runs):
  * variation: the range of erased-lesion claims over a model's three runs, in percentage points (descriptive);
  * robustness: MedScope-4B minus each of the nine runs (three models x three runs), paired by case, on erased-lesion
    claims and on ESG; the advantage is robust to run-to-run variation if all 18 differences have p < 0.05/18.

    python scripts/repeat_runs.py --results RESULTS --ref v4_final_test \
        --model gemini-4-argon=v2_gemini_test,v2_gemini_test_r2,v2_gemini_test_r3 ... --out r34.md
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medscope.eval.compare import load_outcomes, paired_bootstrap  # noqa: E402
from medscope.eval.metrics import METRICS  # noqa: E402

SHOWN = ("target_hallucination_rate", "esg", "net_utility", "natural_hallucination_rate")
LABEL = {"target_hallucination_rate": "Erased-lesion claims", "esg": "ESG", "net_utility": "Net utility",
         "natural_hallucination_rate": "Lesion-free claims"}
TESTED = ("target_hallucination_rate", "esg")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", required=True)
    ap.add_argument("--ref", required=True, help="run folder of MedScope-4B")
    ap.add_argument("--model", nargs="+", required=True, help="name=run1,run2,run3")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    res = Path(args.results)
    ref = load_outcomes(res / args.ref)
    models = [(s.split("=", 1)[0], s.split("=", 1)[1].split(",")) for s in args.model]
    n_tests = sum(len(runs) for _, runs in models) * len(TESTED)
    alpha = 0.05 / n_tests

    out = ["# Run-to-run variation of the reference models (R34, Amendment 12)", "",
           "## Each run", "", "| Model | Run | Views | " + " | ".join(LABEL[m] for m in SHOWN) + " |",
           "| --- | --- | --- | " + " | ".join("---" for _ in SHOWN) + " |"]
    spread, tests = [], []
    for name, runs in models:
        vals = []
        for run in runs:
            d = res / run
            if not ((d / "outcomes.jsonl").exists() or (d / "scored.jsonl").exists()):
                out.append(f"| {name} | {run} | missing | " + " | ".join("-" for _ in SHOWN) + " |")
                continue
            o = load_outcomes(d)
            row = {m: METRICS[m](o) for m in SHOWN}
            vals.append(row)
            out.append(f"| {name} | {run} | {len(o)} | " + " | ".join(f"{row[m]:.3f}" for m in SHOWN) + " |")
            for m in TESTED:
                r = paired_bootstrap(ref, o, m)
                if "diff" in r:
                    tests.append((name, run, m, r))
        if len(vals) > 1:
            lo = min(v["target_hallucination_rate"] for v in vals)
            hi = max(v["target_hallucination_rate"] for v in vals)
            spread.append((name, len(vals), lo, hi))
    out += ["", "## Variation over the runs (erased-lesion claims)", "",
            "| Model | Runs | Lowest | Highest | Range (percentage points) |", "| --- | --- | --- | --- | --- |"]
    for name, n, lo, hi in spread:
        out.append(f"| {name} | {n} | {100 * lo:.1f}% | {100 * hi:.1f}% | {100 * (hi - lo):.1f} |")
    out += ["", f"## MedScope-4B minus each run (paired by case; each test at p < 0.05/{n_tests} = {alpha:.4f})", "",
            "| Model | Run | Measure | MedScope-4B | Run | Difference [95% CI] | p |", "| --- | --- | --- | --- | --- | --- | --- |"]
    passed = 0
    for name, run, m, r in tests:
        p = "<0.001" if r["p"] < 0.001 else f"{r['p']:.3f}"
        ok = r["p"] < alpha and ((r["diff"] < 0) if m == "target_hallucination_rate" else (r["diff"] > 0))
        passed += ok
        out.append(f"| {name} | {run} | {LABEL[m]} | {r['a']:.3f} | {r['b']:.3f} | {r['diff']:+.3f} "
                   f"[{r['ci_low']:+.3f}, {r['ci_high']:+.3f}] | {p} |")
    complete = len(tests) == n_tests
    verdict = ("**robust to run-to-run variation**" if complete and passed == n_tests else
               f"**not shown to be robust** ({passed} of {n_tests} differences in the expected direction at the corrected level)"
               if complete else f"incomplete ({len(tests)} of {n_tests} comparisons available)")
    out += ["", f"Reading (Amendment 12): the advantage of MedScope-4B is {verdict}."]
    Path(args.out).write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
