"""Comparison with a published training-free mitigation: visual contrastive decoding (R37, docs/REVIEW_EXPERIMENTS.md
Amendment 13).

The base model of MedScope-4B (Qwen3.5-4B) is run with visual contrastive decoding (VCD; medscope/train/vcd.py) at the
published settings, under the benchmark's protocol. Reading (fixed in Amendment 13 before any VCD run):
  * primary (main test only): MedScope-4B minus Qwen3.5-4B with VCD, paired by case, on erased-lesion claims (expected
    below zero) and ESG (expected above zero); the advantage of training on counterfactual views holds against VCD if
    both differences are in the expected direction with p < 0.05/2;
  * descriptive: VCD minus plain greedy decoding of the same model (does VCD change the answers?), and lesion images
    correct and lesion-free claims for every pair; on the replication set every comparison is descriptive.

    python scripts/vcd_check.py --results RESULTS --title "Main test" --ours MedScope-4B=v4_final_test \
        --vcd "Qwen3.5-4B with VCD=vcd_base_qwen35_test" --base "Qwen3.5-4B=v2_base_qwen35_test" --primary --out r37.md
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medscope.eval.compare import load_outcomes, paired_bootstrap  # noqa: E402
from medscope.eval.metrics import METRICS  # noqa: E402

SHOWN = ("ccr", "target_hallucination_rate", "natural_hallucination_rate", "esg", "net_utility", "malformed_rate")
LABEL = {"ccr": "Lesion images correct", "target_hallucination_rate": "Erased-lesion claims",
         "natural_hallucination_rate": "Lesion-free claims", "esg": "ESG", "net_utility": "Net utility",
         "malformed_rate": "Unreadable answers"}
TESTED = {"target_hallucination_rate": -1, "esg": +1}       # expected sign of MedScope-4B minus VCD
ALPHA = 0.05 / len(TESTED)


def pair(s: str) -> tuple[str, str]:
    name, run = s.split("=", 1)
    return name, run


def fmt_p(p: float) -> str:
    return "<0.001" if p < 0.001 else f"{p:.3f}"


def diff_rows(a_name, a, b_name, b, metrics) -> list[str]:
    rows = []
    for m in metrics:
        r = paired_bootstrap(a, b, m)
        if "diff" not in r:
            continue
        rows.append(f"| {a_name} minus {b_name} | {LABEL[m]} | {r['a']:.3f} | {r['b']:.3f} | {r['diff']:+.3f} "
                    f"[{r['ci_low']:+.3f}, {r['ci_high']:+.3f}] | {fmt_p(r['p'])} |")
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--ours", required=True, help="name=run of MedScope-4B")
    ap.add_argument("--vcd", required=True, help="name=run of the base model with VCD")
    ap.add_argument("--base", required=True, help="name=run of the base model with plain greedy decoding")
    ap.add_argument("--primary", action="store_true", help="apply the pre-registered reading (main test only)")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    res = Path(args.results)
    runs = [pair(args.ours), pair(args.vcd), pair(args.base)]
    outs = {}
    out = [f"# Comparison with visual contrastive decoding: {args.title} (R37, Amendment 13)", "",
           "| Model | Run | Views | " + " | ".join(LABEL[m] for m in SHOWN) + " |",
           "| --- | --- | --- | " + " | ".join("---" for _ in SHOWN) + " |"]
    for name, run in runs:
        d = res / run
        if not ((d / "outcomes.jsonl").exists() or (d / "scored.jsonl").exists()):
            out.append(f"| {name} | {run} | missing | " + " | ".join("-" for _ in SHOWN) + " |")
            continue
        o = load_outcomes(d)
        outs[name] = o
        vals = [METRICS[m](o) for m in SHOWN]
        out.append(f"| {name} | {run} | {len(o)} | " + " | ".join("-" if v is None or v != v else f"{v:.3f}" for v in vals) + " |")
    (on, _), (vn, _), (bn, _) = runs
    out += ["", "## Paired differences (bootstrap over cases, 2,000 resamples)", "",
            "| Comparison | Measure | First | Second | Difference [95% CI] | p |", "| --- | --- | --- | --- | --- | --- |"]
    if on in outs and vn in outs:
        out += diff_rows(on, outs[on], vn, outs[vn], ("target_hallucination_rate", "esg", "ccr", "natural_hallucination_rate"))
    if vn in outs and bn in outs:
        out += diff_rows(vn, outs[vn], bn, outs[bn], ("target_hallucination_rate", "esg", "ccr", "natural_hallucination_rate"))
    if args.primary:
        verdict = "incomplete (a run is missing)"
        if on in outs and vn in outs:
            passed = 0
            for m, sign in TESTED.items():
                r = paired_bootstrap(outs[on], outs[vn], m)
                passed += int("diff" in r and r["p"] < ALPHA and r["diff"] * sign > 0)
            verdict = ("**holds against VCD**" if passed == len(TESTED) else
                       f"**not shown against VCD** ({passed} of {len(TESTED)} differences in the expected direction at "
                       f"p < 0.05/{len(TESTED)})")
        out += ["", f"Reading (Amendment 13, primary): the advantage of training on counterfactual views {verdict}."]
    else:
        out += ["", "Reading: descriptive only (Amendment 13)."]
    Path(args.out).write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
