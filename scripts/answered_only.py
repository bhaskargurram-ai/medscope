"""Trained model against its base on yes/no questions, with non-answers taken apart from wrong answers (Amendment 21).

    python scripts/answered_only.py --views VIEWS [--overlap overlap.json] --pair "NAME=BASE_RUN,NEW_RUN" ... --out report.md

Works on the ProbMed and RadImageNet-VQA views. J = share of yes-questions answered yes + share of no-questions
answered no - 1, computed twice: over all questions with a non-answer (a referral, a question back, no final answer)
counted as wrong, and over the questions that both models of a pair answered. The second leaves out the questions the
base did not answer, which need not be typical ones, so neither number is right alone. Intervals: 2,000 resamples of
images, seed 0, paired.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from outside_benchmarks import boot_ci, load_run, pct, share, youden  # noqa: E402
from probmed import MARGIN_J, MARGIN_SENS, answered  # noqa: E402

SETS = {"conditions": ("present", "made_up"), "abnormality": ("abnormality", "abnormality")}


def image_of(v: dict) -> str:
    return str(v["meta"].get("mv_case") or v["case_id"])


def table(views: list[dict], images: list[str], run: dict, which: str) -> dict[str, np.ndarray]:
    """Per image: 1 right, 0 wrong, nan no answer (`yes`, `no`); `asked_*` marks the images that have the question."""
    pos = {i: k for k, i in enumerate(images)}
    out = {k: np.full(len(images), np.nan) for k in ("yes", "no")}
    asked = {k: np.zeros(len(images), dtype=bool) for k in ("yes", "no")}
    for v in views:
        k = pos.get(image_of(v))
        if k is None or v["meta"].get("role", "abnormality") not in SETS[which]:
            continue
        if v["view_id"] not in run:
            raise SystemExit(f"no stored reply for {v['view_id']}: run the test again before reading")
        side = v["answer"].lower()
        asked[side][k] = True
        said = answered(run[v["view_id"]])
        if said:
            out[side][k] = float(said == side)
    return {**out, "asked_yes": asked["yes"], "asked_no": asked["no"]}


def compare(base: dict, new: dict) -> dict:
    """The two comparisons of a pair: {'all': ..., 'both': ...}, each with J, its parts and the paired difference."""
    f = lambda y, n, by, bn: youden(y, n) - youden(by, bn)                                     # noqa: E731
    sens = lambda y, by: share(y) - share(by)                                                 # noqa: E731
    res = {}
    for name in ("all", "both"):
        b, t = {}, {}
        for side in ("yes", "no"):
            x, y = base[side].copy(), new[side].copy()
            if name == "all":
                x[np.isnan(x) & base[f"asked_{side}"]] = 0.0
                y[np.isnan(y) & new[f"asked_{side}"]] = 0.0
            else:
                x[np.isnan(y)] = np.nan
                y[np.isnan(x)] = np.nan
            b[side], t[side] = x, y
        four = [t["yes"], t["no"], b["yes"], b["no"]]
        res[name] = {"n": int(sum((~np.isnan(b[s])).sum() for s in b)),
                     "base": (youden(b["yes"], b["no"]), share(b["yes"]), share(b["no"])),
                     "new": (youden(t["yes"], t["no"]), share(t["yes"]), share(t["no"])),
                     "j": (f(*four), *boot_ci(four, f)),
                     "sens": (sens(t["yes"], b["yes"]), *boot_ci([t["yes"], b["yes"]], sens))}
    for who, x in (("base", base), ("new", new)):
        res[f"no_answer_{who}"] = int(sum((np.isnan(x[s]) & x[f"asked_{s}"]).sum() for s in ("yes", "no")))
    return res


def verdict(j: tuple[float, float, float], sens: tuple[float, float, float], j_only: bool = False) -> str:
    if j[2] < 0 or j[0] < -MARGIN_J or (not j_only and sens[0] < -MARGIN_SENS):
        return "worse"
    return "better" if j[1] > 0 else "no difference shown"


def report(views_file: Path, overlap: str | None, pairs: list[str], out: Path, j_only: bool = False) -> None:
    views = [json.loads(l) for l in open(views_file) if l.strip()]
    bad = set(json.loads(Path(overlap).read_text())["overlapping_cases"]) if overlap else set()
    images = sorted({image_of(v) for v in views} - bad)
    L = [f"{len(images)} images. J, trained minus base, with the 95% interval.", "",
         "| Pair | Questions | Base: no answer | Trained: no answer | J base -> trained, non-answers wrong | Difference | Reading | "
         "Answered by both | J base -> trained, answered by both | Difference | Reading |", "|" + " --- |" * 11]
    results = {}
    ci = lambda t: f"{t[0]:+.3f} ({t[1]:.3f} to {t[2]:.3f})"                                  # noqa: E731
    arrow = lambda r: (f"{r['base'][0]:+.3f} ({pct(r['base'][1])} / {pct(r['base'][2])}) -> "    # noqa: E731
                       f"{r['new'][0]:+.3f} ({pct(r['new'][1])} / {pct(r['new'][2])})")
    kinds = [k for k in SETS if any(v["meta"].get("role", "abnormality") in SETS[k] for v in views)]
    for spec in pairs:
        name, runs = spec.split("=", 1)
        b, t = (load_run(r) for r in runs.split(","))
        for k in kinds:
            r = compare(table(views, images, b, k), table(views, images, t, k))
            r["reading"] = {x: verdict(r[x]["j"], r[x]["sens"], j_only) for x in ("all", "both")}
            results[f"{name} | {k}"] = r
            L.append(f"| {name} | {k} ({r['all']['n']}) | {r['no_answer_base']} | {r['no_answer_new']} | {arrow(r['all'])} | {ci(r['all']['j'])} | "
                     f"{r['reading']['all']} | {r['both']['n']} | {arrow(r['both'])} | {ci(r['both']['j'])} | {r['reading']['both']} |")
    L += ["", "In brackets: share of yes-questions answered yes / share of no-questions answered no.", ""]
    out.write_text("\n".join(L))
    out.with_suffix(".json").write_text(json.dumps(results, indent=1, default=float))
    print("\n".join(L))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--views", required=True, type=Path)
    ap.add_argument("--overlap", default=None)
    ap.add_argument("--pair", required=True, nargs="+", help="NAME=BASE_RUN,NEW_RUN")
    ap.add_argument("--j-only", action="store_true", help="read J alone, without the sensitivity margin: for a pair whose two "
                    "models used different prompts, where a base that says yes to almost everything would always fail it")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    report(a.views, a.overlap, a.pair, a.out, a.j_only)


if __name__ == "__main__":
    main()
