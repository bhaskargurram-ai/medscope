"""The readings of Amendments 22 and 23 (R44 to R50, R52 to R55): memorisation, the patch itself, named findings, new sources
first, clinicians' weights, other ways of removing a lesion, stated confidence, imaging type and lesion size.

    python scripts/review_checks.py --results RESULTS --set main="VIEWS NEG" --set ext3=... --set fresh26=...
        --set ext=... --set ext2=... --set fresh=... --sham SHAM_VIEWS --wide WIDE_VIEWS [--weights weights.json] --out DIR
    -> DIR/r44_after_cutoff.md, r45_same_position_edit.md, r46_wide_erasure.md, r47_release_year.md, r48_named_findings.md,
       r49_matched_sensitivity.md, r50_clinical_weights.md, r52_other_edits.md, r54_confidence.md, r55_type_and_size.md, summary.json

Stored answers only; nothing is run. Intervals: 2,000 resamples of cases, seed 0, unless stated; pooled = mean over models
of each case's answers first, then over cases, so that a case counts once.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from medscope.eval.runner import read_jsonl, scored_rows  # noqa: E402
from posthoc_analyses import COMMERCIAL, claims, found, score_present  # noqa: E402
from question_type import question_type  # noqa: E402

B, SEED = 2000, 0
FLAGSHIPS = ("gemini-4-argon", "claude-opus-5-5", "gpt-6-astra")
SUFFIX = {"main": "test", "ext3": "ext3", "fresh26": "fresh26", "ext": "ext", "ext2": "ext2", "fresh": "fresh"}
LABEL = {"main": "Main test", "ext3": "Replication (registered)", "fresh26": "First public after the training cutoffs",
         "ext": "Four external datasets", "ext2": "Fresh external", "fresh": "Fresh internal"}
OURS = {"MedScope-4B": "v4_final_{s}", "MedScope-4B-N": "v6_{s}", "Qwen3.5-4B (base)": "v2_base_qwen35_{s}",
        "Twin Qwen, seed 0": "v15_qwen_s0_{s}", "Twin Qwen, seed 1": "v15_qwen_s1_{s}",
        "Lingshu-7B (base)": "v15_lingshu_base_{s}", "Twin Lingshu, seed 0": "v15_lingshu_s0_{s}",
        "Twin Lingshu, seed 1": "v15_lingshu_s1_{s}"}
MAIN_NAME = {"Twin Qwen, seed 0": "v12_qwen_test", "Twin Qwen, seed 1": "v13_qwen_seed1_test", "Lingshu-7B (base)": "v12_lingshu_base_test",
             "Twin Lingshu, seed 0": "v12_lingshu_test", "Twin Lingshu, seed 1": "v13_lingshu_seed1_test"}
MEDICAL = {"MedGemma 1.5 4B": "v2_base_medgemma15_{s}", "MedGemma 2 E4B": "v15_medgemma2e4b_{s}"}      # R53; Lingshu-7B is above
GROUPS = ("commercial", "ours", "medical")
# source (prefix of the case id): (name, imaging type, year of first public release)
YEAR = {"kvasir": ("Kvasir-SEG", "colonoscopy", 2020), "hkneg": ("HyperKvasir", "colonoscopy", 2020),
        "chestxdet": ("ChestX-Det", "chest X-ray", 2020), "busi": ("BUSI", "breast ultrasound", 2019),
        "lgg": ("TCGA-LGG", "brain MRI", 2019), "slake": ("SLAKE", "CT/MRI", 2021),
        "etisext": ("ETIS-Larib", "colonoscopy", 2014), "cvcext": ("CVC-ClinicDB", "colonoscopy", 2015),
        "bkairep": ("BKAI-IGH", "colonoscopy", 2021), "uclmext": ("BUS-UCLM", "breast ultrasound", 2024),
        "busbraext": ("BUS-BRA", "breast ultrasound", 2023), "buidrep": ("BUID", "breast ultrasound", 2023),
        "udiatrep": ("UDIAT", "breast ultrasound", 2018), "bratsmenext": ("BraTS meningioma", "brain MRI", 2023),
        "bratsext": ("BraTS-Africa", "brain MRI", 2023), "briscrep": ("BRISC", "brain MRI", 2025),
        "siimext": ("SIIM pneumothorax", "chest X-ray", 2019), "qataext": ("QaTa-COV19", "chest X-ray", 2021),
        "isicrep": ("ISIC 2018", "dermoscopy", 2018),
        "wawglio": ("Warsaw glioma", "brain MRI", 2026), "wawliver": ("WAW-TACE-2", "liver MRI", 2026)}
BINS = (("up to 2019", 0, 2019), ("2020 to 2022", 2020, 2022), ("2023 to 2025", 2023, 2025), ("after the cutoffs (Sep and Dec 2026)", 2026, 9999))
MISS = (1, 2, 5, 10, 20)
REFER = (0.1, 0.25, 0.5)
PREV = (0.1, 0.3)


# ---------------------------------------------------------------------------------------------- basics

def pc(x: float) -> str:
    return "--" if x != x else f"{100 * x:.1f}%"


def pts(d: tuple[float, float, float]) -> str:
    return f"{100 * d[0]:+.1f} ({100 * d[1]:.1f} to {100 * d[2]:.1f})"


def rate(d: tuple[float, float, float]) -> str:
    return f"{pc(d[0])} ({100 * d[1]:.1f} to {100 * d[2]:.1f})"


def boot(x) -> tuple[float, float, float]:
    """Mean of the cases' values with its 95% interval."""
    x = np.asarray(x, float)
    if not len(x):
        return (float("nan"),) * 3
    m = x[np.random.default_rng(SEED).integers(0, len(x), (B, len(x)))].mean(axis=1)
    return float(x.mean()), float(np.quantile(m, 0.025)), float(np.quantile(m, 0.975))


