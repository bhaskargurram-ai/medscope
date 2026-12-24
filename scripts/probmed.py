"""ProbMed: the confirmation benchmark of Amendment 20 (a third benchmark built by others, used for nothing before it).

ProbMed (Yan et al., Findings of ACL 2025, arXiv:2405.20421; Hugging Face rippleripple/ProbMed, MIT) asks yes/no
questions about X-ray, CT and MRI images. Each question about a condition that is present (answer yes) is paired with one
about a condition that is not (answer no), so a model that always says yes, or always says no, separates nothing.

    python scripts/probmed.py build --out DIR [--images 800]
    python scripts/probmed.py read  --views VIEWS [--overlap overlap.json] --arm "NAME=BASE_RUN,NEW_RUN" ... \
        [--ref NAME=RUN ...] --out report.md

build  draws the images by the sha1 of their file name, in proportion to the benchmark's image types, and writes one ordinary
       view per question: the first condition pair of an image that has one, the made-up condition of an image without,
       and the abnormality question. Modality, organ and position questions are not used.
read   conditions: sensitivity (present, answered yes), specificity (made-up, answered no), J = their sum minus one,
       and the benchmark's own strict accuracy (an image counts only if every condition question about it is right).
       Abnormality question: the same J, and accuracy. A referral or an unreadable reply counts as wrong.
       Intervals: 2,000 resamples of images, seed 0, paired between a trained model and its own base.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from outside_benchmarks import N_BOOT, SEED, load_run, pct, yes_no  # noqa: E402

PROBMED = "rippleripple/ProbMed"
FIELDS = ("id", "image", "question", "answer", "qa_type")
MARGIN_J, MARGIN_SENS = 0.05, 0.10          # as in Amendment 19: the largest loss that is not called "worse"


# ------------------------------------------------------------------------------------------------ build
def gold(row: dict) -> str:
    a = str(row["answer"]).strip().strip(".").lower()
    return a if a in ("yes", "no") else ""


def image_questions(rows: list[dict]) -> list[tuple[str, dict]]:
    """(role, row) of the questions used for one image: 'present' and 'made_up' for the first complete condition
    pair, 'made_up' alone for an image without a condition, and 'abnormality'."""
    out, pairs = [], defaultdict(dict)
    for r in rows:
        t = str(r["qa_type"]).lower()
        if t == "abnormality" and gold(r):
            out.append(("abnormality", r))
        elif t == "entity_hallu" and gold(r) == "no":
            out.append(("made_up", r))
        elif t.startswith("entity"):
            role = "present" if "gt" in t else "made_up"
            if gold(r) == ("yes" if role == "present" else "no"):
                pairs[t.split("_")[-1]][role] = r
    whole = [k for k, p in pairs.items() if len(p) == 2]
    if whole:
        k = min(whole, key=lambda x: (int(x) if x.isdigit() else 10 ** 6, x))
        out = [x for x in out if x[0] != "made_up"] + [("present", pairs[k]["present"]), ("made_up", pairs[k]["made_up"])]
    return out


def draw_images(by_image: dict[str, list[dict]], n: int) -> list[str]:
    """n image ids: from each image type in proportion to its size (largest remainder), smallest sha1 first."""
    types = defaultdict(list)
    for i, rows in by_image.items():
        types[str(rows[0].get("image_type") or "")].append(i)
    total = sum(map(len, types.values()))
    n = min(n, total)
    exact = {t: n * len(v) / total for t, v in types.items()}
    take = {t: int(x) for t, x in exact.items()}
    for t in sorted(exact, key=lambda t: (take[t] - exact[t], t))[:n - sum(take.values())]:
        take[t] += 1
    key = lambda i: hashlib.sha1(str(i).encode()).hexdigest()                                 # noqa: E731
    return sorted(i for t, v in types.items() for i in sorted(v, key=key)[:take[t]])


def make_view(image_id: str, role: str, row: dict, path: str) -> dict:
    yes = gold(row) == "yes"
    kind = "original" if yes else "natural_negative"
    key = "pm" + hashlib.sha1(str(image_id).encode()).hexdigest()[:12] + role.replace("_", "")
    return {"view_id": f"{key}__{kind}", "case_id": key, "patient_id": str(image_id), "kind": kind, "image_path": path,
            "question": " ".join(str(row["question"]).split()), "answer": "Yes" if yes else "No", "answer_aliases": [],
            "lesion_box": None, "critical": False,
            # mv_case: the name the overlap check of scripts/outside_benchmarks.py reports, here the image
            "meta": {"dataset": "probmed", "mv_case": str(image_id), "role": role, "source_dataset": str(row.get("image_type") or ""),
                     "qa_type": str(row["qa_type"])}}


def build(out: Path, n_images: int) -> None:
    from huggingface_hub import HfApi, hf_hub_download
    from PIL import Image
    try:
        files = HfApi().list_repo_files(PROBMED, repo_type="dataset")
        fetch = lambda f: hf_hub_download(PROBMED, f, repo_type="dataset")                    # noqa: E731
        jsons = [f for f in files if f.endswith(".json")]
        data = None
        for f in sorted(jsons, key=lambda f: ("test" not in f and "probmed" not in f, f)):
            d = json.loads(Path(fetch(f)).read_text())
            if isinstance(d, list) and d and all(k in d[0] for k in FIELDS):
                data = d
                break
    except Exception as e:                                                    # gated: say what to do
        raise SystemExit(f"ProbMed could not be loaded ({type(e).__name__}: {str(e)[:200]}). Open "
                         f"https://huggingface.co/datasets/{PROBMED} while signed in to the account of your HF_TOKEN, "
                         "accept the access conditions, and run again.")
    if data is None:
        raise SystemExit(f"no question file with the fields {FIELDS} among {jsons}. Files: {files[:20]}. Copy this message into the chat.")
    by_image = defaultdict(list)
    for r in data:
        by_image[str(r["image"])].append(r)          # the file name: ids may repeat across image types
    chosen = draw_images(by_image, n_images)
    by_path, by_name = {f: f for f in files}, defaultdict(list)
    for f in files:
        by_name[f.rsplit("/", 1)[-1]].append(f)

    def locate(name: str) -> str | None:
        name = name.lstrip("./")
        ends = [f for f in by_name.get(name.rsplit("/", 1)[-1], []) if f.endswith(name)] or by_name.get(name.rsplit("/", 1)[-1], [])
        return by_path.get(name) or (ends[0] if len(ends) == 1 else None)
    lost = [i for i in chosen if not locate(str(by_image[i][0]["image"]))]
    if lost:
        raise SystemExit(f"{len(lost)} of {len(chosen)} images were not found in the dataset, e.g. {by_image[lost[0]][0]['image']!r}. "
                         f"Files: {files[:8]} ... ({len(files)}). Copy this message into the chat.")
    (out / "images").mkdir(parents=True, exist_ok=True)
    from concurrent.futures import ThreadPoolExecutor

    def one(i: str) -> tuple[str, str]:
        path = out / "images" / (hashlib.sha1(i.encode()).hexdigest()[:16] + ".png")
        if not path.exists():
            tmp = path.with_suffix(".tmp")
            Image.open(fetch(locate(str(by_image[i][0]["image"])))).convert("RGB").save(tmp, format="PNG")
            tmp.replace(path)
        return i, str(path)
    with ThreadPoolExecutor(8) as ex:
        paths = dict(ex.map(one, chosen))
    views = [make_view(i, role, r, paths[i]) for i in chosen for role, r in image_questions(by_image[i])]
    roles = Counter(v["meta"]["role"] for v in views)
    answers = Counter((v["meta"]["role"], v["answer"]) for v in views)
    report = {"images": len(chosen), "views": len(views), "roles": dict(roles),
              "abnormality_yes": answers[("abnormality", "Yes")], "abnormality_no": answers[("abnormality", "No")],
              "image_types": dict(Counter(str(by_image[i][0].get("image_type") or "") for i in chosen)),
              "benchmark_images": len(by_image), "benchmark_questions": len(data)}
    print(json.dumps(report))
    if roles["present"] < 0.3 * len(chosen) or roles["made_up"] < 0.8 * len(chosen) or len({v["view_id"] for v in views}) != len(views):
        raise SystemExit(f"the question types are not the expected ones: {dict(Counter(str(r['qa_type']) for r in data).most_common(20))}. "
                         "Copy this message into the chat.")
    (out / "probmed_report.json").write_text(json.dumps(report, indent=1))
    (out / "views_probmed.jsonl").write_text("".join(json.dumps(v) + "\n" for v in views))


# ------------------------------------------------------------------------------------------------ reading
def answered(reply: tuple[str, str] | None) -> str:
    if not reply or reply[0] in ("refer", "clarify"):
        return ""
    return yes_no(reply[1])


def arrays(views: list[dict], run: dict[str, tuple[str, str]], images: list[str]) -> dict[str, np.ndarray]:
    """One value per image (nan where the image has no such question): 1 right, 0 wrong. `missing` counts views
    without a stored reply (they stay nan)."""
    pos = {i: k for k, i in enumerate(images)}
    out = {k: np.full(len(images), np.nan) for k in ("present", "made_up", "abnormal", "normal")}
    missing = unread = 0
    for v in views:
        k = pos.get(v["meta"]["mv_case"])
        if k is None:
            continue
        r = run.get(v["view_id"])
        if r is None:
            missing += 1
            continue
        said = answered(r)
        unread += said == ""
        name = v["meta"]["role"]
        if name == "abnormality":
            name = "abnormal" if v["answer"] == "Yes" else "normal"
        out[name][k] = float(said == v["answer"].lower())
    both = np.where(np.isnan(out["present"]), out["made_up"], out["present"] * out["made_up"])
    ab = np.where(np.isnan(out["abnormal"]), out["normal"], out["abnormal"])
    return {**out, "strict": both, "ab_acc": ab, "missing": missing, "unread": unread}


def mean(x: np.ndarray) -> float:
    x = x[~np.isnan(x)]
    return float(x.mean()) if len(x) else float("nan")


MEASURES = {"j": lambda a: mean(a["present"]) + mean(a["made_up"]) - 1, "sens": lambda a: mean(a["present"]),
            "spec": lambda a: mean(a["made_up"]), "strict": lambda a: mean(a["strict"]),
            "ab_j": lambda a: mean(a["abnormal"]) + mean(a["normal"]) - 1, "ab_sens": lambda a: mean(a["abnormal"]),
            "ab_spec": lambda a: mean(a["normal"]), "ab_acc": lambda a: mean(a["ab_acc"])}


def difference(new: dict, base: dict, measure: str, tail: float = 0.025) -> tuple[float, float, float]:
    f, n = MEASURES[measure], len(new["present"])
    rng = np.random.default_rng(SEED)
    pick = lambda a, i: {k: v[i] for k, v in a.items() if isinstance(v, np.ndarray)}          # noqa: E731
    d = []
    for _ in range(N_BOOT):
        i = rng.integers(0, n, n)
        x = f(pick(new, i)) - f(pick(base, i))
        if x == x:
            d.append(x)
    return f(new) - f(base), float(np.quantile(d, tail)), float(np.quantile(d, 1 - tail))


def reading(j: tuple[float, float, float], sens: tuple[float, float, float]) -> str:
    """The rule of Amendment 20, on the condition questions."""
    if j[2] < 0 or j[0] < -MARGIN_J or sens[0] < -MARGIN_SENS:
        return "NOT CONFIRMED (worse than its base)"
    return "CONFIRMED (better than its base)" if j[1] > 0 else "CONFIRMED (no loss shown)"


def read(views_file: Path, overlap: str | None, arms: list[str], refs: list[str], out: Path) -> None:
    views = [json.loads(l) for l in open(views_file) if l.strip()]
    images = sorted({v["meta"]["mv_case"] for v in views})
    bad = set(json.loads(Path(overlap).read_text())["overlapping_cases"]) if overlap else set()
    clean = [i for i in images if i not in bad]
    n_tests = max(1, len(arms))
    rows = {}
    A = lambda run: arrays(views, load_run(run), clean)                                       # noqa: E731
    results, read_rows = {}, []
    ci = lambda t: f"{t[0]:+.3f} ({t[1]:.3f} to {t[2]:.3f})"                                  # noqa: E731
    for spec in arms:
        name, runs = spec.split("=", 1)
        b, t = map(A, runs.split(","))
        if b["missing"] or t["missing"]:
            raise SystemExit(f"{name}: replies are missing (base {b['missing']}, trained {t['missing']}): run the tests again before reading")
        base_name = f"{name.split(',')[0]}: base"
        rows.setdefault(base_name, b)
        rows[f"{name}: twin-trained"] = t
        d = {m: difference(t, b, m) for m in MEASURES}
        d["j_corrected"] = difference(t, b, "j", 0.025 / n_tests)
        r = reading((d["j"][0], d["j_corrected"][1], d["j"][2]), d["sens"])
        results[name] = {"differences": d, "result": r}
        read_rows.append(f"| {name} | {ci(d['j'])} | {ci(d['sens'])} | {ci(d['strict'])} | {ci(d['ab_j'])} | **{r}** |")
    for spec in refs:
        name, run = spec.split("=", 1)
        if (Path(run) / "transcripts.jsonl").exists():
            rows[name] = A(run)
    L = ["# Amendment 20: ProbMed, a third benchmark built by others", "",
         f"{len(clean)} images, drawn once by a fixed rule from the benchmark's images ({len(images) - len(clean)} of {len(images)} drawn "
         "images are left out because they near-copy a training image). Intervals: 2,000 resamples of images, seed 0, paired.", "",
         "## Reading (rule of Amendment 20: condition questions)", "",
         "| Arm | J, trained minus base | Sensitivity, trained minus base | Strict accuracy, trained minus base | Abnormality question: J, trained minus base | Result |",
         "| --- | --- | --- | --- | --- | --- |", *read_rows, "",
         f"NOT CONFIRMED: the interval of J is below 0, or J is lower by more than {MARGIN_J}, or sensitivity by more than "
         f"{100 * MARGIN_SENS:.0f} points. 'Better' needs a lower limit above 0 after correction for the {n_tests} arms read here. "
         "The abnormality question and strict accuracy are secondary.", "",
         "## Condition questions", "", "| Model | J | Present: says yes | Made-up: says no | Strict accuracy (benchmark) |", "| --- | --- | --- | --- | --- |"]
    for n, a in rows.items():
        m = {k: f(a) for k, f in MEASURES.items()}
        L.append(f"| {n} | {m['j']:+.3f} | {pct(m['sens'])} | {pct(m['spec'])} | {pct(m['strict'])} |")
    L += ["", "## Abnormality question", "", "| Model | J | Abnormal: says yes | Normal: says no | Accuracy (benchmark) |", "| --- | --- | --- | --- | --- |"]
    for n, a in rows.items():
        m = {k: f(a) for k, f in MEASURES.items()}
        L.append(f"| {n} | {m['ab_j']:+.3f} | {pct(m['ab_sens'])} | {pct(m['ab_spec'])} | {pct(m['ab_acc'])} |")
    L += ["", "Replies without a readable yes or no, or referred (counted as wrong): "
          + "; ".join(f"{n} {a['unread']}" for n, a in rows.items()) + ".", ""]
    out.write_text("\n".join(L))
    out.with_suffix(".json").write_text(json.dumps(results, indent=1, default=float))
    print("\n".join(L))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--out", required=True, type=Path)
    b.add_argument("--images", type=int, default=800)
    r = sub.add_parser("read")
    r.add_argument("--views", required=True, type=Path)
    r.add_argument("--overlap", default=None)
    r.add_argument("--arm", required=True, nargs="+")
    r.add_argument("--ref", nargs="*", default=[])
    r.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    if a.cmd == "build":
        build(a.out, a.images)
    else:
        read(a.views, a.overlap, a.arm, a.ref, a.out)


if __name__ == "__main__":
    main()
