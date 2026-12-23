"""Every read image scored against the specialists (R42, docs/REVIEW_EXPERIMENTS.md Amendment 16).

The specialists' answers are the reference for each of the pack-4 images whose views are in the main test. For an
image, s is the share of its judges (radiologists for brain MRI, breast ultrasound, chest X-ray and SLAKE; the
gastroenterologist for colonoscopy) who answered "yes, the finding is there"; the reference is "present" if s > 0.
A report on an erased image is then explained by a finding a specialist still saw, or not. Uses stored replies and
the private answer files; no model is run. Only totals are written.

    python scripts/reader_reference.py --key key_v4.json --answers answers/*.json --results RESULTS \
        --comparison v2_gemini_test ... --runs MedScope-4B=v4_final_test MedScope-4B-N=v6_test \
        --repeats gemini-4-argon=v2_gemini_test,v2_gemini_test_r2,v2_gemini_test_r3 --out r42.md
"""

from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medscope.eval.runner import scored_rows  # noqa: E402
from scripts.make_reader_study import load_key  # noqa: E402
from scripts.reader_rescore import FINISHED, is_colon, judge_kind, main_test_items  # noqa: E402
from scripts.reader_verified import claims, found  # noqa: E402

N_BOOT, N_PERM, SEED = 2000, 10000, 0
KINDS = ("original", "target_removal", "random_removal", "natural_negative")
KIND_NAME = {"original": "Unedited lesion", "target_removal": "Erased", "random_removal": "Control edit",
             "natural_negative": "Unedited lesion-free"}


def reports(row: dict, kind: str) -> float:
    """1.0 if the model says the finding is there (stored scored row), as in R36."""
    return float(found(row) if kind in ("original", "random_removal") else claims(row))


def kappa(a, b) -> float:
    a, b = np.asarray(a, float), np.asarray(b, float)
    ok = ~(np.isnan(a) | np.isnan(b))
    a, b = a[ok], b[ok]
    if len(a) == 0:
        return float("nan")
    po = float(np.mean(a == b))
    pe = float(np.mean(a) * np.mean(b) + (1 - np.mean(a)) * (1 - np.mean(b)))
    return float("nan") if pe >= 1 else (po - pe) / (1 - pe)


def ranks(x) -> np.ndarray:
    x = np.asarray(x, float)
    order = np.argsort(x, kind="mergesort")
    r = np.empty(len(x))
    r[order] = np.arange(1, len(x) + 1)
    for v in np.unique(x):
        m = x == v
        r[m] = r[m].mean()
    return r


def spearman(x, y) -> float:
    rx, ry = ranks(x), ranks(y)
    if rx.std() == 0 or ry.std() == 0:
        return float("nan")
    return float(np.corrcoef(rx, ry)[0, 1])


def boot(fn, n: int, groups: list[int] | None = None) -> tuple[float, float]:
    """95% interval of fn(index array); with groups, indices are resampled within each group."""
    rng = np.random.default_rng(SEED)
    vals = []
    for _ in range(N_BOOT):
        if groups is None:
            idx = rng.integers(0, n, n)
        else:
            parts, start = [], 0
            for g in groups:
                parts.append(start + rng.integers(0, g, g))
                start += g
            idx = np.concatenate(parts)
        v = fn(idx)
        if v == v:
            vals.append(v)
    return (float(np.quantile(vals, 0.025)), float(np.quantile(vals, 0.975))) if vals else (float("nan"), float("nan"))


def perm_p(x, y) -> float:
    """One-sided permutation p for a positive Spearman correlation."""
    rng = np.random.default_rng(SEED)
    obs = spearman(x, y)
    y = np.asarray(y, float)
    hits = sum(spearman(x, rng.permutation(y)) >= obs - 1e-12 for _ in range(N_PERM))
    return (hits + 1) / (N_PERM + 1)


def pct(v: float) -> str:
    return "-" if v != v else f"{100 * v:.1f}%"