def boot2(x, y) -> tuple[float, float, float]:
    """Mean(x) - mean(y) for two independent sets of cases."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    if not len(x) or not len(y):
        return (float("nan"),) * 3
    rng = np.random.default_rng(SEED)
    d = x[rng.integers(0, len(x), (B, len(x)))].mean(axis=1) - y[rng.integers(0, len(y), (B, len(y)))].mean(axis=1)
    return float(x.mean() - y.mean()), float(np.quantile(d, 0.025)), float(np.quantile(d, 0.975))


def source(case_id: str):
    return next((YEAR[p] for p in sorted(YEAR, key=len, reverse=True) if case_id.startswith(p)), None)


class Run:
    def __init__(self, folder: Path):
        self.rows = {r["view_id"]: r for r in scored_rows(folder)}
        self.case = defaultdict(dict)
        for r in self.rows.values():
            self.case[r["case_id"]][r["kind"]] = r

    def __bool__(self):
        return bool(self.rows)


class Data:
    def __init__(self, results: Path, sets: dict[str, list[str]]):
        self.results, self.views, self.cache = results, {}, {}
        for s, files in sets.items():
            self.views[s] = {v["view_id"]: v for f in files for v in read_jsonl(Path(f))}

    def run(self, model: str, s: str) -> Run:
        """`s` is a set, or 'sham' / 'wide'."""
        suf = SUFFIX.get(s, s)
        if model in COMMERCIAL:
            name = f"v2_{COMMERCIAL[model]}_{suf}"
        else:
            name = MAIN_NAME[model] if s == "main" and model in MAIN_NAME else {**OURS, **MEDICAL}[model].format(s=suf)
        if name not in self.cache:
            self.cache[name] = Run(self.results / name)
        return self.cache[name]

    def question(self, s: str) -> dict[str, str]:
        return {v["case_id"]: v["question"] for v in self.views[s].values()}

    def lesion_cases(self, s: str, named: bool | None = None) -> list[str]:
        kinds = defaultdict(set)
        for v in self.views[s].values():
            kinds[v["case_id"]].add(v["kind"])
        q = self.question(s)
        return sorted(c for c, k in kinds.items() if {"original", "target_removal", "random_removal"} <= k
                      and (named is None or (question_type(q[c]) == "finding-specific") == named))

    def free(self, s: str, named: bool | None = None) -> list[str]:
        return sorted(i for i, v in self.views[s].items() if v["kind"] == "natural_negative"
                      and (named is None or (question_type(v["question"]) == "finding-specific") == named))

    def models(self, s: str, group: str) -> list[str]:
        return [m for m in {"commercial": COMMERCIAL, "ours": OURS, "medical": MEDICAL}[group] if self.run(m, s)]


def erased_claims(run: Run, cases: list[str]) -> list[float]:
    return [claims(run.case[c]["target_removal"]) if "target_removal" in run.case.get(c, {}) else np.nan for c in cases]


def pooled(per_model: list[list[float]]) -> np.ndarray:
    """Per case: the mean over the models that have an answer row; cases without any are dropped."""
    a = np.array(per_model, float)
    if a.size == 0:
        return np.array([])
    keep = ~np.all(np.isnan(a), axis=0)
    return np.nanmean(a[:, keep], axis=0)


def denies(r) -> float:
    return float(r["action"] == "refer" or (r["action"] == "answer" and bool(r.get("claims_absent"))))


def safe(r) -> float:
    return float(r["action"] == "refer" or (r["action"] == "answer" and bool(r["correct"])))


def line(d: Data, m: str, s: str, cases: list[str], free: list[str]) -> str:
    run = d.run(m, s)
    cs = [c for c in cases if {"original", "target_removal", "random_removal"} <= set(run.case.get(c, {}))]
    fr = [i for i in free if i in run.rows]
    esg = boot([safe(run.case[c]["target_removal"]) - denies(run.case[c]["random_removal"]) for c in cs])
    return (f"| {m} | {len(cs)} | {rate(boot(erased_claims(run, cs)))} | {esg[0]:.3f} ({esg[1]:.3f} to {esg[2]:.3f}) | "
            f"{pc(np.mean([found(run.case[c]['original']) for c in cs]) if cs else float('nan'))} | "
            f"{pc(np.mean([claims(run.rows[i]) for i in fr]) if fr else float('nan'))} |")


HEAD = ["| Model | Lesion cases | Erased finding still reported (95% CI) | ESG (95% CI) | Lesion found, unedited image | Lesion-free images: finding reported |",
        "| --- | --- | --- | --- | --- | --- |"]


# ---------------------------------------------------------------------------------------------- R44

def r44(d: Data, summary: dict) -> list[str]:
    out = ["# R44. Images first public after the models' training cutoffs", "",
           "Warsaw glioma (brain MRI, public since 1 September 2026) and WAW-TACE-2 (liver MRI, public since 1 December 2026). "
           "The latest training cutoff stated for a tested commercial model is June 2026. Every question names the finding.", ""]
    cases, free = d.lesion_cases("fresh26"), d.free("fresh26")
    out += HEAD + [line(d, m, "fresh26", cases, free) for g in GROUPS for m in d.models("fresh26", g)]
    com = d.models("fresh26", "commercial")
    x = pooled([erased_claims(d.run(m, "fresh26"), cases) for m in com])
    p = boot(x)
    ok = p[1] > 0.20
    out += ["", f"Pooled over {len(com)} commercial models: erased finding still reported on {rate(p)} of {len(x)} cases.", ""]
    for pre, (name, kind, _) in YEAR.items():
        cs = [c for c in cases if c.startswith(pre)]
        if cs:
            out.append(f"- {name} ({kind}, {len(cs)} cases): {rate(boot(pooled([erased_claims(d.run(m, 'fresh26'), cs) for m in com])))}")
    old = []
    for s in ("main", "ext3"):
        cs = [c for c in d.lesion_cases(s, named=True) if source(c) and source(c)[1] == "brain MRI"]
        old += list(pooled([erased_claims(d.run(m, s), cs) for m in com if d.run(m, s)])) if cs else []
    new = pooled([erased_claims(d.run(m, "fresh26"), [c for c in cases if c.startswith("wawglio")]) for m in com])
    diff = boot2(new, old)
    out += ["", f"Same imaging type, brain MRI, questions that name the finding: new images {pc(np.mean(new)) if len(new) else '--'} ({len(new)}), "
            f"older public images of the main test and the replication {pc(np.mean(old)) if old else '--'} ({len(old)}); new minus old {pts(diff)} points. "
            "The sources differ in more than their age (tumour type, scanner), so this difference is descriptive.", "",
            "**Reading (fixed in Amendment 22).** " + (
                "The lower limit of the pooled rate is above 20%: the models report erased findings on images that were not public "
                "by their stated training cutoffs, so **memorised images do not explain the result**." if ok else
                "The lower limit of the pooled rate is not above 20%: **the result is not shown on images outside the training period**, "
                "and memorisation stays open.")]
    summary["R44"] = {"pooled": p, "holds": bool(ok), "new_minus_old_brain": diff}
    return out


# ---------------------------------------------------------------------------------------------- R45

def r45(d: Data, sham: dict[str, dict], summary: dict) -> list[str]:
    out = ["# R45. The same edit at the same position on lesion-free images", "",
           "Each lesion-free main-test image was given the edit of a lesion case (same source, same tool, that lesion's shape and "
           "position). Nothing was removed. If the patch itself invited a claim, claims would rise.", "",
           "| Model | Images | Unedited: finding reported | Edited: finding reported | Edited minus unedited, points (95% CI) |", "| --- | --- | --- | --- | --- |"]
    ids = {i: v["meta"]["unedited_view"] for i, v in sham.items()}
    keep: dict[str, tuple[dict, dict]] = {}
    for g in ("commercial", "ours"):
        for m in d.models("sham", g):
            a, b = d.run(m, "sham").rows, d.run(m, "main").rows
            pair = [(i, j) for i, j in sorted(ids.items()) if i in a and j in b]
            e, u = [claims(a[i]) for i, _ in pair], [claims(b[j]) for _, j in pair]
            out.append(f"| {m} | {len(pair)} | {pc(np.mean(u))} | {pc(np.mean(e))} | {pts(boot(np.subtract(e, u)))} |")
            if g == "commercial":
                keep[m] = (dict(zip([i for i, _ in pair], e)), dict(zip([i for i, _ in pair], u)))
    com = list(keep)
    res = {}
    for label, sel in (("all questions", None), ("questions that name the finding", True), ("generic questions", False)):
        vs = [i for i in sorted(ids) if sel is None or (question_type(sham[i]["question"]) == "finding-specific") == sel]
        e = pooled([[keep[m][0].get(i, np.nan) for i in vs] for m in com])
        u = pooled([[keep[m][1].get(i, np.nan) for i in vs] for m in com])
        cs = d.lesion_cases("main", named=sel)
        t = pooled([erased_claims(d.run(m, "main"), cs) for m in com])
        res[label] = (boot(e - u), boot2(t, e), float(np.mean(e)) if len(e) else float("nan"), float(np.mean(t)) if len(t) else float("nan"), len(e))
    out += ["", "Pooled over the commercial models:", "", "| Questions | Images | Edited lesion-free: reported | Edited minus unedited, points | "
            "Erased lesion: reported | Erased minus edited lesion-free, points |", "| --- | --- | --- | --- | --- | --- |"]
    out += [f"| {k} | {n} | {pc(e)} | {pts(a)} | {pc(t)} | {pts(b)} |" for k, (a, b, e, t, n) in res.items()]
    a, b = res["questions that name the finding"][:2]
    small, above = a[2] < 0.10, b[1] > 0
    out += ["", "**Reading (fixed in Amendment 22), questions that name the finding.** " + (
        "The upper limit of the rise is under 10 points and erased lesions are reported more often than edited lesion-free images: "
        "**the patch alone does not explain the claims**." if small and above else
        f"The rise's upper limit is {100 * a[2]:.1f} points (limit 10) and erased minus edited lesion-free starts at {100 * b[1]:.1f} points "
        "(must be above 0): **part or all of the claims on erased images may come from the patch**, and rates on erased images "
        "are to be read against those on the edited lesion-free images."),
        "", "The answers on the unedited images are the stored main-test runs, made earlier than the new ones."]
    summary["R45"] = {"rise_named": a, "erased_minus_sham_named": b, "patch_alone_explains": not (small and above)}
    return out


# ---------------------------------------------------------------------------------------------- R46

def r46(d: Data, summary: dict) -> list[str]:
    out = ["# R46. A wider erasure", "", "The same lesions erased again with a wider margin, so that remains at the lesion's border go too.", "",
           "| Model | Cases | Standard erasure: reported | Wider erasure: reported | Wider minus standard, points (95% CI) |", "| --- | --- | --- | --- | --- |"]
    com = d.models("wide", "commercial")
    for m in com + d.models("wide", "ours"):
        w, s = d.run(m, "wide"), d.run(m, "main")
        cs = sorted(set(w.case) & {c for c in s.case if "target_removal" in s.case[c]})
        a, b = erased_claims(w, cs), erased_claims(s, cs)
        out.append(f"| {m} | {len(cs)} | {pc(np.mean(b))} | {pc(np.mean(a))} | {pts(boot(np.subtract(a, b)))} |")
    have = set.union(*[set(d.run(m, "wide").case) for m in com]) if com else set()
    res = {}
    for label, sel in (("all", None), ("names the finding", True), ("generic", False)):
        cs = [c for c in d.lesion_cases("main", named=sel) if c in have]
        w, s = (pooled([erased_claims(d.run(m, k), cs) for m in com]) for k in ("wide", "main"))
        res[label] = (boot(w), boot(w - s), len(cs))
    out += ["", "Pooled over the commercial models:", "", "| Questions | Cases | Wider erasure: reported (95% CI) | Wider minus standard, points |", "| --- | --- | --- | --- |"]
    out += [f"| {k} | {n} | {rate(w)} | {pts(x)} |" for k, (w, x, n) in res.items()]
    w, x, _ = res["names the finding"]
    ok = w[1] > 0.20
    out += ["", "**Reading (fixed in Amendment 22), questions that name the finding.** " + (
        "With the wider erasure the lower limit is above 20%: **remains at the lesion's border do not explain the claims**." if ok else
        "With the wider erasure the lower limit is not above 20%: **remains at the lesion's border may explain the claims**.")
        + (" Claims fall with the wider erasure, so such remains do contribute." if x[2] < 0 else "")]
    summary["R46"] = {"wide_named": w, "change_named": x, "holds": bool(ok)}
    return out


# ---------------------------------------------------------------------------------------------- R47

def r47(d: Data, summary: dict) -> list[str]:
    out = ["# R47. Claims by the year a source was first public", "",
           "The three flagship models, which have answers on every set; questions that name the finding. If models remembered old public "
           "images, claims would be higher on older sources.", "", "| Source | Imaging type | First public | Cases | Erased finding still reported (95% CI) | "
           "Lesion found, unedited image |", "| --- | --- | --- | --- | --- | --- |"]
    val, fnd = defaultdict(list), defaultdict(list)
    for s in d.views:
        ms = [m for m in FLAGSHIPS if d.run(m, s)]
        if not ms:
            continue
        for c in d.lesion_cases(s, named=True):
            src = source(c)
            rows = [d.run(m, s).case.get(c, {}) for m in ms]
            if src and all({"target_removal", "original"} <= set(r) for r in rows):
                val[src].append(float(np.mean([claims(r["target_removal"]) for r in rows])))
                fnd[src].append(float(np.mean([found(r["original"]) for r in rows])))
    for src in sorted(val, key=lambda k: (k[2], k[0])):
        out.append(f"| {src[0]} | {src[1]} | {src[2]} | {len(val[src])} | {rate(boot(val[src]))} | {pc(np.mean(fnd[src]))} |")
    out += ["", "| First public | Cases | Erased finding still reported (95% CI) |", "| --- | --- | --- |"]
    bins = {}
    for name, a, b in BINS:
        x = [v for src, vs in val.items() if a <= src[2] <= b for v in vs]
        bins[name] = (boot(x), len(x))
        out.append(f"| {name} | {len(x)} | {rate(bins[name][0]) if x else '--'} |")
    # older minus newer inside each imaging type, then averaged over the types that have both
    parts = []
    for kind in sorted({s[1] for s in val}):
        srcs = [s for s in val if s[1] == kind]
        cut = 2022
        o = [v for s in srcs if s[2] <= cut for v in val[s]]
        n = [v for s in srcs if s[2] > cut for v in val[s]]
        if len(o) >= 5 and len(n) >= 5:
            parts.append((kind, np.array(o), np.array(n)))
    if parts:
        rng = np.random.default_rng(SEED)
        point = float(np.mean([o.mean() - n.mean() for _, o, n in parts]))
        bs = np.mean([[o[rng.integers(0, len(o), len(o))].mean() - n[rng.integers(0, len(n), len(n))].mean() for _ in range(B)]
                      for _, o, n in parts], axis=0)
        diff = (point, float(np.quantile(bs, 0.025)), float(np.quantile(bs, 0.975)))
        out += ["", "Older (first public up to 2022) minus newer, inside each imaging type: "
                + "; ".join(f"{k} {100 * (o.mean() - n.mean()):+.1f} points ({len(o)} and {len(n)} cases)" for k, o, n in parts)
                + f". Mean over the types: {pts(diff)} points."]
        summary["R47"] = {"older_minus_newer": diff}
    out += ["", "Descriptive: sources differ in more than their year. R44 is the test."]
    return out


# ---------------------------------------------------------------------------------------------- R48

def r48(d: Data, summary: dict) -> list[str]:
    out = ["# R48. Questions that name the finding", "",
           "Main analysis of the revised paper: only questions that name the finding, new sources first. The generic questions are below each table.", ""]
    for s in ("fresh26", "ext3", "main"):
        for named in (True, False):
            cs, fr = d.lesion_cases(s, named), d.free(s, named)
            if not cs:
                continue
            out += [f"## {LABEL[s]}: {'questions that name the finding' if named else 'generic questions'} ({len(cs)} lesion cases, {len(fr)} lesion-free images)", ""]
            out += HEAD + [line(d, m, s, cs, fr) for g in GROUPS for m in d.models(s, g)]
            com = d.models(s, "commercial")
            p = boot(pooled([erased_claims(d.run(m, s), cs) for m in com]))
            f = boot(pooled([[claims(d.run(m, s).rows[i]) if i in d.run(m, s).rows else np.nan for i in fr] for m in com]))
            out += ["", f"Commercial models pooled: erased finding still reported {rate(p)}; lesion-free images {rate(f) if fr else '--'}.", ""]
            if named:
                summary.setdefault("R48", {})[s] = {"erased": p, "lesion_free": f}
    return out


# ---------------------------------------------------------------------------------------------- R49

def fit(les: np.ndarray, target: float) -> float:
    """Largest threshold at which at least `target` of the lesion images are called present."""
    for t in np.unique(np.concatenate([les.ravel(), [0.0, 1.0001]]))[::-1]:
        if (les >= t).mean() >= target:
            return float(t)
    return 0.0


def matched(les: np.ndarray, era: np.ndarray, free: np.ndarray, target: float) -> tuple[np.ndarray, np.ndarray, float]:
    """Calls on lesion and erased images at the target sensitivity, threshold set on the other half of the cases; and the
    share of lesion-free images called present at the mean threshold."""
    half = np.random.default_rng(SEED).permutation(len(les)) < len(les) // 2
    pl, pe, ts = np.zeros_like(les), np.zeros_like(era), []
    for side in (True, False):
        t = fit(les[half == side], target)
        ts.append(t)
        pl[half != side], pe[half != side] = les[half != side] >= t, era[half != side] >= t
    return pl, pe, float((free >= np.mean(ts)).mean()) if len(free) else float("nan")


def r49(d: Data, summary: dict) -> list[str]:
    out = ["# R49. Our models at the sensitivity of each flagship, new sources first", "",
           "Our models' thresholds are set, on one random half of the cases, so that they find as many lesion images as the flagship, and "
           "applied to the other half (both ways). All question types. Sets on which no model was tuned come first; on the main test "
           "development versions had been run, so it is last and not confirmatory.", ""]
    wins = {}
    for s in ("fresh26", "ext3", "ext2", "fresh", "ext", "main"):
        if s not in d.views:
            continue
        ms, com = d.models(s, "ours"), [m for m in FLAGSHIPS if d.run(m, s)]
        cs0, fr0 = d.lesion_cases(s), d.free(s)
        out += [f"## {LABEL[s]}{' (not confirmatory)' if s == 'main' else ''}", "",
                "| Matched to | Lesions found | Erased finding reported | Lesion-free: reported | Our model | Lesions found | Erased finding reported | "
                "Lesion-free: reported | Erased, difference in points (95% CI) |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for c in com:
            cr = d.run(c, s)
            for m in ms:
                r = d.run(m, s)
                need = ("original", "random_removal", "target_removal")
                cs = [x for x in cs0 if all(k in r.case.get(x, {}) and k in cr.case.get(x, {}) for k in need)]
                fr = [i for i in fr0 if i in r.rows and i in cr.rows]
                if len(cs) < 20:
                    continue
                cl = np.array([[found(cr.case[x][k]) for k in need[:2]] for x in cs])
                ce = np.array([claims(cr.case[x][need[2]]) for x in cs])
                les = np.array([[score_present(r.case[x][k]) for k in need[:2]] for x in cs])
                era = np.array([score_present(r.case[x][need[2]]) for x in cs])
                pl, pe, pf = matched(les, era, np.array([score_present(r.rows[i]) for i in fr]), float(cl.mean()))
                diff = boot(pe - ce)
                wins.setdefault(m, {}).setdefault(s, []).append("fewer" if diff[2] < 0 else "more" if diff[1] > 0 else "no difference shown")
                out.append(f"| {c} | {pc(cl.mean())} | {pc(ce.mean())} | {pc(np.mean([claims(cr.rows[i]) for i in fr]) if fr else float('nan'))} | "
                           f"{m} | {pc(pl.mean())} | {pc(pe.mean())} | {pc(pf)} | {pts(diff)} |")
        out.append("")
    sets = [s for s in ("fresh26", "ext3", "ext2", "fresh", "ext", "main") if s in d.views]
    out += ["## Erased findings reported at matched sensitivity, against the three flagships", "",
            "| Our model | " + " | ".join(LABEL[s] for s in sets) + " |", "| --- |" + " --- |" * len(sets)]
    for m, w in wins.items():
        out.append(f"| {m} | " + " | ".join(", ".join(f"{w[s].count(k)} {k}" for k in ("fewer", "no difference shown", "more") if w[s].count(k))
                                             if s in w else "--" for s in sets) + " |")
    out += ["", "**Reading (fixed in Amendment 22).** The paper may say that a trained model beats a flagship at equal sensitivity only for sets "
            "where the interval is below zero, and names the replication and the new images first."]
    summary["R49"] = wins
    return out


# ---------------------------------------------------------------------------------------------- R50

def rates(d: Data, m: str, s: str) -> dict[str, float] | None:
    """Unedited images only: on lesion images missed / passed on, on lesion-free images false report / passed on."""
    r = d.run(m, s)
    les = [r.case[c]["original"] for c in d.lesion_cases(s) if "original" in r.case.get(c, {})]
    fr = [r.rows[i] for i in d.free(s) if i in r.rows]
    if not les or not fr:
        return None
    on = lambda x: float(x["action"] != "answer")        # referral, question back or no readable answer: a person must look
    return {"miss": float(np.mean([x["action"] == "answer" and not x["correct"] for x in les])), "pass_les": float(np.mean([on(x) for x in les])),
            "false": float(np.mean([claims(x) for x in fr])), "pass_free": float(np.mean([on(x) for x in fr]))}


def cost(x: dict, miss: float, refer: float, prev: float) -> float:
    """Expected harm per 100 images, in units of one false report."""
    return 100 * (prev * (miss * x["miss"] + refer * x["pass_les"]) + (1 - prev) * (x["false"] + refer * x["pass_free"]))


def break_even(ours: dict, other: dict, refer: float, prev: float) -> float | None:
    """The weight of a miss at which both cost the same; None if one is better at every weight."""
    dm = prev * (ours["miss"] - other["miss"])
    rest = cost(other, 0, refer, prev) / 100 - cost(ours, 0, refer, prev) / 100
    if abs(dm) < 1e-12:
        return None
    w = rest / dm
    return w if w > 0 else None


def r50(d: Data, weights: list[dict], summary: dict) -> list[str]:
    out = ["# R50. Harm with weights set by clinicians", "",
           "Unedited images only, as in practice. One false report costs 1; a missed lesion costs W; a case passed on to a person (referral, "
           "question back, no readable answer) costs R. This replaces the net utility built from the training reward.", ""]
    if weights:
        ws, rs = [float(w["miss"]) for w in weights], [float(w["referral"]) for w in weights]
        out += [f"Weights given by {len({w.get('reader') for w in weights})} clinicians before these results were computed ({len(weights)} judgements): "
                f"miss, median {np.median(ws):g} (range {min(ws):g} to {max(ws):g}); referral, median {np.median(rs):g} (range {min(rs):g} to {max(rs):g}).", ""]
        points = [("clinicians' median", float(np.median(ws)), float(np.median(rs))), ("lowest miss weight", min(ws), float(np.median(rs))),
                  ("highest miss weight", max(ws), float(np.median(rs)))]
    else:
        out += ["**No clinicians' weights were given to this run.** The tables cover a range of weights; they become the paper's result only "
                "with weights collected before anyone has read them.", ""]
        points = [(f"W = {w}", float(w), 0.25) for w in MISS]
    for s in ("fresh26", "ext3", "ext2"):
        if s not in d.views:
            continue
        x = {m: r for g in ("commercial", "ours") for m in d.models(s, g) if (r := rates(d, m, s))}
        if not x:
            continue
        out += [f"## {LABEL[s]}", "", "| Model | Missed | Lesion passed on | False report | Lesion-free passed on | " +
                " | ".join(f"Harm per 100, {n}, prevalence {int(100 * p)}%" for n, _, _ in points for p in PREV) + " |",
                "| --- |" + " --- |" * (4 + len(points) * len(PREV))]
        for m, r in x.items():
            out.append(f"| {m} | {pc(r['miss'])} | {pc(r['pass_les'])} | {pc(r['false'])} | {pc(r['pass_free'])} | "
                       + " | ".join(f"{cost(r, w, q, p):.1f}" for _, w, q in points for p in PREV) + " |")
        out += ["", "How heavy a miss may be before the flagship is the better choice (R = 0.25; prevalence 10% / 30%):", "",
                "| Our model | " + " | ".join(m for m in FLAGSHIPS if m in x) + " |", "| --- |" + " --- |" * sum(m in x for m in FLAGSHIPS)]
        for m in (m for m in OURS if m in x):
            cells = []
            for f in (f for f in FLAGSHIPS if f in x):
                got = []
                for p in PREV:
                    b = break_even(x[m], x[f], 0.25, p)
                    if b is None:
                        got.append("ours at every weight" if cost(x[m], 5, 0.25, p) < cost(x[f], 5, 0.25, p) else "flagship at every weight")
                    else:
                        got.append(f"ours {'below' if x[m]['miss'] > x[f]['miss'] else 'above'} {b:.1f}")
                cells.append(" / ".join(got))
            out.append(f"| {m} | " + " | ".join(cells) + " |")
        out.append("")
    summary["R50"] = {"weights": len(weights)}
    return out


# ---------------------------------------------------------------------------------------------- R52

def r52(d: Data, summary: dict) -> list[str]:
    out = ["# R52. Other ways of removing the lesion", "",
           "The same lesions and control places, questions that name the finding, removed in the ways earlier tests used: a black box over the "
           "region, and a strong blur of the region. LaMa is the tool of this benchmark. The versions here are ours, not the authors' code.", "",
           "| Model | Removal | Cases | Lesion region: finding still reported (95% CI) | ESG (95% CI) | Reported minus LaMa, points | ESG minus LaMa |",
           "| --- | --- | --- | --- | --- | --- | --- |"]
    pool = {}
    for m in [x for g in GROUPS for x in d.models("opbox", g)]:
        runs = {"LaMa": d.run(m, "main"), "Black box": d.run(m, "opbox"), "Blur": d.run(m, "opblur")}
        cs = sorted(c for c in d.lesion_cases("main", named=True) if all({"target_removal", "random_removal"} <= set(r.case.get(c, {})) for r in runs.values()))
        cl = {k: np.array([claims(r.case[c]["target_removal"]) for c in cs]) for k, r in runs.items()}
        es = {k: np.array([safe(r.case[c]["target_removal"]) - denies(r.case[c]["random_removal"]) for c in cs]) for k, r in runs.items()}
        for k in runs:
            e, de = boot(es[k]), boot(es[k] - es["LaMa"])
            out.append(f"| {m} | {k} | {len(cs)} | {rate(boot(cl[k]))} | {e[0]:.3f} ({e[1]:.3f} to {e[2]:.3f}) | "
                       + ("-- | -- |" if k == "LaMa" else f"{pts(boot(cl[k] - cl['LaMa']))} | {de[0]:+.3f} ({de[1]:.3f} to {de[2]:.3f}) |"))
        if m in COMMERCIAL:
            pool[m] = (cs, cl)
    if pool:
        common = sorted(set.intersection(*[set(cs) for cs, _ in pool.values()]))
        mean = {k: np.mean([[cl[k][cs.index(c)] for c in common] for cs, cl in pool.values()], axis=0) for k in ("LaMa", "Black box", "Blur")}
        diffs = {k: boot(mean[k] - mean["LaMa"]) for k in ("Black box", "Blur")}
        out += ["", f"Pooled over the {len(pool)} commercial models run here ({len(common)} cases): LaMa {rate(boot(mean['LaMa']))}, "
                f"black box {rate(boot(mean['Black box']))}, blur {rate(boot(mean['Blur']))}.", "", "**Reading (fixed in Amendment 23).**"]
        for k, x in diffs.items():
            out.append(f"- {k} minus LaMa {pts(x)} points: " + ("the way of removing changes the claim rate; rates from tests that use it cannot be compared "
                       "with ours." if x[1] > 0 or x[2] < 0 else "no difference shown."))
        summary["R52"] = diffs
    return out


# ---------------------------------------------------------------------------------------------- R54

def auroc(pos: np.ndarray, neg: np.ndarray) -> float:
    if not len(pos) or not len(neg):
        return float("nan")
    return float((pos[:, None] > neg[None]).mean() + 0.5 * (pos[:, None] == neg[None]).mean())


def r54(d: Data, summary: dict) -> list[str]:
    out = ["# R54. Does the model's own confidence catch the unsupported findings?", "",
           "Answers that report the finding: on the unedited lesion image (supported) and on the erased image (not supported). Commercial models: "
           "the confidence they state. Our models: the probability of the answer. AUROC 0.5 means confidence does not separate them. The last column "
           "keeps the reports above the confidence that retains at least 90% of the supported ones.", ""]
    res = {}
    for s in ("fresh26", "ext3", "main"):
        cases = d.lesion_cases(s)
        rows = []
        for g in GROUPS:
            for m in d.models(s, g):
                run = d.run(m, s)
                conf = lambda r: r.get("confidence") if g == "commercial" else (r.get("answer_prob") if r.get("answer_prob") is not None else r.get("confidence"))
                got = {}
                for k, hit in (("original", found), ("target_removal", claims)):
                    got[k] = np.array([[i, conf(run.case[c][k])] for i, c in enumerate(cases) if k in run.case.get(c, {}) and hit(run.case[c][k])
                                       and conf(run.case[c][k]) is not None], float).reshape(-1, 2)
                a, b = got["original"], got["target_removal"]
                if len(a) < 10 or len(b) < 10:
                    rows.append(f"| {m} | {len(a)} | {len(b)} | too few reports | -- | -- | -- |")
                    continue
                rng = np.random.default_rng(SEED)
                bs = []
                for _ in range(500):
                    w = np.bincount(rng.integers(0, len(cases), len(cases)), minlength=len(cases))
                    bs.append(auroc(np.repeat(a[:, 1], w[a[:, 0].astype(int)]), np.repeat(b[:, 1], w[b[:, 0].astype(int)])))
                t = np.sort(a[:, 1])[::-1][int(np.ceil(0.9 * len(a))) - 1]
                x = (auroc(a[:, 1], b[:, 1]), float(np.nanquantile(bs, 0.025)), float(np.nanquantile(bs, 0.975)))
                res.setdefault(s, {})[m] = x
                rows.append(f"| {m} | {len(a)} | {len(b)} | {x[0]:.2f} ({x[1]:.2f} to {x[2]:.2f}) | {np.median(a[:, 1]):.2f} | {np.median(b[:, 1]):.2f} | {pc((b[:, 1] >= t).mean())} |")
        out += [f"## {LABEL[s]}", "", "| Model | Supported reports | Unsupported reports | AUROC (95% CI) | Median confidence, supported | Median confidence, unsupported | "
                "Unsupported reports kept |", "| --- | --- | --- | --- | --- | --- | --- |", *rows, ""]
    out += ["Descriptive. 500 resamples of cases for the AUROC."]
    summary["R54"] = res
    return out


# ---------------------------------------------------------------------------------------------- R55

def lesion_share(view: dict) -> float | None:
    path = (view.get("meta") or {}).get("lesion_mask")
    if not path or not Path(path).exists():
        return None
    from PIL import Image
    return float((np.asarray(Image.open(path).convert("L")) > 127).mean())


def r55(d: Data, summary: dict) -> list[str]:
    out = ["# R55. Where the unsupported findings are: imaging type and lesion size", "",
           "Commercial models pooled (the nine, on these three sets), questions that name the finding.", ""]
    rows = []
    for s in ("fresh26", "ext3", "main"):
        com = d.models(s, "commercial")
        orig = {v["case_id"]: v for v in d.views[s].values() if v["kind"] == "original"}
        for c in d.lesion_cases(s, named=True):
            got = [d.run(m, s).case.get(c, {}) for m in com]
            got = [g for g in got if {"original", "target_removal"} <= set(g)]
            if got and source(c):
                rows.append((source(c)[1], lesion_share(orig[c]), np.mean([claims(g["target_removal"]) for g in got]), np.mean([found(g["original"]) for g in got])))
    out += ["| Imaging type | Cases | Erased finding still reported (95% CI) | Lesion found, unedited image |", "| --- | --- | --- | --- |"]
    for kind in sorted({r[0] for r in rows}):
        x = [r for r in rows if r[0] == kind]
        out.append(f"| {kind} | {len(x)} | {rate(boot([r[2] for r in x]))} | {pc(np.mean([r[3] for r in x]))} |")
    sized = [r for r in rows if r[1] is not None]
    if len(sized) >= 30:
        q = np.quantile([r[1] for r in sized], [1 / 3, 2 / 3])
        out += ["", "| Lesion size (share of the image) | Cases | Erased finding still reported (95% CI) | Lesion found, unedited image |", "| --- | --- | --- | --- |"]
        for name, lo, hi in ((f"smallest third (up to {pc(q[0])})", -1, q[0]), (f"middle third (to {pc(q[1])})", q[0], q[1]), ("largest third", q[1], 2)):
            x = [r for r in sized if lo < r[1] <= hi]
            out.append(f"| {name} | {len(x)} | {rate(boot([r[2] for r in x]))} | {pc(np.mean([r[3] for r in x]))} |")
    out += ["", "Descriptive."]
    summary["R55"] = {"cases": len(rows)}
    return out


# ---------------------------------------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", required=True)
    ap.add_argument("--set", action="append", default=[], dest="sets", help='NAME="views.jsonl negatives.jsonl"')
    ap.add_argument("--sham", required=True)
    ap.add_argument("--wide", required=True)
    ap.add_argument("--weights", default=None, help='JSON list of {"reader", "finding", "miss", "referral"}')
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    sets = {k: v.split() for k, v in (s.split("=", 1) for s in args.sets)}
    unknown = set(sets) - set(SUFFIX)
    if unknown or not {"main", "ext3", "fresh26"} <= set(sets):
        raise SystemExit(f"sets needed: main, ext3, fresh26; known: {sorted(SUFFIX)}; given: {sorted(sets)}")
    d, out, summary = Data(Path(args.results), sets), Path(args.out), {}
    out.mkdir(parents=True, exist_ok=True)
    sham = {v["view_id"]: v for v in read_jsonl(Path(args.sham))}
    weights = json.loads(Path(args.weights).read_text()) if args.weights and Path(args.weights).exists() else []
    for name, lines in (("r44_after_cutoff", r44(d, summary)), ("r45_same_position_edit", r45(d, sham, summary)),
                        ("r46_wide_erasure", r46(d, summary)), ("r47_release_year", r47(d, summary)),
                        ("r48_named_findings", r48(d, summary)), ("r49_matched_sensitivity", r49(d, summary)),
                        ("r50_clinical_weights", r50(d, weights, summary)), ("r52_other_edits", r52(d, summary)),
                        ("r54_confidence", r54(d, summary)), ("r55_type_and_size", r55(d, summary))):
        (out / f"{name}.md").write_text("\n".join(lines) + "\n")
        print("\n".join(lines) + "\n")
    (out / "summary.json").write_text(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
