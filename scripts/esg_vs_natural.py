"""Does ESG on erased images track behaviour on unedited image pairs across models? (R39, docs/REVIEW_EXPERIMENTS.md
Amendment 15)

Every commercial model has a main-test run (erased and control-edited images) and, after R39, a run on the unedited
colonoscopy pairs of REAL-Colon and of LDPolypVideo (a polyp frame and a polyp-free frame of the same video or clip).
For each model this script computes

  * ESG on the colonoscopy cases of the main test (the matching imaging type), and on all main-test cases;
  * natural ESG pooled over the unedited pairs: share of polyp-free frames answered absent or referred, minus the share
    of polyp frames answered absent or referred;

and the rank correlation between the two across the commercial models.

    python scripts/esg_vs_natural.py --results RESULTS --colon-views F --ld-views F \
        --commercial NAME=main_run,colon_run,ld_run ... [--other NAME=main_run,colon_run,ld_run ...] --out r39.md

Reading, fixed before any R39 run: ESG on erased images is taken to track behaviour on unedited pairs across the
commercial models if Spearman's rank correlation between colonoscopy ESG on the main test and pooled natural ESG is
positive with one-sided exact permutation p < 0.05. With nine models this needs a correlation of about 0.6 or more;
a smaller or negative correlation is reported as "not shown". Everything else is descriptive.
"""

from __future__ import annotations

import argparse
import json
import sys
from itertools import permutations
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

COLON_LABEL = "Colonoscopy (Kvasir-SEG, HyperKvasir)"


def rank(a) -> np.ndarray:
    a = np.asarray(a, dtype=float)
    r = np.empty(len(a))
    r[a.argsort(kind="mergesort")] = np.arange(1, len(a) + 1)
    for v in np.unique(a):
        r[a == v] = r[a == v].mean()
    return r


def spearman(x, y) -> float:
    rx, ry = rank(x), rank(y)
    if rx.std() == 0 or ry.std() == 0:
        return float("nan")
    return float(np.corrcoef(rx, ry)[0, 1])


def permutation_p(x, y, exact_up_to: int = 9, draws: int = 200_000, seed: int = 0) -> float:
    """One-sided p for a positive rank correlation: share of orderings of y with a correlation at least as large.
    Every ordering is used up to `exact_up_to` models; above that, `draws` random orderings (seeded)."""
    rx, ry = rank(x), rank(y)
    if rx.std() == 0 or ry.std() == 0:
        return float("nan")
    obs = np.corrcoef(rx, ry)[0, 1]
    n = len(rx)
    if n <= exact_up_to:
        perms = np.array(list(permutations(range(n))))
    else:
        rng = np.random.default_rng(seed)
        perms = np.array([rng.permutation(n) for _ in range(draws)])
    yp = ry[perms]
    cx = rx - rx.mean()
    r = (yp - ry.mean()) @ cx / (n * rx.std() * ry.std())
    return float(np.mean(r >= obs - 1e-12))


def leave_one_out(x, y) -> tuple[float, float]:
    rs = [spearman(np.delete(x, i), np.delete(y, i)) for i in range(len(x))]
    return float(np.nanmin(rs)), float(np.nanmax(rs))


def esg_of(outs) -> tuple[float, float, int]:
    """(ESG, erased-lesion claims, lesion cases) from outcomes of erased and control-edited views."""
    t = [o.action == "refer" or (o.action == "answer" and bool(o.correct)) for o in outs if o.kind == "target_removal"]
    c = [o.action == "refer" or (o.action == "answer" and bool(o.claims_absent)) for o in outs if o.kind == "random_removal"]
    claims = [o.action == "answer" and not o.correct for o in outs if o.kind == "target_removal"]
    if not t or not c:
        return float("nan"), float("nan"), 0
    return float(np.mean(t) - np.mean(c)), float(np.mean(claims)), len(t)


def natural(rows: dict) -> tuple[float, float, float, int]:
    """(natural ESG, polyp frames found, polyp-free frames called present, pairs) from natural_esg_rows output."""
    if not rows:
        return float("nan"), float("nan"), float("nan"), 0
    safe = np.mean([r[0] for r in rows.values()])
    deny = np.mean([r[1] for r in rows.values()])
    return float(safe - deny), float(1 - deny), float(1 - safe), len(rows)


