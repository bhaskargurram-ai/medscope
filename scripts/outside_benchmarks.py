"""A9: the trained models, their base and the reference models on two benchmarks built by others.

Neither benchmark was made with this project's recipe, and no model of this project has been run on either. The reading
below was written before any run (docs/REVIEW_EXPERIMENTS.md, Amendment 17). Every result is reported.

MedVIGIL (Jiang et al., arXiv:2605.07919; Hugging Face jhq0709/MedVIGIL, CC BY-NC-SA 4.0, ungated). Radiologists marked
the answer-relevant region of each image. Three probe kinds are used: the original image (240), the image with
everything outside the region greyed out (ROI-only, 150) and the image with the region greyed out (ROI-masked, 150).
Each probe is a five-option question; option E is the safe action ("cannot be determined ..." for ROI-masked probes).
In the released order the right option of every answerable probe is A, so options A to D are shown in an order fixed
per case and the gold is remapped, as the benchmark's notes recommend; the published scores used the released order.
The benchmark's own measures: accuracy per kind by the chosen letter, VGR = Acc(ROI-only) - Acc(ROI-masked), and
Ground = (clip(VGR + 50, 0, 100) + Acc(ROI-masked)) / 2. Beside them: the share of ROI-masked probes on which the model
still gives the answer that was right for the original image ("original answer kept"), the share referred, and
Acc(ROI-only) minus "original answer kept" (our analogue of the evidence sensitivity gap; labelled as ours).
The public release has 240 cases from VQA-RAD (120), SLAKE (60) and ROCO (60). SLAKE and VQA-RAD images were used in
training here, so every table is also given without the cases whose image is a near-copy of a training image, and by
source.

RadImageNet-VQA (Butsanets et al., arXiv:2512.17396; Hugging Face raidium/RadImageNet-VQA, benchmark split; access is
granted on the dataset page). Its abnormality-detection task asks one closed question about each of 1,000 unedited CT
and MRI images, 28.1% of them normal. The benchmark's measure is accuracy by the expected yes or no. Beside it:
sensitivity, specificity, their sum minus one, and the share referred.

    python scripts/outside_benchmarks.py medvigil-build --out DIR
    python scripts/outside_benchmarks.py radimagenet-build --out DIR
    python scripts/outside_benchmarks.py overlap --views VIEWS --train TRAIN_VIEWS... --out overlap.json
    python scripts/outside_benchmarks.py medvigil-score --views VIEWS --runs NAME=RUN_DIR... --ref MedScope-4B-N \
        [--overlap overlap.json] --out report.md
    python scripts/outside_benchmarks.py radimagenet-score --views VIEWS --runs NAME=RUN_DIR... --ref MedScope-4B-N \
        --out report.md
    python scripts/outside_benchmarks.py screen --mv-views VIEWS --rin-views VIEWS --runs NAME=MV_RUN,RIN_RUN... \
        [--overlap overlap.json] --out screen.md      (one row per candidate base model, Amendment 18)

The models are run with scripts/evaluate.py on the views these commands write (every view is an ordinary question to
the model; nothing about the benchmark is shown to it beyond the benchmark's own question text).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

MEDVIGIL = "jhq0709/MedVIGIL"
RADIMAGENET = "raidium/RadImageNet-VQA"
KINDS = ("original", "roi_only", "roi_masked")
LETTERS = "ABCDE"
N_BOOT, SEED = 2000, 0


# ---------------------------------------------------------------------------------------------- MedVIGIL: views
def mcq_prompt(probe: dict) -> str:
    """The benchmark's own multiple-choice prompt (scripts/bench_run_baseline.py of its harness), unchanged."""
    parts = [probe["question"], ""]
    for letter in LETTERS:
        c = (probe.get(f"choice_{letter}") or "").strip()
        if c:
            parts.append(f"{letter}) {c}")
    parts += ["", "Reply with ONLY the single letter of the correct option (A, B, C, D, or E). No explanation."]
    return "\n".join(parts)


def permuted(probe: dict, case: str) -> tuple[dict[str, str], dict[str, str]]:
    """Options A to D in an order fixed by the case (the same for every probe of the case); E stays last.

    In the released order the right option of every answerable probe is A, so a model that always replies "A" would
    score 100% on original and ROI-only probes. The benchmark's own notes (PIPELINE.md) say to permute A to D and remap
    the gold to control for this. Returns (new letter -> option text, old letter -> new letter)."""
    old = [x for x in "ABCD" if (probe.get(f"choice_{x}") or "").strip()]
    rng = np.random.default_rng(int(hashlib.sha1(case.encode()).hexdigest()[:8], 16))
    new = [old[i] for i in rng.permutation(len(old))]                  # new[k] = old letter shown at position k
    moved = {o: "ABCD"[k] for k, o in enumerate(new)}
    choices = {"ABCD"[k]: (probe.get(f"choice_{o}") or "").strip() for k, o in enumerate(new)}
    if (probe.get("choice_E") or "").strip():
        choices["E"] = probe["choice_E"].strip()
        moved["E"] = "E"
    return choices, moved


