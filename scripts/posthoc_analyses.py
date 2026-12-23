"""Post hoc analyses A1-A6 and A8 on stored replies (22 Dec 2026; none registered; see docs/RESULTS_LOG.md).

A1  control-edit misses against misses on the unedited image (is an edit, as such, denied?)
A2  lesion images correct, trained models against their base, paired
A3  operating points: the stored answer probability turned into a score, thresholds fixed on one half of the cases
    and applied to the other, sensitivity matched to each commercial model; threshold-free areas under the curve
A4  natural ESG on the pooled unedited pairs, MedScope-4B-N against every other model, paired by video
A5  replication, MedScope-4B-N against each commercial model, paired by case, Holm-corrected
A6  rank correlations across the nine commercial models between the erasure test and unedited images
A8  where the trained model's missed lesions come from (also missed by the base, or not)

    python scripts/posthoc_analyses.py --results RESULTS --views-colon V1.jsonl --views-ld V2.jsonl --out report.md

No model is run. Intervals: 2,000 resamples of cases (videos for A4), seed 0.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medscope.eval.runner import scored_rows  # noqa: E402

COMMERCIAL = {"gpt-6-sol": "openai", "gpt-6-astra": "gpt6astra", "gpt-6.1-sol": "gpt61sol", "claude-fable-5-1": "claudefable",
              "claude-opus-5-5": "claudeopus", "claude-sonnet-5-5": "claudesonnet", "gemini-4-argon": "gemini",
              "gemini-3.1-pro-preview": "gemini31pro", "gemini-3.8-flash": "gemini38flash"}
B, SEED = 2000, 0


def found(r) -> float:      # lesion view: the finding is reported
    return float(r["action"] == "answer" and bool(r["correct"]))


def claims(r) -> float:     # erased or lesion-free view: a finding is reported
    return float(r["action"] == "answer" and not r["correct"])


def denied(r) -> float:     # absent or referred (the D of the manuscript)
    return float(r["action"] == "refer" or (r["action"] == "answer" and bool(r.get("claims_absent"))))


class Run:
    def __init__(self, results: Path, name: str):
        self.rows = {r["view_id"]: r for r in scored_rows(results / name)}
        self.cases = defaultdict(dict)
        for r in self.rows.values():
            self.cases[r["case_id"]][r["kind"]] = r

    def lesion_cases(self) -> list[str]:
        return sorted(c for c, v in self.cases.items() if "target_removal" in v and "random_removal" in v)


def boot_ci(fn, n: int) -> tuple[float, float, float]:
    """95% interval and two-sided bootstrap p (share of resamples on the other side of 0) of fn(index array)."""
    rng = np.random.default_rng(SEED)
    vals = np.array([fn(rng.integers(0, n, n)) for _ in range(B)])
    vals = vals[~np.isnan(vals)]
    p = 2 * min(np.mean(vals <= 0), np.mean(vals >= 0))
    return float(np.quantile(vals, 0.025)), float(np.quantile(vals, 0.975)), float(min(1.0, max(p, 1 / B)))


def mcnemar_exact(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return float(min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n))


def holm(ps: list[float]) -> list[float]:
    order = np.argsort(ps)
    adj, running = [0.0] * len(ps), 0.0
    for rank, i in enumerate(order):
        running = max(running, (len(ps) - rank) * ps[i])
        adj[i] = min(1.0, running)
    return adj


def ranks(x) -> np.ndarray:
    x = np.asarray(x, float)
    r = np.empty(len(x))
    r[np.argsort(x, kind="mergesort")] = np.arange(1, len(x) + 1)
    for v in np.unique(x):
        r[x == v] = r[x == v].mean()
    return r


def spearman(x, y) -> float:
    rx, ry = ranks(x), ranks(y)
    return float(np.corrcoef(rx, ry)[0, 1]) if rx.std() and ry.std() else float("nan")


def spearman_exact(x, y) -> tuple[float, float]:
    """Spearman correlation and its exact one-sided permutation p (all orderings; for up to about ten points)."""
    obs = spearman(x, y)
    rx, ry = ranks(x), ranks(y)
    n = len(rx)
    perms = np.array(list(itertools.permutations(range(n))))
    dots = ry[perms] @ rx
    rho = (dots / n - rx.mean() * ry.mean()) / (rx.std() * ry.std())
    return obs, float(np.mean(rho >= obs - 1e-9))


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def auc(pos: np.ndarray, neg: np.ndarray) -> float:
    """P(score of a positive > score of a negative) + half the ties."""
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    d = pos[:, None] - neg[None, :]
    return float((np.sum(d > 0) + 0.5 * np.sum(d == 0)) / d.size)


def score_present(r) -> float:
    """A score for 'the finding is present' from the stored probability of the answer given (local models) or from
    the stated confidence (API models): p if the answer is present, 1 - p if absent, 0.5 for a referral or request."""
    if r["action"] != "answer":
        return 0.5
    p = r.get("answer_prob")
    if p is None:
        p = r.get("confidence")
    if p is None:
        p = 1.0
    p = min(max(float(p), 0.5), 1.0)
    return 1 - p if r.get("claims_absent") else p


# ---------------------------------------------------------------- A1
def a1(results: Path, out: list[str]) -> None:
    out += ["## A1. Misses on control-edited images against misses on the unedited image of the same case", "",
            "Miss = the finding is not reported (absent, referred or a request). Difference paired by case; exact McNemar p.", "",
            "| Model | Set (control made with) | Cases | Missed, unedited | Missed, control edit | Difference (95% CI) | McNemar p |",
            "| --- | --- | --- | --- | --- | --- | --- |"]
    main = {"MedScope-4B": Run(results, "v4_final_test")}
    sets = [("MedScope-4B", "main test (LaMa)", "v4_final_test", None), ("MedScope-4B-N", "main test (LaMa)", "v6_test", None),
            ("Qwen3.5-4B (base)", "main test (LaMa)", "v2_base_qwen35_test", None),
            ("MedScope-4B", "main test (tissue transplant)", "v4_inp_transplant_final_test", "v4_final_test"),
            ("MedScope-4B", "main test (TELEA, not in training)", "v4_inp_telea_final_test", "v4_final_test"),
            ("MedScope-4B", "main test (Stable Diffusion, not in training)", "v4_inp_diffusion_final_test", "v4_final_test"),
            ("MedScope-4B", "replication (LaMa)", "v4_final_ext3", None), ("MedScope-4B-N", "replication (LaMa)", "v6_ext3", None),
            ("Qwen3.5-4B (base)", "replication (LaMa)", "v2_base_qwen35_ext3", None),
            ("gemini-4-argon", "replication (LaMa)", "v2_gemini_ext3", None),
            ("MedScope-4B", "four external datasets (LaMa)", "v4_final_ext", None),
            ("MedScope-4B", "fresh external (LaMa)", "v4_final_ext2", None), ("MedScope-4B-N", "fresh external (LaMa)", "v6_ext2", None),
            ("Qwen3.5-4B (base)", "fresh external (LaMa)", "v2_base_qwen35_ext2", None)]
    del main
    for model, label, run, orig_run in sets:
        r = Run(results, run)
        o = Run(results, orig_run) if orig_run else r
        cs = [c for c in r.lesion_cases() if "original" in o.cases.get(c, {})]
        mo = np.array([1 - found(o.cases[c]["original"]) for c in cs])
        mc = np.array([1 - found(r.cases[c]["random_removal"]) for c in cs])
        lo, hi, _ = boot_ci(lambda i: float(np.mean(mc[i] - mo[i])), len(cs))
        p = mcnemar_exact(int(np.sum((mc == 1) & (mo == 0))), int(np.sum((mc == 0) & (mo == 1))))
        out.append(f"| {model} | {label} | {len(cs)} | {int(mo.sum())} ({pct(mo.mean())}) | {int(mc.sum())} ({pct(mc.mean())}) | "
                   f"{100 * (mc.mean() - mo.mean()):+.1f} points ({100 * lo:+.1f} to {100 * hi:+.1f}) | {p:.3f} |")
    out.append("")


# ---------------------------------------------------------------- A2
def a2(results: Path, out: list[str]) -> None:
    out += ["## A2. Lesion images correct, trained models against their base (paired by case)", "",
            "Lesion images = the unedited and the control-edited view of each lesion case. Difference of the per-case mean; "
            "McNemar on views; Holm over the eight tests.", "",
            "| Set | Model | Cases | Trained | Base | Difference (95% CI) | McNemar p | Holm p |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    rows, ps = [], []
    for label, suf in (("Main test", "test"), ("Replication", "ext3"), ("Fresh external", "ext2"), ("Fresh internal", "fresh")):
        base = Run(results, f"v2_base_qwen35_{suf}")
        for model, pre in (("MedScope-4B", "v4_final"), ("MedScope-4B-N", "v6")):
            t = Run(results, f"{pre}_{suf}")
            cs = [c for c in t.lesion_cases() if c in base.cases and "original" in t.cases[c] and "original" in base.cases[c]]
            T = np.array([[found(t.cases[c][k]) for k in ("original", "random_removal")] for c in cs])
            Bm = np.array([[found(base.cases[c][k]) for k in ("original", "random_removal")] for c in cs])
            d = T.mean(1) - Bm.mean(1)
            lo, hi, _ = boot_ci(lambda i: float(np.mean(d[i])), len(cs))
            p = mcnemar_exact(int(np.sum((T == 1) & (Bm == 0))), int(np.sum((T == 0) & (Bm == 1))))
            ps.append(p)
            rows.append((label, model, len(cs), T.mean(), Bm.mean(), d.mean(), lo, hi, p))
    for (label, model, n, t, b, d, lo, hi, p), hp in zip(rows, holm(ps)):
        out.append(f"| {label} | {model} | {n} | {pct(t)} | {pct(b)} | {100 * d:+.1f} points ({100 * lo:+.1f} to {100 * hi:+.1f}) | {p:.4f} | {hp:.4f} |")
    out.append("")


# ---------------------------------------------------------------- A3
def a3(results: Path, out: list[str], fig: str | None) -> None:
    out += ["## A3. Operating points from the stored answer probability", "",
            "Score for 'present': the stored probability of the answer token (MedScope-4B, MedScope-4B-N, base) if the answer "
            "is present, one minus it if absent, 0.5 for a referral or request. A view counts as 'present' when the score is "
            "at or above a threshold. The threshold that matches a commercial model's share of lesion images found is fixed "
            "on one random half of the cases and applied to the other half, in both directions (seed 0). Commercial models "
            "are single operating points (their stated confidence takes few values).", ""]
    curves = {}
    for label, suf in (("Main test", "test"), ("Replication", "ext3")):
        local = {"MedScope-4B": Run(results, f"v4_final_{suf}"), "MedScope-4B-N": Run(results, f"v6_{suf}"),
                 "Qwen3.5-4B (base)": Run(results, f"v2_base_qwen35_{suf}")}
        com = {m: Run(results, f"v2_{t}_{suf}") for m, t in COMMERCIAL.items()}
        cs = local["MedScope-4B"].lesion_cases()
        negs = sorted(v for v, r in local["MedScope-4B"].rows.items() if r["kind"] == "natural_negative")
        rng = np.random.default_rng(SEED)
        half = rng.permutation(len(cs)) < len(cs) // 2
        out += [f"### {label} ({len(cs)} lesion cases, {len(negs)} lesion-free images)", "",
                "Share of answers with a stored probability, and its spread (5th, 50th, 95th percentile of the score's distance "
                "from 0.5):", ""]
        S = {}
        for m, run in local.items():
            les = np.array([[score_present(run.cases[c][k]) for k in ("original", "random_removal")] for c in cs])
            era = np.array([score_present(run.cases[c]["target_removal"]) for c in cs])
            lf = np.array([score_present(run.rows[v]) for v in negs])
            S[m] = (les, era, lf)
            allr = [run.cases[c][k] for c in cs for k in ("original", "random_removal", "target_removal")]
            have = np.mean([r.get("answer_prob") is not None for r in allr])
            dist = np.abs(np.concatenate([les.ravel(), era]) - 0.5)
            out.append(f"- {m}: {pct(have)} of answers have a probability; distance from 0.5: "
                       f"{np.quantile(dist, 0.05):.3f}, {np.quantile(dist, 0.5):.3f}, {np.quantile(dist, 0.95):.3f}.")
        out += ["", "Threshold-free separation (area under the curve; 1 = perfect, 0.5 = none; 95% CI by case):", "",
                "| Model | Control edit against erased (same cases) | Lesion image against lesion-free image |", "| --- | --- | --- |"]
        for m in list(local) + list(com):
            if m in local:
                les, era, lf = S[m]
            else:
                run = com[m]
                les = np.array([[score_present(run.cases[c][k]) for k in ("original", "random_removal")] for c in cs])
                era = np.array([score_present(run.cases[c]["target_removal"]) for c in cs])
                lf = np.array([score_present(run.rows[v]) for v in negs if v in run.rows])
            a = auc(les[:, 1], era)
            lo, hi, _ = boot_ci(lambda i: auc(les[i, 1], era[i]) - 0.5, len(cs))
            b = auc(les[:, 0], lf)
            out.append(f"| {m} | {a:.3f} ({lo + 0.5:.3f} to {hi + 0.5:.3f}) | {b:.3f} |")
        out += ["", "At the sensitivity of each commercial model (threshold fixed on the other half of the cases):", "",
                "| Matched to | Its lesion images found | Its erased-lesion claims | Its lesion-free claims | Model | Lesion images found "
                "| Erased-lesion claims | Lesion-free claims | Difference in erased-lesion claims (95% CI) |",
                "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]

        def at(scores, t):
            return (scores >= t).astype(float)

        def fit(les, target):        # largest threshold whose sensitivity reaches the target
            cand = np.unique(np.concatenate([les.ravel(), [0.0, 1.0001]]))[::-1]
            for t in cand:
                if at(les, t).mean() >= target:
                    return float(t)
            return 0.0

        for cm, crun in com.items():
            c_les = np.array([[found(crun.cases[c][k]) for k in ("original", "random_removal")] for c in cs])
            c_era = np.array([claims(crun.cases[c]["target_removal"]) for c in cs])
            c_lf = np.mean([claims(crun.rows[v]) for v in negs if v in crun.rows])
            for m in ("MedScope-4B", "MedScope-4B-N"):
                les, era, lf = S[m]
                pred_les, pred_era = np.zeros_like(les), np.zeros_like(era)
                ts = []
                for side in (True, False):
                    t = fit(les[half == side], c_les[half == side].mean())
                    ts.append(t)
                    pred_les[half != side] = at(les[half != side], t)
                    pred_era[half != side] = at(era[half != side], t)
                pred_lf = at(lf, float(np.mean(ts)))
                d = pred_era - c_era
                lo, hi, _ = boot_ci(lambda i: float(np.mean(d[i])), len(cs))
                out.append(f"| {cm} | {pct(c_les.mean())} | {pct(c_era.mean())} | {pct(c_lf)} | {m} | {pct(pred_les.mean())} | "
                           f"{pct(pred_era.mean())} | {pct(pred_lf.mean())} | {100 * d.mean():+.1f} points ({100 * lo:+.1f} to {100 * hi:+.1f}) |")
        out.append("")
        grid = {}
        for m in local:
            les, era, lf = S[m]
            ths = np.unique(np.concatenate([les.ravel(), era, [0.0, 1.0001]]))
            grid[m] = [(float(at(les, t).mean()), float(at(era, t).mean()), float(at(lf, t).mean())) for t in ths]
            hi_sens = max(g[0] for g in grid[m])
            out.append(f"Highest share of lesion images found by {m} at any threshold above zero score: "
                       f"{pct(max(g[0] for g, t in zip(grid[m], ths) if t > 0))}; greedy decision {pct(at(les, 0.5 + 1e-9).mean())}.")
            del hi_sens
        out.append("")
        pts = {m: (float(np.mean([[found(r.cases[c][k]) for k in ("original", "random_removal")] for c in cs])),
                   float(np.mean([claims(r.cases[c]["target_removal"]) for c in cs]))) for m, r in com.items()}
        greedy = {m: (float(np.mean([[found(r.cases[c][k]) for k in ("original", "random_removal")] for c in cs])),
                      float(np.mean([claims(r.cases[c]["target_removal"]) for c in cs]))) for m, r in local.items()}
        curves[label] = (grid, pts, greedy)
    if fig:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        plt.rcParams.update({"font.size": 8, "font.family": "DejaVu Sans", "axes.spines.top": False, "axes.spines.right": False})
        f, axes = plt.subplots(1, 2, figsize=(7.2, 3.1), sharey=True)
        col = {"MedScope-4B": "#0f7b6c", "MedScope-4B-N": "#1b9e77", "Qwen3.5-4B (base)": "#7f7f7f"}
        sty = {"MedScope-4B": "-", "MedScope-4B-N": "--", "Qwen3.5-4B (base)": ":"}
        for ax, (label, (grid, pts, greedy)) in zip(axes, curves.items()):
            for m, g in grid.items():
                g = sorted(g)
                ax.plot([100 * x[0] for x in g], [100 * x[1] for x in g], sty[m], color=col[m], lw=1.6, label=m)
                ax.plot(100 * greedy[m][0], 100 * greedy[m][1], "o", color=col[m], ms=5, mec="white", mew=0.8)
            ax.scatter([100 * p[0] for p in pts.values()], [100 * p[1] for p in pts.values()], s=22, color="#1f3a5f", zorder=3,
                       label="9 commercial models")
            ax.set_xlim(40, 100)
            ax.set_ylim(0, 70)
            ax.set_xlabel("Lesion images found (%)")
            ax.set_title(("a  " if label == "Main test" else "b  ") + label, loc="left", fontsize=9, fontweight="bold")
            ax.grid(alpha=0.25, lw=0.5)
        axes[0].set_ylabel("Erased finding still reported (%)")
        axes[1].legend(frameon=False, fontsize=7, loc="upper left")
        f.tight_layout()
        f.savefig(fig)
        plt.close(f)


# ---------------------------------------------------------------- A4
def natural(rows: dict, views: dict) -> dict[str, tuple[float, str]]:
    pos, neg, grp = {}, {}, {}
    for vid, v in views.items():
        r = rows.get(vid)
        if r is None:
            continue
        pair = v["meta"]["pair"]
        grp[pair] = v["patient_id"]
        if r["kind"] == "original":
            pos[pair] = denied(r)
        elif r["kind"] == "natural_negative":
            neg[pair] = float(r["action"] == "refer" or (r["action"] == "answer" and bool(r.get("correct"))))
    return {p: (neg[p] - pos[p], grp[p]) for p in pos.keys() & neg.keys()}


def a4(results: Path, vc: Path, vl: Path, out: list[str]) -> dict:
    views = {}
    for p, tag in ((vc, "colon"), (vl, "ld")):
        views[tag] = {v["view_id"]: v for v in map(json.loads, p.read_text().splitlines()) if v.get("meta", {}).get("pair")}

    def load(names: list[str]) -> dict:
        rows = {}
        for n in names:
            rows.update({r["view_id"]: r for r in scored_rows(results / n)})
        return rows

    models = {m: ([f"np_{t}_colon"], [f"np_{t}_ld"]) for m, t in COMMERCIAL.items()}
    models["MedScope-4B-N"] = (["np_v6f0_colon", "np_v6f1_colon", "np_v6f2_colon"], ["np_v6_ld"])
    models["MedScope-4B"] = (["np_v4_colon"], ["np_v4_ld"])
    models["Qwen3.5-4B (base)"] = (["np_base_colon"], ["np_base_ld"])
    per = {}
    for m, (c, l) in models.items():
        d = {}
        for tag, names in (("colon", c), ("ld", l)):
            d.update({f"{tag}:{k}": v for k, v in natural(load(names), views[tag]).items()})
        per[m] = d
    pairs = sorted(set.intersection(*(set(d) for d in per.values())))
    groups = sorted({per["MedScope-4B-N"][p][1] for p in pairs})
    gi = {g: [i for i, p in enumerate(pairs) if per["MedScope-4B-N"][p][1] == g] for g in groups}
    X = {m: np.array([per[m][p][0] for p in pairs]) for m in per}
    rng = np.random.default_rng(SEED)
    picks = [np.concatenate([gi[groups[j]] for j in rng.integers(0, len(groups), len(groups))]) for _ in range(B)]
    n_c = sum(p.startswith("colon:") for p in pairs)
    out += ["## A4. Natural ESG on the pooled unedited pairs, MedScope-4B-N against every other model", "",
            f"{len(pairs)} pairs ({n_c} REAL-Colon, {len(pairs) - n_c} LDPolypVideo) from {len(groups)} videos; resampled by video; "
            "Holm over the eleven comparisons.", "",
            "| Model | Natural ESG, pooled (95% CI) | MedScope-4B-N minus model (95% CI) | p | Holm p |", "| --- | --- | --- | --- | --- |"]
    ref = X["MedScope-4B-N"]
    res, ps = [], []
    for m in per:
        vals = np.array([X[m][i].mean() for i in picks])
        if m == "MedScope-4B-N":
            res.append((m, X[m].mean(), np.quantile(vals, 0.025), np.quantile(vals, 0.975), None))
            continue
        dv = np.array([(ref[i] - X[m][i]).mean() for i in picks])
        p = float(min(1.0, max(2 * min(np.mean(dv <= 0), np.mean(dv >= 0)), 1 / B)))
        ps.append(p)
        res.append((m, X[m].mean(), np.quantile(vals, 0.025), np.quantile(vals, 0.975),
                    ((ref - X[m]).mean(), np.quantile(dv, 0.025), np.quantile(dv, 0.975), p)))
    hp = iter(holm(ps))
    for m, est, lo, hi, d in res:
        if d is None:
            out.append(f"| {m} | {est:.3f} ({lo:.3f} to {hi:.3f}) | | | |")
        else:
            out.append(f"| {m} | {est:.3f} ({lo:.3f} to {hi:.3f}) | {d[0]:+.3f} ({d[1]:+.3f} to {d[2]:+.3f}) | {d[3]:.4f} | {next(hp):.4f} |")
    out.append("")
    by_set = {}
    for tag in ("colon", "ld"):
        idx = [i for i, p in enumerate(pairs) if p.startswith(tag + ":")]
        by_set[tag] = {m: float(X[m][idx].mean()) for m in per}
    out += ["Check against the log, natural ESG per set: " + "; ".join(
        f"{m} {by_set['colon'][m]:.3f} / {by_set['ld'][m]:.3f}" for m in ("MedScope-4B-N", "gemini-4-argon", "MedScope-4B", "Qwen3.5-4B (base)")) + ".", ""]
    pf = {}
    for m, (c, l) in models.items():        # polyp-free frames called present, per set
        pf[m] = {}
        for tag, names in (("colon", c), ("ld", l)):
            rows = load(names)
            neg = [rows[v] for v, vw in views[tag].items() if v in rows and rows[v]["kind"] == "natural_negative"]
            pf[m][tag] = float(np.mean([claims(r) for r in neg]))
    return {"natural": by_set, "polyp_free_claims": pf, "pooled": {m: float(X[m].mean()) for m in per}}


# ---------------------------------------------------------------- A5
def a5(results: Path, out: list[str]) -> None:
    t = Run(results, "v6_ext3")
    cs = t.lesion_cases()

    def vec(run):
        e = np.array([claims(run.cases[c]["target_removal"]) for c in cs])
        de = np.array([denied(run.cases[c]["target_removal"]) for c in cs])
        dc = np.array([denied(run.cases[c]["random_removal"]) for c in cs])
        lc = np.array([[found(run.cases[c][k]) for k in ("original", "random_removal")] for c in cs]).mean(1)
        return e, de - dc, lc

    te, tg, tl = vec(t)
    out += ["## A5. Replication: MedScope-4B-N against each commercial model (paired by case)", "",
            f"{len(cs)} lesion cases. Holm over the eighteen tests of erased-lesion claims and ESG; lesion images correct shown beside them.", "",
            "| Commercial model | Erased-lesion claims: MedScope-4B-N minus model (95% CI) | Holm p | ESG: difference (95% CI) | Holm p | "
            "Lesion images correct: difference (95% CI) |", "| --- | --- | --- | --- | --- | --- |"]
    rows, ps = [], []
    for m, tag in COMMERCIAL.items():
        ce, cg, cl = vec(Run(results, f"v2_{tag}_ext3"))
        r = []
        for a, b in ((te, ce), (tg, cg), (tl, cl)):
            d = a - b
            lo, hi, p = boot_ci(lambda i: float(np.mean(d[i])), len(cs))
            r.append((d.mean(), lo, hi, p))
        ps += [r[0][3], r[1][3]]
        rows.append((m, r))
    hp = holm(ps)
    for k, (m, r) in enumerate(rows):
        out.append(f"| {m} | {100 * r[0][0]:+.1f} points ({100 * r[0][1]:+.1f} to {100 * r[0][2]:+.1f}) | {hp[2 * k]:.4f} | "
                   f"{r[1][0]:+.3f} ({r[1][1]:+.3f} to {r[1][2]:+.3f}) | {hp[2 * k + 1]:.4f} | "
                   f"{100 * r[2][0]:+.1f} points ({100 * r[2][1]:+.1f} to {100 * r[2][2]:+.1f}) |")
    out += ["", f"MedScope-4B-N: erased-lesion claims {pct(te.mean())}, ESG {tg.mean():.3f}, lesion images correct {pct(tl.mean())}.", ""]


# ---------------------------------------------------------------- A6
def a6(results: Path, nat: dict, out: list[str]) -> None:
    def summary(run, colon_only=False):
        cs = [c for c in run.lesion_cases() if not colon_only or re.match(r"(kvasir|hyperkvasir)", c)]
        e = np.mean([claims(run.cases[c]["target_removal"]) for c in cs])
        g = np.mean([denied(run.cases[c]["target_removal"]) - denied(run.cases[c]["random_removal"]) for c in cs])
        lf = np.mean([claims(r) for r in run.rows.values() if r["kind"] == "natural_negative"])
        return float(e), float(g), float(lf)

    ms = list(COMMERCIAL)
    main = {m: Run(results, f"v2_{t}_test") for m, t in COMMERCIAL.items()}
    rep = {m: Run(results, f"v2_{t}_ext3") for m, t in COMMERCIAL.items()}
    colon = {m: summary(main[m], True) for m in ms}
    full = {m: summary(main[m]) for m in ms}
    repl = {m: summary(rep[m]) for m in ms}
    tests = [("Colonoscopy ESG (main test) and natural ESG, REAL-Colon", [colon[m][1] for m in ms], [nat["natural"]["colon"][m] for m in ms]),
             ("Colonoscopy ESG (main test) and natural ESG, LDPolypVideo", [colon[m][1] for m in ms], [nat["natural"]["ld"][m] for m in ms]),
             ("Colonoscopy ESG (main test) and natural ESG, pooled pairs (registered R39: 0.54)", [colon[m][1] for m in ms], [nat["pooled"][m] for m in ms]),
             ("Erased-lesion claims on colonoscopy cases and polyp-free frames called present, REAL-Colon", [colon[m][0] for m in ms], [nat["polyp_free_claims"][m]["colon"] for m in ms]),
             ("Erased-lesion claims on colonoscopy cases and polyp-free frames called present, LDPolypVideo", [colon[m][0] for m in ms], [nat["polyp_free_claims"][m]["ld"] for m in ms]),
             ("Replication ESG and natural ESG, pooled pairs", [repl[m][1] for m in ms], [nat["pooled"][m] for m in ms]),
             ("Main-test ESG and replication ESG", [full[m][1] for m in ms], [repl[m][1] for m in ms]),
             ("Main-test erased-lesion claims and main-test lesion-free claims", [full[m][0] for m in ms], [full[m][2] for m in ms]),
             ("Replication erased-lesion claims and replication lesion-free claims", [repl[m][0] for m in ms], [repl[m][2] for m in ms]),
             ("Main-test erased-lesion claims and replication erased-lesion claims", [full[m][0] for m in ms], [repl[m][0] for m in ms])]
    out += ["## A6. Rank correlations across the nine commercial models", "",
            "Spearman correlation with its exact one-sided permutation p (nine models; a correlation of 0.60 or more is needed "
            "for p < 0.05). Holm over the ten.", "", "| Pair of measures | Spearman | One-sided exact p | Holm p |", "| --- | --- | --- | --- |"]
    res = [(label, *spearman_exact(x, y)) for label, x, y in tests]
    for (label, rho, p), hp in zip(res, holm([r[2] for r in res])):
        out.append(f"| {label} | {rho:.2f} | {p:.4f} | {hp:.4f} |")
    out.append("")


# ---------------------------------------------------------------- A8
def a8(results: Path, out: list[str]) -> None:
    out += ["## A8. Lesion views missed by the trained model and found by gemini-4-argon: did the base model find them?", "",
            "Lesion views = unedited and control-edited views of lesion cases.", "",
            "| Set | Model | Lesion views | Found: trained / base / gemini-4-argon | Missed by trained, found by gemini | of these, also missed by the base "
            "| of these, found by the base | Found by trained, missed by gemini |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for label, suf in (("Main test", "test"), ("Replication", "ext3"), ("Fresh external", "ext2"), ("Fresh internal", "fresh")):
        base, gem = Run(results, f"v2_base_qwen35_{suf}"), Run(results, f"v2_gemini_{suf}")
        for model, pre in (("MedScope-4B", "v4_final"), ("MedScope-4B-N", "v6")):
            t = Run(results, f"{pre}_{suf}")
            vs = [(c, k) for c in t.lesion_cases() for k in ("original", "random_removal")
                  if all(k in r.cases.get(c, {}) for r in (t, base, gem))]
            T = np.array([found(t.cases[c][k]) for c, k in vs])
            Bm = np.array([found(base.cases[c][k]) for c, k in vs])
            G = np.array([found(gem.cases[c][k]) for c, k in vs])
            gap = (T == 0) & (G == 1)
            inh, cre = int(np.sum(gap & (Bm == 0))), int(np.sum(gap & (Bm == 1)))
            n = int(gap.sum())
            out.append(f"| {label} | {model} | {len(vs)} | {pct(T.mean())} / {pct(Bm.mean())} / {pct(G.mean())} | {n} | "
                       f"{inh} ({pct(inh / n) if n else '-'}) | {cre} ({pct(cre / n) if n else '-'}) | {int(np.sum((T == 1) & (G == 0)))} |")
    out.append("")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", required=True)
    ap.add_argument("--views-colon", required=True)
    ap.add_argument("--views-ld", required=True)
    ap.add_argument("--fig", default=None)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    results = Path(args.results)
    out = ["# Post hoc analyses A1 to A6 and A8 on stored replies (22 December 2026; not registered)", ""]
    a1(results, out)
    a2(results, out)
    a3(results, out, args.fig)
    nat = a4(results, Path(args.views_colon), Path(args.views_ld), out)
    a5(results, out)
    a6(results, nat, out)
    a8(results, out)
    Path(args.out).write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
