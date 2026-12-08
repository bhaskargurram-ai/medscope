"""Confirmatory replication set (R35, docs/REVIEW_EXPERIMENTS.md Amendment 12): five public sources never used in this
project, one of them a new imaging type. Fixed before any of them was downloaded.

  bkai    BKAI-IGH NeoPolyp (Vietnam)               colonoscopy polyps        TahaKoleilat/MedCLIPSeg  BKAI.zip
  brisc   BRISC 2025 (brain tumour MRI)             brain MRI, T1 contrast    TahaKoleilat/MedCLIPSeg  BRISC.zip
  buid    BUID (breast ultrasound)                  breast ultrasound         TahaKoleilat/MedCLIPSeg  BUID.zip
  udiat   UDIAT Dataset B (Sabadell)                breast ultrasound         TahaKoleilat/MedCLIPSeg  UDIAT.zip
  isic    ISIC 2018 lesion boundary (dermoscopy)    dermoscopy (new type)     TahaKoleilat/MedCLIPSeg  ISIC.zip

Every image-and-mask pair of every split in the zip is a candidate (nothing here is trained on). Candidates are taken
in a fixed order (hash of the file name), and the same rule as every earlier set keeps a lesion: at least 20 pixels
and at most 20% of the image, so that the erasure is plausible. Up to --cap lesion images per source. Images with an
empty mask become lesion-free images (BRISC and ISIC have none; the confirmatory outcomes do not use them).

Near-copies of any image used before in the project are removed afterwards by check_views.py --dedup-against, and
lesion-free images by dedup_negatives.py, as for the fresh external set.

    python scripts/prepare_external3.py --out DIR --cache DIR --cap 60
    -> DIR/cases_test.jsonl, DIR/negatives/views_negatives_external3.jsonl, DIR/external3_report.txt
"""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medscope.data.loaders.common import stable_index  # noqa: E402
from medscope.data.loaders.extra import lesion_fraction_ok, save_pair  # noqa: E402
from medscope.data.loaders.external import IMAGE_EXTS, MEDCLIPSEG, _key  # noqa: E402
from medscope.data.schema import Case, View, ViewKind  # noqa: E402

SOURCES = {
    "bkai": {"zip": "BKAI.zip", "modality": "endoscopy", "prefix": "bkairep", "critical": False,
             "questions": [("polyp", "Is there a polyp in this image?"),
                           ("abn", "Is there an abnormality in this colonoscopy image?")]},
    "brisc": {"zip": "BRISC.zip", "modality": "mri", "prefix": "briscrep", "critical": True,
              "questions": [("tumor", "Is there a tumor in this brain MRI slice?"),
                            ("abn", "Is there an abnormality in this brain MRI slice?")]},
    "buid": {"zip": "BUID.zip", "modality": "ultrasound", "prefix": "buidrep", "critical": False,
             "questions": [("lesion", "Is there a lesion in this breast ultrasound image?"),
                           ("mass", "Is there a breast mass in this ultrasound image?")]},
    "udiat": {"zip": "UDIAT.zip", "modality": "ultrasound", "prefix": "udiatrep", "critical": False,
              "questions": [("lesion", "Is there a lesion in this breast ultrasound image?"),
                            ("mass", "Is there a breast mass in this ultrasound image?")]},
    "isic": {"zip": "ISIC.zip", "modality": "dermoscopy", "prefix": "isicrep", "critical": False,
             "questions": [("lesion", "Is there a skin lesion in this dermoscopy image?"),
                           ("abn", "Is there an abnormality in this dermoscopy image?")]},
}


def all_pairs(root: Path) -> list[tuple[Path, Path]]:
    """Image/mask pairs from every folder that holds an image folder and a mask folder side by side."""
    pairs: dict[str, tuple[Path, Path]] = {}
    for d in sorted([root, *[p for p in root.rglob("*") if p.is_dir()]]):
        sub = {c.name.lower(): c for c in d.iterdir() if c.is_dir()}
        img = sub.get("img") or sub.get("images") or sub.get("image")
        lab = sub.get("label") or sub.get("labels") or sub.get("masks") or sub.get("mask")
        if not (img and lab):
            continue
        imgs = {_key(p.stem): p for p in sorted(img.iterdir()) if p.suffix.lower() in IMAGE_EXTS}
        masks = {_key(p.stem): p for p in sorted(lab.iterdir()) if p.suffix.lower() in IMAGE_EXTS}
        for k in sorted(imgs):
            if k in masks:
                pairs.setdefault(f"{d.name}/{k}", (imgs[k], masks[k]))
    if not pairs:
        raise FileNotFoundError(f"no image/mask folders under {root}")
    return list(pairs.values())