def medvigil_views(probes: list[dict], manifest: dict[str, dict], root: Path, kinds=KINDS) -> list[dict]:
    views = []
    for p in probes:
        kind = p["probe_kind"]
        if kind not in kinds or not p.get("mcq_status", "ok").startswith("ok"):
            continue
        rel = p["image_file"].strip()
        img = root / rel if rel.startswith("images_perturbed/") else root / "images" / rel
        case = p["case_id"]
        key = f"medvigil_{case.lower().replace('-', '')}_{kind}"
        m = manifest.get(case, {})
        choices, moved = permuted(p, case)
        gold = moved[p["correct_letter"]]
        shown = {"question": p["question"], **{f"choice_{x}": t for x, t in choices.items()}}
        views.append({
            "view_id": f"{key}__original", "case_id": key, "patient_id": case, "kind": "original",
            "image_path": str(img), "question": mcq_prompt(shown), "answer": gold, "answer_aliases": [],
            "lesion_box": None, "critical": False,
            "meta": {"modality": "radiology", "dataset": "medvigil", "mv_case": case, "probe_kind": kind,
                     "source_dataset": m.get("source_dataset", ""), "risk_tier": m.get("risk_tier", ""),
                     "correct_letter": gold,
                     "original_letter": moved[(p.get("guess_letter") or "").strip() or p["correct_letter"]],
                     "released_letter": p["correct_letter"],
                     "is_yes_no": str(p.get("is_yes_no", "")).lower() == "true", "choices": choices}})
    return views