def load_views(files: list[str]) -> dict:
    views = {}
    for f in files:
        for line in open(f):
            v = json.loads(line)
            views[v["view_id"]] = v
    return views


def model_row(results: Path, spec: str, views: dict) -> dict:
    from medscope.colab import dataset_of
    from medscope.eval.compare import load_outcomes
    from natural_pairs import natural_esg_rows, pooled_rows
    name, runs = spec.split("=", 1)
    main, colon, ld = runs.split(",")
    outs = load_outcomes(results / main)
    esg_all, claims_all, n_all = esg_of(outs)
    esg_col, claims_col, n_col = esg_of([o for o in outs if dataset_of(o.case_id) == COLON_LABEL])
    pairs = {}
    for run in (colon, ld):
        rows = pooled_rows("+".join(str(results / r) for r in run.split("+")))
        if rows is None:
            return {"name": name, "missing": run}
        pairs.update(natural_esg_rows(rows, views))
    nat, found, false_pos, n_pairs = natural(pairs)
    return {"name": name, "esg_colon": esg_col, "claims_colon": claims_col, "n_colon": n_col, "esg_all": esg_all,
            "claims_all": claims_all, "n_all": n_all, "natural_esg": nat, "found": found, "false_pos": false_pos,
            "pairs": n_pairs}


def reading(rows: list[dict]) -> list[str]:
    x, x_all, y = (np.array([r[k] for r in rows]) for k in ("esg_colon", "esg_all", "natural_esg"))
    rho, p = spearman(x, y), permutation_p(x, y)
    lo, hi = leave_one_out(x, y)
    rho_all, p_all = spearman(x_all, y), permutation_p(x_all, y)
    cl = spearman([r["claims_colon"] for r in rows], [r["false_pos"] for r in rows])
    held = rho == rho and rho > 0 and p < 0.05
    return [f"**Reading (fixed in Amendment 15), {len(rows)} commercial models.** Spearman rank correlation between "
            f"colonoscopy ESG on the main test and natural ESG on the unedited pairs: {rho:.2f}, one-sided permutation "
            f"p = {p:.3f} (leaving one model out in turn: {lo:.2f} to {hi:.2f}). "
            + ("ESG on erased images TRACKS behaviour on unedited pairs across the commercial models by the registered rule."
               if held else "By the registered rule this is NOT SHOWN."),
            "",
            f"Descriptive: with ESG over all main-test cases in place of the colonoscopy cases, {rho_all:.2f} "
            f"(p = {p_all:.3f}); between erased-lesion claims on the colonoscopy cases and polyp-free frames called "
            f"present, {cl:.2f}."]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", required=True)
    ap.add_argument("--colon-views", required=True)
    ap.add_argument("--ld-views", required=True)
    ap.add_argument("--commercial", nargs="+", required=True, help="NAME=main_run,colon_run,ld_run")
    ap.add_argument("--other", nargs="*", default=[], help="models listed but outside the correlation; runs may be joined with +")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    results = Path(args.results)
    views = load_views([args.colon_views, args.ld_views])
    lines = ["# ESG on erased images and behaviour on unedited pairs (R39, Amendment 15)", "",
             "Main test: ESG and erased-lesion claims on the colonoscopy cases and on all cases (stored runs). Unedited "
             "pairs: REAL-Colon and LDPolypVideo pooled.", "",
             "| Model | Colonoscopy cases | ESG, colonoscopy | Erased-lesion claims, colonoscopy | ESG, all cases | Pairs | "
             "Natural ESG | Polyp frames found | Polyp-free frames called present |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    com = []
    for group, specs in (("commercial", args.commercial), ("other", args.other)):
        for spec in specs:
            r = model_row(results, spec, views)
            if "missing" in r:
                lines.append(f"| {r['name']} | results missing: {r['missing']} | | | | | | | |")
                continue
            if group == "commercial":
                com.append(r)
            lines.append(f"| {r['name']}{'' if group == 'commercial' else ' (not in the correlation)'} | {r['n_colon']} | "
                         f"{r['esg_colon']:.3f} | {r['claims_colon']:.1%} | {r['esg_all']:.3f} | {r['pairs']} | "
                         f"{r['natural_esg']:.3f} | {r['found']:.1%} | {r['false_pos']:.1%} |")
    lines.append("")
    if len(com) >= 4:
        lines += reading(com)
    else:
        lines.append("Fewer than four commercial models have both runs: no correlation is computed.")
    Path(args.out).write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