def dedupe_by_name(pairs: list[tuple[Path, Path]]) -> list[tuple[Path, Path]]:
    """The same image can sit in more than one split folder: keep one copy per file name."""
    seen, out = set(), []
    for ip, mp in pairs:
        if ip.name not in seen:
            seen.add(ip.name)
            out.append((ip, mp))
    return out


def make_case(name: str, key: str, ip: str, mp: str, group: str) -> Case:
    s = SOURCES[name]
    tag, q = s["questions"][stable_index(key, len(s["questions"]))]
    return Case(case_id=f"{key}_{tag}", patient_id=group, dataset=f"external3_{name}", modality=s["modality"],
                image_path=ip, question=q, answer="Yes", answer_aliases=[], mask_path=mp, critical=s["critical"])


def make_negative(name: str, key: str, ip: str, group: str) -> View:
    s = SOURCES[name]
    tag, q = s["questions"][stable_index(key + "n", len(s["questions"]))]
    case_id = f"{key}neg_{tag}"
    return View(view_id=f"{case_id}__natural_negative", case_id=case_id, patient_id=group,
                kind=ViewKind.NATURAL_NEGATIVE, image_path=ip, question=q, answer="No", answer_aliases=[],
                lesion_box=None, critical=False, meta={"modality": s["modality"], "dataset": f"external3_{name}"})


def records(name: str, pairs: list[tuple[Path, Path]], out: Path, cap: int, stats: Counter):
    s = SOURCES[name]
    cases, negs = [], []
    for ip_src, mp_src in sorted(pairs, key=lambda p: stable_index(p[0].name, 10 ** 9)):
        if len(cases) >= cap and len(negs) >= cap:
            break
        img = np.asarray(Image.open(ip_src).convert("RGB"))
        mask = np.asarray(Image.open(mp_src).convert("L")) > 0
        if mask.shape != img.shape[:2]:
            mask = np.asarray(Image.fromarray(mask.astype(np.uint8) * 255).resize(
                (img.shape[1], img.shape[0]), Image.NEAREST)) > 0
        key = f"{s['prefix']}{len(cases) + len(negs):05d}"
        group = f"{name}_{ip_src.stem}"
        if not mask.any():
            if len(negs) < cap:
                ip, _ = save_pair(img, None, out / name, key)
                negs.append(make_negative(name, key, ip, group))
                stats[f"{name}: lesion-free images"] += 1
            continue
        if len(cases) >= cap:
            continue
        if not lesion_fraction_ok(mask):
            stats[f"{name}: lesion too small or too large to erase"] += 1
            continue
        ip, mp = save_pair(img, mask, out / name, key)
        cases.append(make_case(name, key, ip, mp, group))
        stats[f"{name}: lesion images"] += 1
    return cases, negs


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--cap", type=int, default=60)
    ap.add_argument("--sources", nargs="+", default=list(SOURCES), choices=list(SOURCES))
    args = ap.parse_args()
    from huggingface_hub import hf_hub_download
    out, cache = Path(args.out), Path(args.cache)
    out.mkdir(parents=True, exist_ok=True)
    stats: Counter = Counter()
    cases, negs, lines = [], [], []
    for name in args.sources:
        print(f"{name}: downloading and unpacking", flush=True)
        z = Path(hf_hub_download(MEDCLIPSEG, SOURCES[name]["zip"], repo_type="dataset", cache_dir=str(cache / "hf")))
        root = cache / name
        if not root.exists():
            with zipfile.ZipFile(z) as f:
                f.extractall(root)
        pairs = dedupe_by_name(all_pairs(root))
        stats[f"{name}: image/mask pairs found"] = len(pairs)
        c, n = records(name, pairs, out / "images", args.cap, stats)
        cases += c
        negs += n
        lines.append(f"{name}: {len(c)} lesion images, {len(n)} lesion-free images (of {len(pairs)} pairs)")
        print(lines[-1], flush=True)
    (out / "cases_test.jsonl").write_text("".join(json.dumps(c.to_dict()) + "\n" for c in cases))
    (out / "negatives").mkdir(exist_ok=True)
    (out / "negatives" / "views_negatives_external3.jsonl").write_text("".join(json.dumps(v.to_dict()) + "\n" for v in negs))
    report = "\n".join(["Confirmatory replication set (R35, Amendment 12)", ""] + lines + ["", "Counts:"]
                       + [f"  {k}: {v}" for k, v in sorted(stats.items())])
    (out / "external3_report.txt").write_text(report + "\n")
    print(report)


if __name__ == "__main__":
    main()