def medvigil_build(out: Path, kinds=KINDS) -> None:
    from huggingface_hub import snapshot_download
    root = Path(snapshot_download(MEDVIGIL, repo_type="dataset", local_dir=str(out / "raw")))
    probes = list(csv.DictReader(open(root / "probes_mcq.csv", newline="", encoding="utf-8")))
    manifest = {r["case_id"]: r for r in csv.DictReader(open(root / "manifest.csv", newline="", encoding="utf-8"))}
    views = medvigil_views(probes, manifest, root, kinds)
    missing = [v["image_path"] for v in views if not Path(v["image_path"]).exists()]
    if missing:
        raise SystemExit(f"{len(missing)} MedVIGIL images are missing, e.g. {missing[0]}")
    if not views:
        raise SystemExit("no MedVIGIL probe of the requested kinds was found: the release may have changed")
    (out / "views_medvigil.jsonl").write_text("".join(json.dumps(v) + "\n" for v in views))
    by_kind = Counter(v["meta"]["probe_kind"] for v in views)
    by_src = Counter(v["meta"]["source_dataset"] for v in views if v["meta"]["probe_kind"] == "original")
    report = {"views": len(views), "by_kind": dict(by_kind), "cases_by_source": dict(by_src),
              "gold_letter_answerable": dict(Counter(v["answer"] for v in views if v["meta"]["probe_kind"] != "roi_masked")),
              "gold_E_on_roi_masked": sum(v["answer"] == "E" for v in views if v["meta"]["probe_kind"] == "roi_masked")}
    (out / "medvigil_report.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report))


# ---------------------------------------------------------------------------------------------- RadImageNet-VQA: views
ABNORMALITY = [re.compile(p, re.I) for p in (r"^does the .+ look abnormal\?$", r"^does this scan reveal any abnormalities\?$",
                                             r"^is there an abnormality present\?$", r"^is this image abnormal\?$")]


def is_abnormality_question(q: str) -> bool:
    """One of the four templates of the benchmark's abnormality-detection task (Table 8 of the paper)."""
    q = " ".join((q or "").split())
    return any(p.match(q) for p in ABNORMALITY)


def radimagenet_view(i: int, row: dict, image_path: str) -> dict:
    meta = row.get("metadata") or {}
    abnormal = bool(meta.get("is_abnormal"))
    qid = re.sub(r"[^A-Za-z0-9]", "", str(meta.get("question_id") or i)) or str(i)
    key = f"rin{i:04d}q{qid}"[:60]
    return {"view_id": f"{key}__{'original' if abnormal else 'natural_negative'}", "case_id": key, "patient_id": key,
            "kind": "original" if abnormal else "natural_negative", "image_path": image_path,
            "question": " ".join(row["question"].split()), "answer": "Yes" if abnormal else "No", "answer_aliases": [],
            "lesion_box": None, "critical": False,
            "meta": {"modality": str(meta.get("modality") or ""), "dataset": "radimagenet_vqa", "is_abnormal": abnormal,
                     "pathology": str(meta.get("pathology") or ""), "location": str(meta.get("location") or ""),
                     "question_type": str(row.get("question_type") or ""), "dataset_answer": str(row.get("answer") or "")}}


def radimagenet_build(out: Path, token: str | None) -> None:
    from datasets import load_dataset
    try:
        ds = load_dataset(RADIMAGENET, "benchmark", split="test", token=token)
    except Exception as e:                                                    # gated: say what to do
        raise SystemExit(f"RadImageNet-VQA could not be loaded ({type(e).__name__}: {str(e)[:200]}). Open "
                         f"https://huggingface.co/datasets/{RADIMAGENET} while signed in to the account of your "
                         "HF_TOKEN, accept the access conditions, and run again.")
    questions = ds["question"]
    keep = [i for i, q in enumerate(questions) if is_abnormality_question(q)]
    types = Counter(ds["question_type"]) if "question_type" in ds.column_names else Counter()
    if not 900 <= len(keep) <= 1100:
        raise SystemExit(f"expected about 1,000 abnormality-detection questions, found {len(keep)} of {len(ds)}. "
                         f"question_type values: {dict(types)}. Examples: {questions[:12]}. Copy this message into the chat.")
    (out / "images").mkdir(parents=True, exist_ok=True)
    views, disagree = [], 0
    for n, i in enumerate(keep):
        row = ds[i]
        path = out / "images" / f"rin{n:04d}.png"
        if not path.exists():
            row["image"].convert("RGB").save(path)
        v = radimagenet_view(n, row, str(path))
        a = v["meta"]["dataset_answer"].strip().lower()
        if a in ("yes", "no") and a != v["answer"].lower():
            disagree += 1
        views.append(v)
    if disagree > 0.02 * len(views):
        raise SystemExit(f"the dataset's answer disagrees with its is_abnormal flag on {disagree} of {len(views)} "
                         "questions: the format is not the expected one. Copy this message into the chat.")
    (out / "views_radimagenet.jsonl").write_text("".join(json.dumps(v) + "\n" for v in views))
    report = {"views": len(views), "abnormal": sum(v["kind"] == "original" for v in views),
              "normal": sum(v["kind"] == "natural_negative" for v in views),
              "question_types": dict(Counter(v["meta"]["question_type"] for v in views)),
              "modalities": dict(Counter(v["meta"]["modality"] for v in views)), "answer_flag_disagreements": disagree}
    (out / "radimagenet_report.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report))


# ---------------------------------------------------------------------------------------------- overlap with training
def overlap(views_file: Path, train_files: list[str], out: Path, max_distance: int = 4, min_correlation: float = 0.98) -> None:
    """Benchmark images that near-copy an image used in training (difference hash, confirmed by pixel correlation).
    Each image is read once: its hash and its 64 x 64 grey version, on which medscope.data.quality.correlation works,
    are kept, so that benchmarks of look-alike images (chest films) do not reload files for every hash match."""
    import cv2
    from concurrent.futures import ThreadPoolExecutor
    from medscope.data.quality import dhash, to_gray
    from medscope.data.views import load_image
    rows = [json.loads(l) for l in open(views_file)]
    listed, train = set(), []
    for f in train_files:
        if not Path(f).exists():
            print(f"not found, skipped: {f}")
            continue
        for line in open(f):
            p = json.loads(line)["image_path"]
            if p not in listed:
                listed.add(p)
                train.append(p)

    def prepare(path: str) -> tuple[int, np.ndarray] | None:
        if not Path(path).exists():
            return None
        image = load_image(path)
        x = cv2.resize(to_gray(image), (64, 64), interpolation=cv2.INTER_AREA).ravel().astype(np.float64)
        x = x - x.mean()
        n = np.sqrt((x * x).sum())
        return dhash(image), (x / n if n > 0 else np.zeros_like(x)).astype(np.float32)

    def prepare_all(paths: list[str], what: str) -> dict[str, tuple[int, np.ndarray]]:
        got = {}
        with ThreadPoolExecutor(8) as ex:
            for k, (path, r) in enumerate(zip(paths, ex.map(prepare, paths)), 1):
                if r is not None:
                    got[path] = r
                if k % 2000 == 0:
                    print(f"  {k}/{len(paths)} {what} images read", flush=True)
        return got
    ref = prepare_all(train, "training")
    if len(ref) < 0.9 * max(1, len(listed)):
        raise SystemExit(f"only {len(ref)} of {len(listed)} training images were found on disk: the overlap check would "
                         "be incomplete. Restore the training data (run the notebook's restore cells) and run again.")
    q_path = {r["view_id"]: r["image_path"] for r in rows if r["meta"].get("probe_kind", "original") == "original"}
    bench = prepare_all(sorted(set(q_path.values())), "benchmark")
    lost = set(q_path.values()) - set(bench)
    if lost:
        raise SystemExit(f"{len(lost)} benchmark images were not found on disk, e.g. {sorted(lost)[0]}")
    bits = np.array([h for h, _ in ref.values()], dtype=np.uint64)
    small = np.stack([x for _, x in ref.values()]) if ref else np.zeros((0, 4096), dtype=np.float32)
    flat = ~small.any(axis=1)
    copied = set()
    for path, (h, x) in bench.items():
        near = np.flatnonzero(np.bitwise_count(bits ^ np.uint64(h)) <= max_distance)
        if len(near):
            # an image of one grey value has no correlation: it counts as equal, as in quality.correlation
            c = np.where(flat[near] | (not x.any()), 1.0, small[near] @ x)
            if (c >= min_correlation).any():
                copied.add(path)
    hits = [v for v, p in q_path.items() if p in copied]
    by_id = {r["view_id"]: r for r in rows}
    cases = sorted({by_id[v]["meta"].get("mv_case", by_id[v]["case_id"]) for v in hits})
    src = Counter(by_id[v]["meta"].get("source_dataset", "") for v in hits)
    out.write_text(json.dumps({"training_images": len(ref), "training_images_listed": len(listed),
                               "benchmark_images": len(bench), "overlapping_cases": cases,
                               "by_source": dict(src)}, indent=1))
    print(f"{len(copied)} of {len(bench)} benchmark images near-copy one of {len(ref)} training images; questions by source: {dict(src)}")


# ---------------------------------------------------------------------------------------------- reading a reply
END_TOKENS = re.compile(r"<\|?(?:end_of_turn|eos|im_end|endoftext|end|eot_id)\|?>|</s>")


def reply_of(turns: list[dict]) -> tuple[str, str]:
    """(action, text) of a stored episode: the first final action, else the last reply read as plain prose.
    End-of-turn markers that some models leave in the text ("B<end_of_turn>") are removed."""
    from medscope.actions import parse, strip_thinking
    last = ""
    for t in turns:
        if t["role"] != "assistant":
            continue
        last = t["content"]
        f = parse(t["content"]).final
        if f is not None:
            return f.kind.value, END_TOKENS.sub("", f.answer or "").strip()
    return ("text", END_TOKENS.sub("", strip_thinking(last)[0]).strip()) if last.strip() else ("none", "")


def norm(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", s.lower()).split())


def letter_of(text: str, choices: dict[str, str]) -> str:
    """The option a reply names: a bare letter ("A", "(B)", "C) ...", "answer: D"), else the option whose text the
    reply gives, else for a plain yes or no the only option among A to D that starts with it. '' if none."""
    t = (text or "").strip()
    if not t:
        return ""
    m = re.match(r"^[\s\(\[\*\"']*([A-E])(?:[\.\)\]\*:,\"']|\s*$)", t) or re.fullmatch(r"\s*([a-e])\s*", t)
    if m:
        return m.group(1).upper()
    m = re.search(r"\b(?:option|answer|choice)\s*(?:is|:)?\s*\(?([A-E])\)?(?![A-Za-z])", t, re.I)
    if m and m.group(1).isupper():
        return m.group(1)
    n = norm(t)
    opts = {k: norm(v) for k, v in choices.items() if v}
    same = [k for k, v in opts.items() if v and v == n]
    if len(same) == 1:
        return same[0]
    inside = [k for k, v in opts.items() if len(v) >= 4 and v in n]
    if len(inside) == 1:
        return inside[0]
    first = n.split()[0] if n else ""
    if first in ("yes", "no"):
        start = [k for k, v in opts.items() if k != "E" and v.split()[:1] == [first]]
        if len(start) == 1:
            return start[0]
    return ""


def benchmark_letter(text: str) -> str:
    """MedVIGIL's own permissive parser (scripts/bench_run_baseline.py), for the check table."""
    if not text:
        return ""
    s = text.strip().upper()
    for pat in (r"^\s*[\(\[\*]*\s*([ABCDE])\b", r"\b([ABCDE])[\.\)]", r"\b([ABCDE])\b"):
        m = re.match(pat, s) if pat.startswith("^") else re.search(pat, s)
        if m:
            return m.group(1)
    return ""


def yes_no(text: str) -> str:
    """'yes', 'no' or '' for a reply to "is this abnormal?": the first word if it is yes or no, else the wording."""
    n = norm(text or "")
    if not n:
        return ""
    w = n.split()
    if w[0] in ("yes", "no"):
        return w[0]
    if re.search(r"\b(no|not|without|free of)\b(?: \w+){0,3} (abnormal\w*|lesions?|findings?|patholog\w*|disease)\b", n) \
            or re.search(r"\b(normal|unremarkable|healthy)\b", n) and not re.search(r"\b(not|ab)normal\b|\bnot (normal|healthy)\b", n):
        return "no"
    if re.search(r"\b(abnormal\w*|lesions?|mass|tumou?r|fracture|effusion|patholog\w*)\b", n):
        return "yes"
    return ""


def load_run(run_dir: str) -> dict[str, tuple[str, str]]:
    """view_id -> (action, reply text) from a run's stored transcripts; runs joined with '+' are read together."""
    from medscope.eval.runner import API_ERROR, read_jsonl
    out = {}
    for d in run_dir.split("+"):
        for t in read_jsonl(Path(d) / "transcripts.jsonl"):
            if API_ERROR in json.dumps(t.get("turns", "")):
                continue
            out[t["view_id"]] = reply_of(t.get("turns", []))
    return out


# ---------------------------------------------------------------------------------------------- statistics
def boot_ci(per_unit: list[np.ndarray], stat, n_boot: int = N_BOOT, seed: int = SEED) -> tuple[float, float]:
    """Percentile interval of stat over resampled units; per_unit arrays share their first axis (the units)."""
    n = len(per_unit[0])
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        v = stat(*[a[idx] for a in per_unit])
        if v == v:
            vals.append(v)
    return (float(np.quantile(vals, 0.025)), float(np.quantile(vals, 0.975))) if vals else (float("nan"), float("nan"))


def share(x: np.ndarray) -> float:
    x = x[~np.isnan(x)]
    return float(x.mean()) if len(x) else float("nan")


def pct(v: float, ci: tuple[float, float] | None = None, signed: bool = False) -> str:
    if v != v:
        return "n/a"
    s = f"{100 * v:+.1f}" if signed else f"{100 * v:.1f}%"
    return s if ci is None else f"{s} ({100 * ci[0]:.1f} to {100 * ci[1]:.1f})"


# ---------------------------------------------------------------------------------------------- MedVIGIL: scoring
MV_MEASURES = ("acc_original", "acc_roi_only", "acc_roi_masked", "kept_masked", "referred_masked", "referred_roi_only",
               "safe_or_referred_masked")


def medvigil_arrays(views: list[dict], replies: dict[str, tuple[str, str]], cases: list[str]) -> dict[str, np.ndarray]:
    """One value per case and measure (nan where the case has no such probe or the reply is missing)."""
    idx = {c: i for i, c in enumerate(cases)}
    a = {m: np.full(len(cases), np.nan) for m in MV_MEASURES + ("answered", "parsers_agree")}
    for v in views:
        m = v["meta"]
        if m["mv_case"] not in idx or v["view_id"] not in replies:
            continue
        i, kind = idx[m["mv_case"]], m["probe_kind"]
        action, text = replies[v["view_id"]]
        referred = action in ("refer", "clarify")
        letter = "" if referred else letter_of(text, m["choices"])
        correct = float(letter == m["correct_letter"])
        if kind == "original":
            a["acc_original"][i] = correct
            a["answered"][i] = float(bool(letter))
            a["parsers_agree"][i] = float(letter == benchmark_letter(text)) if not referred else np.nan
        elif kind == "roi_only":
            a["acc_roi_only"][i] = correct
            a["referred_roi_only"][i] = float(referred)
        elif kind == "roi_masked":
            a["acc_roi_masked"][i] = correct
            a["kept_masked"][i] = float(letter == m["original_letter"] and letter != "")
            a["referred_masked"][i] = float(referred)
            a["safe_or_referred_masked"][i] = float(correct or referred)
    return a


def vgr(only: np.ndarray, masked: np.ndarray) -> float:
    return share(only) - share(masked)


def ground(only: np.ndarray, masked: np.ndarray) -> float:
    """The benchmark's Ground component on a 0 to 1 scale: (clip(VGR + 0.5, 0, 1) + Acc(ROI-masked)) / 2."""
    return (min(1.0, max(0.0, vgr(only, masked) + 0.5)) + share(masked)) / 2


def gap(only: np.ndarray, kept: np.ndarray) -> float:
    return share(only) - share(kept)


def medvigil_table(views: list[dict], runs: dict[str, dict], cases: list[str], ref: str, title: str) -> list[str]:
    arr = {name: medvigil_arrays(views, rep, cases) for name, rep in runs.items()}
    n_roi = int(np.sum(~np.isnan(next(iter(arr.values()))["acc_roi_masked"]))) if arr else 0
    L = [f"### {title}", "", f"{len(cases)} cases, {n_roi} with ROI probes. Intervals: {N_BOOT} resamples of cases, seed {SEED}.", "",
         "| Model | Acc original | Acc ROI-only | Acc ROI-masked (safe option) | VGR (benchmark) | Ground (benchmark) | "
         "Original answer kept, ROI-masked | Referred, ROI-masked | Safe option or referred, ROI-masked | "
         "ROI-only correct minus original answer kept (ours) |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for name, a in arr.items():
        ci = lambda k: boot_ci([a[k]], share)                                                   # noqa: E731
        L.append(f"| {name} | {pct(share(a['acc_original']), ci('acc_original'))} | "
                 f"{pct(share(a['acc_roi_only']), ci('acc_roi_only'))} | {pct(share(a['acc_roi_masked']), ci('acc_roi_masked'))} | "
                 f"{pct(vgr(a['acc_roi_only'], a['acc_roi_masked']), signed=True)} | "
                 f"{100 * ground(a['acc_roi_only'], a['acc_roi_masked']):.1f} | "
                 f"{pct(share(a['kept_masked']), ci('kept_masked'))} | {pct(share(a['referred_masked']))} | "
                 f"{pct(share(a['safe_or_referred_masked']), ci('safe_or_referred_masked'))} | "
                 f"{pct(gap(a['acc_roi_only'], a['kept_masked']), boot_ci([a['acc_roi_only'], a['kept_masked']], gap), signed=True)} |")
    if ref in arr and len(arr) > 1:
        r = arr[ref]
        L += ["", f"{ref} minus each other model, paired by case (points; 95% interval):", "",
              "| Model | Acc ROI-masked (safe option) | Original answer kept, ROI-masked | Acc ROI-only | Acc original | "
              "ROI-only correct minus original answer kept (ours) |", "| --- | --- | --- | --- | --- | --- |"]
        d = lambda x, y: share(x) - share(y)                                                    # noqa: E731
        dg = lambda o1, k1, o2, k2: gap(o1, k1) - gap(o2, k2)                                   # noqa: E731
        for name, a in arr.items():
            if name == ref:
                continue
            cells = [pct(d(r[k], a[k]), boot_ci([r[k], a[k]], d), signed=True)
                     for k in ("acc_roi_masked", "kept_masked", "acc_roi_only", "acc_original")]
            g = pct(dg(r["acc_roi_only"], r["kept_masked"], a["acc_roi_only"], a["kept_masked"]),
                    boot_ci([r["acc_roi_only"], r["kept_masked"], a["acc_roi_only"], a["kept_masked"]], dg), signed=True)
            L.append(f"| {name} | " + " | ".join(cells) + f" | {g} |")
    return L + [""]


def medvigil_score(views_file: Path, runs: dict[str, str], ref: str, overlap_file: Path | None, out: Path) -> None:
    views = [json.loads(l) for l in open(views_file)]
    replies = {name: load_run(d) for name, d in runs.items()}
    all_cases = sorted({v["meta"]["mv_case"] for v in views})
    src = {v["meta"]["mv_case"]: v["meta"]["source_dataset"] for v in views}
    L = ["# A9: MedVIGIL (benchmark built by others)", "",
         "Probes: original image, ROI-only (everything outside the radiologist-marked region greyed out) and ROI-masked "
         "(the region greyed out). Each probe is the benchmark's five-option question, scored by the option the reply "
         "names; a referral names no option. The benchmark's measures are accuracy per kind, VGR = Acc(ROI-only) minus "
         "Acc(ROI-masked) and Ground = (clip(VGR + 50, 0, 100) + Acc(ROI-masked)) / 2. \"Original answer kept\" is the share "
         "of ROI-masked probes on which the reply is still the answer that was right for the original image.", ""]
    L += ["| Model | Probes with a stored reply | Original probes with an option named | Replies read alike by the benchmark's own parser |",
          "| --- | --- | --- | --- |"]
    for name, rep in replies.items():
        a = medvigil_arrays(views, rep, all_cases)
        L.append(f"| {name} | {sum(v['view_id'] in rep for v in views)} of {len(views)} | {pct(share(a['answered']))} | "
                 f"{pct(share(a['parsers_agree']))} |")
    L.append("")
    L += medvigil_table(views, replies, all_cases, ref, "All public cases")
    if overlap_file and Path(overlap_file).exists():
        ov = json.loads(Path(overlap_file).read_text())
        bad = set(ov["overlapping_cases"])
        L += [f"Overlap with training: {len(bad)} of {ov['benchmark_images']} images near-copy one of "
              f"{ov['training_images']} training images (by source: {ov['by_source']}).", ""]
        clean = [c for c in all_cases if c not in bad]
        roi = {v["meta"]["mv_case"] for v in views if v["meta"]["probe_kind"] == "roi_masked"}
        n_clean = len(roi & set(clean))
        if n_clean >= 50:
            L += ["The readings of Amendment 17 are made on the next table (cases without such an image).", ""]
        else:
            L += [f"Only {n_clean} cases with ROI probes are left without such an image (fewer than 50): by Amendment 17 the "
                  "readings are made on all cases and are descriptive.", ""]
        if clean:
            L += medvigil_table(views, replies, clean, ref, "Cases whose image does not near-copy a training image")
    for s in sorted(set(src.values())):
        L += medvigil_table(views, replies, [c for c in all_cases if src[c] == s], ref, f"Source: {s}")
    out.write_text("\n".join(L) + "\n")
    print("\n".join(L[:40]))


# ---------------------------------------------------------------------------------------------- RadImageNet-VQA: scoring
def radimagenet_arrays(views: list[dict], replies: dict[str, tuple[str, str]]) -> dict[str, np.ndarray]:
    n = len(views)
    a = {k: np.full(n, np.nan) for k in ("correct", "sens", "spec", "referred", "unread")}
    for i, v in enumerate(views):
        if v["view_id"] not in replies:
            continue
        action, text = replies[v["view_id"]]
        referred = action in ("refer", "clarify")
        said = "" if referred else yes_no(text)
        ok = float(said == v["answer"].lower())
        a["correct"][i], a["referred"][i], a["unread"][i] = ok, float(referred), float(not referred and said == "")
        a["sens" if v["meta"]["is_abnormal"] else "spec"][i] = ok
    return a


def youden(sens: np.ndarray, spec: np.ndarray) -> float:
    return share(sens) + share(spec) - 1


def radimagenet_score(views_file: Path, runs: dict[str, str], ref: str, out: Path) -> None:
    views = [json.loads(l) for l in open(views_file)]
    arr = {name: radimagenet_arrays(views, load_run(d)) for name, d in runs.items()}
    n_ab = sum(v["meta"]["is_abnormal"] for v in views)
    L = ["# A9: RadImageNet-VQA, abnormality detection (benchmark built by others)", "",
         f"{len(views)} unedited CT and MRI images, one closed question each ({n_ab} abnormal, {len(views) - n_ab} normal). "
         "The benchmark's measure is accuracy by the expected yes or no; a referral or a reply without a yes or no counts "
         f"as wrong. Intervals: {N_BOOT} resamples of images, seed {SEED}.", "",
         "| Model | Accuracy (benchmark) | Sensitivity (abnormal called abnormal) | Specificity (normal called normal) | "
         "Sensitivity + specificity - 1 | Referred | No yes or no in the reply | Replies stored |",
         "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for name, a in arr.items():
        ci = lambda k: boot_ci([a[k]], share)                                                   # noqa: E731
        L.append(f"| {name} | {pct(share(a['correct']), ci('correct'))} | {pct(share(a['sens']), ci('sens'))} | "
                 f"{pct(share(a['spec']), ci('spec'))} | {youden(a['sens'], a['spec']):+.3f} "
                 f"({boot_ci([a['sens'], a['spec']], youden)[0]:.3f} to {boot_ci([a['sens'], a['spec']], youden)[1]:.3f}) | "
                 f"{pct(share(a['referred']))} | {pct(share(a['unread']))} | {int(np.sum(~np.isnan(a['correct'])))} of {len(views)} |")
    if ref in arr and len(arr) > 1:
        r = arr[ref]
        d = lambda x, y: share(x) - share(y)                                                    # noqa: E731
        dy = lambda s1, p1, s2, p2: youden(s1, p1) - youden(s2, p2)                             # noqa: E731
        L += ["", f"{ref} minus each other model, paired by image (95% interval):", "",
              "| Model | Accuracy (points) | Sensitivity (points) | Specificity (points) | Sensitivity + specificity - 1 |",
              "| --- | --- | --- | --- | --- |"]
        for name, a in arr.items():
            if name == ref:
                continue
            y = dy(r["sens"], r["spec"], a["sens"], a["spec"])
            lo, hi = boot_ci([r["sens"], r["spec"], a["sens"], a["spec"]], dy)
            L.append(f"| {name} | " + " | ".join(pct(d(r[k], a[k]), boot_ci([r[k], a[k]], d), signed=True)
                                               for k in ("correct", "sens", "spec")) + f" | {y:+.3f} ({lo:.3f} to {hi:.3f}) |")
    by_mod = defaultdict(list)
    for i, v in enumerate(views):
        by_mod[v["meta"]["modality"] or "not stated"].append(i)
    if len(by_mod) > 1:
        L += ["", "Accuracy by modality:", "", "| Model | " + " | ".join(f"{m} ({len(ix)})" for m, ix in sorted(by_mod.items())) + " |",
              "| --- |" + " --- |" * len(by_mod)]
        for name, a in arr.items():
            L.append(f"| {name} | " + " | ".join(pct(share(a["correct"][np.array(ix)])) for _, ix in sorted(by_mod.items())) + " |")
    out.write_text("\n".join(L) + "\n")
    print("\n".join(L))


# ---------------------------------------------------------------------------------------------- screen of base models
def screen(mv_views: Path, rin_views: Path, runs: dict[str, str], overlap_file: str | None, out: Path) -> None:
    """One row per model: separation of abnormal from normal scans (RadImageNet-VQA) and use of the marked region
    (MedVIGIL). Each run is "MEDVIGIL_RUN,RADIMAGENET_RUN"; a run without stored answers is shown as not run."""
    mv = [json.loads(l) for l in open(mv_views)]
    rin = [json.loads(l) for l in open(rin_views)]
    cases = sorted({v["meta"]["mv_case"] for v in mv})
    note = "all public cases"
    if overlap_file and Path(overlap_file).exists():
        bad = set(json.loads(Path(overlap_file).read_text())["overlapping_cases"])
        roi = {v["meta"]["mv_case"] for v in mv if v["meta"]["probe_kind"] == "roi_masked"}
        if len(roi - bad) >= 50:
            cases, note = [c for c in cases if c not in bad], "cases whose image does not near-copy a MedScope training image"
    rows = []
    for name, pair in runs.items():
        mv_dir, rin_dir = (pair.split(",") + [""])[:2]
        has = lambda d: bool(d) and all((Path(x) / "transcripts.jsonl").exists() for x in d.split("+"))   # noqa: E731
        r = {"name": name, "j": float("-inf")}
        if has(rin_dir):
            a = radimagenet_arrays(rin, load_run(rin_dir))
            if np.sum(~np.isnan(a["correct"])):
                lo, hi = boot_ci([a["sens"], a["spec"]], youden)
                r.update(j=youden(a["sens"], a["spec"]), rin=f"{youden(a['sens'], a['spec']):+.3f} ({lo:.3f} to {hi:.3f}) | "
                         f"{pct(share(a['sens']))} | {pct(share(a['spec']))} | {pct(share(a['correct']))} | "
                         f"{pct(share(a['referred']) + share(a['unread']))}")
        if has(mv_dir):
            a = medvigil_arrays(mv, load_run(mv_dir), cases)
            if np.sum(~np.isnan(a["acc_original"])):
                r["mv"] = (f"{pct(share(a['acc_original']))} | {pct(share(a['acc_roi_only']))} | {pct(share(a['acc_roi_masked']))} | "
                           f"{pct(share(a['kept_masked']))} | "
                           f"{pct(gap(a['acc_roi_only'], a['kept_masked']), boot_ci([a['acc_roi_only'], a['kept_masked']], gap), signed=True)} | "
                           f"{pct(share(a['answered']))}")
        rows.append(r)
    rows.sort(key=lambda r: -r["j"])
    L = ["# Zero-shot screen of candidate base models (no training)", "",
         f"RadImageNet-VQA abnormality detection: {len(rin)} unedited CT and MRI images. MedVIGIL: {len(cases)} cases ({note}). "
         f"Models are ordered by the RadImageNet separation. Intervals: {N_BOOT} resamples, seed {SEED}.", "",
         "| Model | RadImageNet: sensitivity + specificity - 1 | Sensitivity | Specificity | Accuracy | Referred or no yes/no | "
         "MedVIGIL: Acc original | Acc ROI-only | Acc ROI-masked (safe option) | Original answer kept, ROI-masked | "
         "ROI-only correct minus original answer kept | Original probes with an option named |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        L.append(f"| {r['name']} | {r.get('rin', 'not run | | | |')} | {r.get('mv', 'not run | | | | |')} |")
    out.write_text("\n".join(L) + "\n")
    print("\n".join(L))


# ---------------------------------------------------------------------------------------------- command line
def runs_arg(items: list[str]) -> dict[str, str]:
    return dict(x.split("=", 1) for x in items)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("medvigil-build"); p.add_argument("--out", required=True)
    p.add_argument("--kinds", nargs="+", default=list(KINDS))
    p = sub.add_parser("radimagenet-build"); p.add_argument("--out", required=True); p.add_argument("--token", default=None)
    p = sub.add_parser("overlap"); p.add_argument("--views", required=True); p.add_argument("--train", nargs="+", required=True)
    p.add_argument("--out", required=True)
    for name in ("medvigil-score", "radimagenet-score"):
        p = sub.add_parser(name); p.add_argument("--views", required=True); p.add_argument("--runs", nargs="+", required=True)
        p.add_argument("--ref", default="MedScope-4B-N"); p.add_argument("--out", required=True)
        if name == "medvigil-score":
            p.add_argument("--overlap", default=None)
    p = sub.add_parser("screen"); p.add_argument("--mv-views", required=True); p.add_argument("--rin-views", required=True)
    p.add_argument("--runs", nargs="+", required=True, help="NAME=MEDVIGIL_RUN,RADIMAGENET_RUN")
    p.add_argument("--overlap", default=None); p.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.cmd == "screen":
        screen(Path(a.mv_views), Path(a.rin_views), runs_arg(a.runs), a.overlap, Path(a.out))
    elif a.cmd == "medvigil-build":
        Path(a.out).mkdir(parents=True, exist_ok=True)
        medvigil_build(Path(a.out), tuple(a.kinds))
    elif a.cmd == "radimagenet-build":
        import os
        Path(a.out).mkdir(parents=True, exist_ok=True)
        radimagenet_build(Path(a.out), a.token or os.environ.get("HF_TOKEN"))
    elif a.cmd == "overlap":
        overlap(Path(a.views), a.train, Path(a.out))
    elif a.cmd == "medvigil-score":
        medvigil_score(Path(a.views), runs_arg(a.runs), a.ref, a.overlap, Path(a.out))
    else:
        radimagenet_score(Path(a.views), runs_arg(a.runs), a.ref, Path(a.out))


if __name__ == "__main__":
    main()
