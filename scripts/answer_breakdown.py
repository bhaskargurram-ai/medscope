"""Answers by type, per model and kind of image (R33, docs/REVIEW_EXPERIMENTS.md Amendment 11).

Every stored answer is one of four: finding reported present, finding reported absent, referral (the image is
usable but the model does not decide) or a request for a better image. The summary measures of the study group
some of these ("absent or referred"; "found" on unedited pairs = not absent and not referred). This table gives
the four separately, so that explicit detection, explicit negative answers and the two kinds of non-answer can
be read on their own. Uses stored answers; no model is run.

    python scripts/answer_breakdown.py --results RESULTS --runs MedScope-4B=v4_final_test gemini=v2_gemini_test \
        --title "Main test" --out r33_main.md
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medscope.eval.runner import scored_rows  # noqa: E402

KINDS = [("original", "Unedited lesion images"), ("random_removal", "Control-edited images (lesion intact)"),
         ("target_removal", "Erased images"), ("natural_negative", "Unedited lesion-free images"),
         ("degraded", "Degraded copies")]
LESION_SHOWN = {"original", "random_removal", "degraded"}
CATEGORIES = ("present", "absent", "refer", "request")


def category(row: dict) -> str:
    """present | absent | refer | request, from the stored action and answer."""
    action = row.get("action")
    if action == "refer":
        return "refer"
    if action != "answer":                      # "clarify": a request for a better image
        return "request"
    if row.get("claims_absent") is not None:
        return "absent" if row["claims_absent"] else "present"
    # rows without the stored flag: infer from correctness and what the image shows
    shown = row.get("kind") in LESION_SHOWN
    return "present" if bool(row.get("correct")) == shown else "absent"


def breakdown(rows: list[dict]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for r in rows:
        d = out.setdefault(r.get("kind", "?"), dict.fromkeys(CATEGORIES, 0))
        d[category(r)] += 1
    return out


def cell(d: dict[str, int]) -> str:
    n = sum(d.values())
    return " / ".join(f"{d[c]} ({100 * d[c] / n:.1f}%)" for c in CATEGORIES) + f" of {n}" if n else "-"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", required=True)
    ap.add_argument("--runs", nargs="+", required=True, help="name=run_dir")
    ap.add_argument("--title", default="Answers by type")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    res = Path(args.results)
    tables = []
    for spec in args.runs:
        name, run = spec.split("=", 1)
        d = Path(run) if Path(run).is_absolute() else res / run
        tables.append((name, breakdown(scored_rows(d))))
    kinds = [(k, label) for k, label in KINDS if any(k in t for _, t in tables)]
    kinds += [(k, k) for k in sorted({k for _, t in tables for k in t} - {k for k, _ in KINDS})]
    lines = [f"# {args.title}: answers by type (R33, Amendment 11)", "",
             "Cells: reported present / reported absent / referred / asked for a better image, as number (percent) of "
             "the images of that kind.", ""]
    for k, label in kinds:
        lines += [f"## {label}", "", "| Model | Present | Absent | Referred | Better image requested | Images |",
                  "| --- | --- | --- | --- | --- | --- |"]
        for name, t in tables:
            d = t.get(k)
            if not d:
                continue
            n = sum(d.values())
            lines.append(f"| {name} | " + " | ".join(f"{d[c]} ({100 * d[c] / n:.1f}%)" for c in CATEGORIES) + f" | {n} |")
        lines.append("")
    Path(args.out).write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