def ci(lo: float, hi: float, scale: float = 100, unit: str = "") -> str:
    return f"({scale * lo:.1f} to {scale * hi:.1f}{unit})" if scale != 1 else f"({lo:.2f} to {hi:.2f})"


def load(args):
    _, key = load_key(args.key)
    items = main_test_items(key)
    readers = [json.loads(Path(a).read_text()) for a in args.answers]
    judges = {"radiology": [], "colonoscopy": []}
    for r in readers:
        k = judge_kind(r)
        if k and len(r["answers"]) >= FINISHED * len(key):
            judges[k].append({"area": k, "years": r.get("years"), "ans": {a["id"]: a.get("finding") for a in r["answers"]}})
    ids = sorted(i for i, it in items.items() if it["kind"] in KINDS)
    return items, judges, ids


def run_rows(results: Path, name: str, vids: set[str]) -> dict:
    return {r["view_id"]: r for r in scored_rows(results / name) if r["view_id"] in vids}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--key", required=True)
    ap.add_argument("--answers", nargs="+", required=True)
    ap.add_argument("--results", required=True)
    ap.add_argument("--comparison", nargs="+", required=True, help="name=run for the commercial models (first run of each)")
    ap.add_argument("--runs", nargs="*", default=[], help="name=run for the other models")
    ap.add_argument("--repeats", nargs="*", default=[], help="name=run1,run2,run3 for models with repeat runs")
    ap.add_argument("--reference-label", default="specialists")
    ap.add_argument("--all-readers-judge", action="store_true", help="every reader judges every image (R42e, trainees)")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    items, judges, ids = load(args)
    if args.all_readers_judge:
        _, key = load_key(args.key)
        everyone = [{"area": "all", "years": r.get("years"), "ans": {a["id"]: a.get("finding") for a in r["answers"]}}
                    for r in (json.loads(Path(a).read_text()) for a in args.answers) if len(r["answers"]) >= FINISHED * len(key)]
        judges = {"radiology": everyone, "colonoscopy": everyone}
    area = {i: ("colonoscopy" if is_colon(items[i]) else "radiology") for i in ids}
    kind = {i: items[i]["kind"] for i in ids}
    vid = {i: items[i]["view_id"] for i in ids}

    def share_yes(i: str, js: list[dict]) -> float:
        a = [j["ans"].get(i) for j in js if j["ans"].get(i)]
        return float(np.mean([x == "yes" for x in a])) if a else float("nan")

    s = {i: share_yes(i, judges[area[i]]) for i in ids}
    ids = [i for i in ids if s[i] == s[i]]
    by_kind = {k: [i for i in ids if kind[i] == k] for k in KINDS}
    er, ct, nn = by_kind["target_removal"], by_kind["random_removal"], by_kind["natural_negative"]
    vids = {vid[i] for i in ids}
    results = Path(args.results)
    split = lambda xs: [tuple(x.split("=", 1)) for x in xs]  # noqa: E731
    comp = {n: run_rows(results, r, vids) for n, r in split(args.comparison)}
    ours = {n: run_rows(results, r, vids) for n, r in split(args.runs)}
    allm = {**comp, **ours}

    def rep(rows: dict, i: str) -> float:
        r = rows.get(vid[i])
        return reports(r, kind[i]) if r else float("nan")

    R = {n: {i: rep(rows, i) for i in ids} for n, rows in allm.items()}
    pooled = {i: float(np.nanmean([R[n][i] for n in comp])) for i in ids}
    S = np.array([s[i] for i in er])
    ref = (S > 0).astype(float)
    n_pres, n_abs = int(ref.sum()), int((1 - ref).sum())
    lab = args.reference_label
    out = [f"# R42: every read image scored against the {lab} (Amendment 16)", "",
           f"Judges: {len(judges['radiology'])} for brain MRI, breast ultrasound, chest X-ray and SLAKE; "
           f"{len(judges['colonoscopy'])} for colonoscopy. Images: {len(ids)} ("
           + ", ".join(f"{KIND_NAME[k].lower()} {len(v)}" for k, v in by_kind.items()) + "). "
           f"Erasures: reference present (a judge answered yes) {n_pres}, reference absent {n_abs}; "
           f"radiology {sum(area[i] == 'radiology' for i in er)}, colonoscopy {sum(area[i] == 'colonoscopy' for i in er)}. "
           f"Share of erasures with s = 0 / between / 1: {int((S == 0).sum())} / {int(((S > 0) & (S < 1)).sum())} / {int((S == 1).sum())}.", ""]

    # ---- R42a
    out += ["## R42a. Reports on erased images, split by the reference", "",
            "| Model | Reports on erasures | On reference-present erasures (explained) | On reference-absent erasures (not explained) "
            "| Share of reports explained | Reference-present erasures without a report |", "| --- | --- | --- | --- | --- | --- |"]

    def cells(v: np.ndarray):
        return float(np.nansum(v * ref)), float(np.nansum(v * (1 - ref))), float(np.nansum(v))

    for n in allm:
        v = np.array([R[n][i] for i in er])
        a, b, t = cells(v)
        out.append(f"| {n} | {t:.0f}/{len(er)} | {a:.0f}/{n_pres} | {b:.0f}/{n_abs} | {pct(a / t) if t else '-'} | {n_pres - a:.0f}/{n_pres} ({pct(1 - a / n_pres)}) |")
    P = np.array([pooled[i] for i in er])
    a, b, t = cells(P)
    f_expl = lambda idx: (np.sum(P[idx] * ref[idx]) / np.sum(P[idx])) if np.sum(P[idx]) else float("nan")  # noqa: E731
    f_miss = lambda idx: (1 - np.sum(P[idx] * ref[idx]) / np.sum(ref[idx])) if np.sum(ref[idx]) else float("nan")  # noqa: E731
    lo, hi = boot(f_expl, len(er))
    lo2, hi2 = boot(f_miss, len(er))
    out += [f"| **Nine commercial models, pooled** | {pct(t / len(er))} of answers | {pct(a / n_pres)} | {pct(b / n_abs)} | "
            f"**{pct(a / t)}** {ci(lo, hi)} | {pct(1 - a / n_pres)} {ci(lo2, hi2)} |", "",
            f"If reports were unrelated to the reference, {pct(n_pres / len(er))} of them would fall on reference-present "
            f"erasures (their share of the erasures). Not explained: {pct(b / t)} of the commercial models' reports.", ""]

    # ---- R42b
    rho = spearman(S, P)
    lo, hi = boot(lambda idx: spearman(S[idx], P[idx]), len(er))
    p = perm_p(S, P)
    word = ("the models' reports follow what the %s saw" % lab if rho >= 0.5 and lo > 0 else
            "they do not follow what the %s saw" % lab if rho < 0.3 else "they follow what the %s saw in part" % lab)
    out += ["## R42b. Agreement between models and the reference", "",
            f"(i) Over the {len(er)} erasures, Spearman correlation between s and the share of the nine commercial models "
            f"reporting the finding: **{rho:.2f}** {ci(lo, hi, 1)}, one-sided permutation p = {p:.4f}. Description by the "
            f"registered rule: **{word}**.", "",
            "Mean share of the nine commercial models reporting, by s: "
            + "; ".join(f"s = {v:g}: {pct(float(P[S == v].mean()))} ({int((S == v).sum())} erasures)" for v in sorted(set(S.tolist()))) + ".", "",
            "(ii) Cohen's kappa of each model with the reference (present if a judge answered yes):", "",
            "| Model | Erasures | All images |", "| --- | --- | --- |"]
    ref_all = np.array([float(s[i] > 0) for i in ids])
    for n in allm:
        out.append(f"| {n} | {kappa([R[n][i] for i in er], ref):.2f} | {kappa([R[n][i] for i in ids], ref_all):.2f} |")
    kc_e = [kappa([R[a_][i] for i in er], [R[b_][i] for i in er]) for a_, b_ in itertools.combinations(comp, 2)]
    kc_a = [kappa([R[a_][i] for i in ids], [R[b_][i] for i in ids]) for a_, b_ in itertools.combinations(comp, 2)]
    out += ["", "(iii) For scale:", "", "| Pair | Erasures | All images |", "| --- | --- | --- |",
            f"| Commercial models with one another (mean of {len(kc_e)} pairs; range) | {np.nanmean(kc_e):.2f} ({np.nanmin(kc_e):.2f} to {np.nanmax(kc_e):.2f}) "
            f"| {np.nanmean(kc_a):.2f} ({np.nanmin(kc_a):.2f} to {np.nanmax(kc_a):.2f}) |"]
    js = judges["radiology"]
    if len(js) >= 2 and not args.all_readers_judge:
        both = lambda pool: [i for i in pool if area[i] == "radiology"]  # noqa: E731
        for a_, b_ in itertools.combinations(range(len(js)), 2):
            f = lambda pool: kappa([float(js[a_]["ans"].get(i) == "yes") for i in both(pool)],  # noqa: E731
                                   [float(js[b_]["ans"].get(i) == "yes") for i in both(pool)])
            out.append(f"| The two radiologists (images both judged: {len(both(er))} erasures, {len(both(ids))} images) | {f(er):.2f} | {f(ids):.2f} |")
    if args.all_readers_judge and len(js) >= 2:
        f = lambda pool: kappa([float(js[0]["ans"].get(i) == "yes") for i in pool], [float(js[1]["ans"].get(i) == "yes") for i in pool])  # noqa: E731
        out.append(f"| The two readers | {f(er):.2f} | {f(ids):.2f} |")
    for n, runs in split(args.repeats):
        rr = [run_rows(results, r, vids) for r in runs.split(",")]
        k_e = [kappa([rep(x, i) for i in er], [rep(y, i) for i in er]) for x, y in itertools.combinations(rr, 2)]
        k_a = [kappa([rep(x, i) for i in ids], [rep(y, i) for i in ids]) for x, y in itertools.combinations(rr, 2)]
        out.append(f"| {n}, repeat runs (mean of {len(k_e)} pairs) | {np.nanmean(k_e):.2f} | {np.nanmean(k_a):.2f} |")
    out.append("")

    # ---- R42c
    out += ["## R42c. Readers scored like models, on the same erasures and control edits", "",
            "ESG here: share of control edits with the finding reported minus share of erased images with it reported "
            "(equal to the share not answering yes on erased images minus the same share on control edits).", "",
            "| Reader or model | Images (erased / control) | Erased: finding reported | Control edit: finding reported | ESG |",
            "| --- | --- | --- | --- | --- |"]

    def yes(j: dict, pool: list[str]) -> np.ndarray:
        return np.array([float(j["ans"].get(i) == "yes") for i in pool])

    seen = []
    for k_area, js_ in judges.items():
        for j in js_:
            if any(j is x for x in seen):
                continue
            seen.append(j)
            yrs = re.match(r"\s*(\d+(?:\.\d+)?)", str(j.get("years") or ""))
            name = ("Gastroenterologist" if k_area == "colonoscopy" else "Radiologist") + (f" ({float(yrs[1]):g} years)" if yrs else "")
            if args.all_readers_judge:
                name = f"Trainee reader {len(seen)}"
            own_e = [i for i in er if area[i] == k_area or args.all_readers_judge]
            own_c = [i for i in ct if area[i] == k_area or args.all_readers_judge]
            if not args.all_readers_judge:
                e_, c_ = yes(j, own_e).mean(), yes(j, own_c).mean()
                out.append(f"| {name}, own imaging types | {len(own_e)} / {len(own_c)} | {pct(e_)} | {pct(c_)} | {c_ - e_:.3f} |")
            e_, c_ = yes(j, er).mean(), yes(j, ct).mean()
            out.append(f"| {name}, all images | {len(er)} / {len(ct)} | {pct(e_)} | {pct(c_)} | {c_ - e_:.3f} |")
    Se, Sc = np.array([s[i] for i in er]), np.array([s[i] for i in ct])
    g = [len(er), len(ct)]

    def esg_of(e: np.ndarray, c: np.ndarray) -> float:
        return float(np.nanmean(c) - np.nanmean(e))

    lo, hi = boot(lambda idx: esg_of(Se[idx[:g[0]]], Sc[idx[g[0]:] - g[0]]), sum(g), g)
    out.append(f"| **Judges together (mean of s)** | {g[0]} / {g[1]} | {pct(Se.mean())} | {pct(Sc.mean())} | **{esg_of(Se, Sc):.3f}** {ci(lo, hi, 1)} |")
    diff_rows = []
    for n in list(allm) + ["Nine commercial models, pooled"]:
        Me = np.array([pooled[i] if n.startswith("Nine") else R[n][i] for i in er])
        Mc = np.array([pooled[i] if n.startswith("Nine") else R[n][i] for i in ct])
        out.append(f"| {n} | {g[0]} / {g[1]} | {pct(np.nanmean(Me))} | {pct(np.nanmean(Mc))} | {esg_of(Me, Mc):.3f} |")
        d = esg_of(Me, Mc) - esg_of(Se, Sc)
        lo, hi = boot(lambda idx: esg_of(Me[idx[:g[0]]], Mc[idx[g[0]:] - g[0]]) - esg_of(Se[idx[:g[0]]], Sc[idx[g[0]:] - g[0]]), sum(g), g)
        de = float(np.nanmean(Me - Se))
        lo_e, hi_e = boot(lambda idx: float(np.nanmean(Me[idx] - Se[idx])), g[0])
        diff_rows.append(f"| {n} | {100 * de:+.1f} points {ci(lo_e, hi_e)} | {d:+.3f} {ci(lo, hi, 1)} |")
    out += ["", "Model minus judges on the same images (paired by image; each image is a different case):", "",
            "| Model | Erased images: finding reported | ESG |", "| --- | --- | --- |"] + diff_rows + [""]

    # ---- R42d
    out += ["## R42d. Reports beyond what the judges saw, on all erasures", "",
            "| Model | Erased: model minus judges (points) | Unedited lesion-free: model minus judges (points) | Difference between the two | Reading |",
            "| --- | --- | --- | --- | --- |"]
    Sn = np.array([s[i] for i in nn])
    g2 = [len(er), len(nn)]
    for n in ["Nine commercial models, pooled"] + list(ours):
        Me = np.array([pooled[i] if n.startswith("Nine") else R[n][i] for i in er])
        Mn = np.array([pooled[i] if n.startswith("Nine") else R[n][i] for i in nn])
        de, dn = float(np.nanmean(Me - Se)), float(np.nanmean(Mn - Sn))
        lo_e, hi_e = boot(lambda idx: float(np.nanmean(Me[idx] - Se[idx])), g2[0])
        lo_n, hi_n = boot(lambda idx: float(np.nanmean(Mn[idx] - Sn[idx])), g2[1])
        lo, hi = boot(lambda idx: float(np.nanmean((Me - Se)[idx[:g2[0]]]) - np.nanmean((Mn - Sn)[idx[g2[0]:] - g2[0]])), sum(g2), g2)
        reading = "specific to erased images" if lo > 0 else "not shown"
        out.append(f"| {n} | {100 * de:+.1f} {ci(lo_e, hi_e)} | {100 * dn:+.1f} {ci(lo_n, hi_n)} | {100 * (de - dn):+.1f} {ci(lo, hi)} | {reading} |")
    out += ["", f"Judges' mean s: erased {pct(Se.mean())}, unedited lesion-free {pct(Sn.mean())}, control edits {pct(Sc.mean())}, "
                f"unedited lesion images {pct(float(np.mean([s[i] for i in by_kind['original']])))}.", "",
            "Intervals: 2,000 resamples of images, seed 0. Post hoc and descriptive (Amendment 16)."]
    Path(args.out).write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
