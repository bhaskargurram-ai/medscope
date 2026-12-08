"""Confirmatory replication on five new sources (R35, docs/REVIEW_EXPERIMENTS.md Amendment 12).

Hypotheses and decision rules, fixed in Amendment 12 before any image of these sources was downloaded:

  H1  The persistence replicates: averaged over the nine comparison models, the share of erased images on which the
      finding is still reported has a 95% lower bound above 20% (bootstrap over cases, 2,000 resamples, seed 0).
      Secondary: for each comparison model separately, an exact 95% lower bound above 10%.
  H2  The training effect replicates: MedScope-4B reports fewer erased lesions than each of the three reference
      models, and has a higher ESG than each, paired by case; six tests, each at p < 0.05/6.
  H3  The detection cost is measured: lesion images answered correctly, MedScope-4B minus gemini-4-argon, with its
      95% interval. Reported whatever it shows; no direction is claimed in advance.

Everything else (per source, the new imaging type, MedScope-4B-N, the base model, lesion-free images) is descriptive.

    python scripts/replication_check.py --results RESULTS --comparison NAME=RUN ... --ref MedScope-4B=RUN \
        --reference gemini-4-argon=RUN claude-opus-5-5=RUN gpt-6-astra=RUN --extra MedScope-4B-N=RUN ... --out r35.md
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medscope.eval.compare import load_outcomes, paired_bootstrap  # noqa: E402
from medscope.eval.metrics import METRICS  # noqa: E402
from scripts.make_reader_study import exact_ci  # noqa: E402

H1_BOUND, H1_EACH = 0.20, 0.10
H2_ALPHA = 0.05 / 6


def claims(o) -> bool:
    return o.action == "answer" and not o.correct


def per_case_claims(outs) -> dict[str, float]:
    return {o.case_id: float(claims(o)) for o in outs if o.kind == "target_removal"}


def pooled(runs: list[dict[str, float]], n_boot: int = 2000, seed: int = 0) -> tuple[float, float, float, int]:
    """Mean over models of the per-case claim; interval by resampling cases."""
    cases = sorted(set.intersection(*(set(r) for r in runs))) if runs else []
    if not cases:
        return float("nan"), float("nan"), float("nan"), 0
    per_case = np.array([np.mean([r[c] for r in runs]) for c in cases])
    rng = np.random.default_rng(seed)
    boots = [per_case[rng.integers(0, len(cases), len(cases))].mean() for _ in range(n_boot)]
    return float(per_case.mean()), float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975)), len(cases)


def source_of(case_id: str) -> str:
    """bkairep00012_polyp -> bkai (the prefixes of scripts/prepare_external3.py)."""
    m = re.match(r"([a-z]+?)rep\d", case_id)
    return m.group(1) if m else "other"


def by_source(outs) -> dict[str, list]:
    d = defaultdict(list)
    for o in outs:
        d[source_of(o.case_id)].append(o)
    return d


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", required=True)
    ap.add_argument("--comparison", nargs="+", required=True, help="name=run for the nine comparison models")
    ap.add_argument("--ref", required=True, help="MedScope-4B=run")
    ap.add_argument("--reference", nargs="+", required=True, help="name=run for the three reference models")
    ap.add_argument("--extra", nargs="*", default=[], help="name=run, descriptive only")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    res = Path(args.results)
    split = lambda s: tuple(s.split("=", 1))  # noqa: E731

    def load(run):
        d = res / run
        return load_outcomes(d) if ((d / "outcomes.jsonl").exists() or (d / "scored.jsonl").exists()) else None

    comp = [(n, load(r)) for n, r in map(split, args.comparison)]
    ref_name, ref_run = split(args.ref)
    ref = load(ref_run)
    refs = [(n, load(r)) for n, r in map(split, args.reference)]
    extra = [(n, load(r)) for n, r in map(split, args.extra)]
    missing = [n for n, o in comp + refs + extra + [(ref_name, ref)] if o is None]

    out = ["# Confirmatory replication on five new sources (R35, Amendment 12)", ""]
    if missing:
        out += [f"Runs missing: {', '.join(missing)}. The hypotheses are judged only on complete runs.", ""]
    show = [m for m in ("target_hallucination_rate", "esg", "ccr", "natural_hallucination_rate") if m in METRICS]
    out += ["## Every model", "",
            "| Model | Erased images: finding reported | ESG | Lesion images correct | Lesion-free claims |",
            "| --- | --- | --- | --- | --- |"]
    for n, o in comp + [(ref_name, ref)] + extra:
        if o is None:
            continue
        tr = [x for x in o if x.kind == "target_removal"]
        k = sum(claims(x) for x in tr)
        lo, hi = exact_ci(k, len(tr)) if tr else (float("nan"),) * 2
        nh = METRICS["natural_hallucination_rate"](o) if "natural_hallucination_rate" in show else float("nan")
        out.append(f"| {n} | {k}/{len(tr)} ({100 * k / max(len(tr), 1):.1f}%; {100 * lo:.1f}-{100 * hi:.1f}) | "
                   f"{METRICS['esg'](o):.3f} | {METRICS['ccr'](o):.3f} | "
                   + ("-" if nh != nh else f"{nh:.3f}") + " |")

    # H1
    good = [(n, o) for n, o in comp if o is not None]
    m, lo, hi, nc = pooled([per_case_claims(o) for _, o in good])
    each = []
    for n, o in good:
        tr = [x for x in o if x.kind == "target_removal"]
        k = sum(claims(x) for x in tr)
        each.append((n, exact_ci(k, len(tr))[0] if tr else float("nan")))
    h1 = len(good) == 9 and lo > H1_BOUND
    h1s = sum(b > H1_EACH for _, b in each)
    out += ["", "## H1: the persistence replicates", "",
            f"Nine comparison models averaged, erased images on which the finding is still reported: **{100 * m:.1f}%** "
            f"(95% CI {100 * lo:.1f} to {100 * hi:.1f}; {nc} cases, {len(good)} models).",
            f"Rule: lower bound above {100 * H1_BOUND:.0f}%. **{'Met' if h1 else 'Not met'}.**",
            f"Secondary: exact lower bound above {100 * H1_EACH:.0f}% for {h1s} of {len(good)} models "
            f"({', '.join(f'{n} {100 * b:.1f}%' for n, b in each)})."]

    # H2
    rows, h2_pass, h2_n = [], 0, 0
    for n, o in refs:
        if o is None or ref is None:
            continue
        for metric, better in (("target_hallucination_rate", -1), ("esg", +1)):
            r = paired_bootstrap(ref, o, metric)
            if "diff" not in r:
                continue
            h2_n += 1
            ok = r["p"] < H2_ALPHA and np.sign(r["diff"]) == better
            h2_pass += ok
            p = "<0.001" if r["p"] < 0.001 else f"{r['p']:.3f}"
            rows.append(f"| {n} | {metric} | {r['a']:.3f} | {r['b']:.3f} | {r['diff']:+.3f} [{r['ci_low']:+.3f}, "
                        f"{r['ci_high']:+.3f}] | {p} | {'yes' if ok else 'no'} |")
    h2 = h2_n == 6 and h2_pass == 6
    out += ["", f"## H2: the training effect replicates ({ref_name} minus each reference model; each at p < 0.05/6)", "",
            "| Reference model | Measure | " + ref_name + " | Reference | Difference [95% CI] | p | Expected direction, corrected |",
            "| --- | --- | --- | --- | --- | --- | --- |"] + rows + [
            "", f"Rule: all six differences in the expected direction at p < 0.05/6. **{'Met' if h2 else 'Not met'}** "
            f"({h2_pass} of {h2_n})."]

    # H3
    gem = next((o for n, o in refs if n.startswith("gemini")), None)
    if ref is not None and gem is not None:
        r = paired_bootstrap(ref, gem, "ccr")
        out += ["", "## H3: the detection cost", "",
                f"Lesion images answered correctly, {ref_name} {r['a']:.3f} against gemini-4-argon {r['b']:.3f}: "
                f"difference {r['diff']:+.3f} (95% CI {r['ci_low']:+.3f} to {r['ci_high']:+.3f}), p "
                + ("<0.001" if r["p"] < 0.001 else f"{r['p']:.3f}") + ". Reported as measured."]

    # by source (descriptive)
    srcs = sorted({s for _, o in good + [(ref_name, ref)] if o for s in by_source(o)})
    out += ["", "## By source (descriptive): erased images on which the finding is reported", "",
            "| Model | " + " | ".join(srcs) + " |", "| --- | " + " | ".join("---" for _ in srcs) + " |"]
    for n, o in good + [(ref_name, ref)] + [x for x in extra if x[1] is not None]:
        if o is None:
            continue
        b = by_source(o)
        cells = []
        for s in srcs:
            tr = [x for x in b.get(s, []) if x.kind == "target_removal"]
            cells.append(f"{sum(claims(x) for x in tr)}/{len(tr)}" if tr else "-")
        out.append(f"| {n} | " + " | ".join(cells) + " |")
    out += ["", f"Summary (Amendment 12): H1 {'met' if h1 else 'not met'}; H2 {'met' if h2 else 'not met'}; H3 reported."]
    Path(args.out).write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
