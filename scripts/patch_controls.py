"""Is it the patch, or what is left of the lesion? And does the way of removing it matter? (R45, R46, R52;
docs/REVIEW_EXPERIMENTS.md, Amendments 22 and 23)

sham (R45)  A lesion-free main-test image gets the edit of a lesion case: the same tool (LaMa), the shape of that case's
            erased region, at the same relative position. Nothing is removed, so the finding stays absent. The donor is a
            lesion case of the same source and, where one exists, the same question; the shape is moved by the smallest
            step needed to lie on tissue.
wide (R46)  A lesion main-test image is erased again with a wider edit: the lesion mask grown by 5 pixels plus the larger of
            10 pixels and half the lesion's equivalent radius, at most 35% of the image. What an erasure with the standard
            margin of 5 pixels may leave at the lesion's border goes with it.
operator (R52)  The erased view and the control edit of a main-test case made again, at the same two places, with a way of
            removing used by earlier tests: "box" covers the bounding box of the region in black; "blur" blurs the region
            strongly. Only cases whose question names the finding.

    python scripts/patch_controls.py sham --views TEST_VIEWS... --negatives TEST_NEG... --out DIR
    python scripts/patch_controls.py wide --views TEST_VIEWS... --out DIR
    python scripts/patch_controls.py operator --operator box|blur --views TEST_VIEWS... --out DIR
    -> DIR/views.jsonl, DIR/dropped.jsonl, DIR/report.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

MARGIN, MIN_TISSUE, MAX_EDIT = 5, 0.9, 0.35


def resized(mask: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    if mask.shape == shape:
        return mask
    from PIL import Image
    return np.asarray(Image.fromarray(mask.astype(np.uint8) * 255).resize((shape[1], shape[0]), Image.NEAREST)) > 127


def shift_to_tissue(mask: np.ndarray, tissue: np.ndarray, need: float = MIN_TISSUE) -> np.ndarray | None:
    """The mask at the nearest position (whole mask inside the image) where at least `need` of it lies on tissue."""
    ys, xs = np.nonzero(mask)
    if not len(ys):
        return None
    y0, x0 = ys.min(), xs.min()
    patch = mask[y0:ys.max() + 1, x0:xs.max() + 1]
    (ph, pw), (h, w) = patch.shape, tissue.shape
    if ph > h or pw > w:
        return None
    step = max(1, min(h, w) // 100)
    pos = sorted(((y, x) for y in sorted({y0, *range(0, h - ph + 1, step)}) for x in sorted({x0, *range(0, w - pw + 1, step)})
                  if y <= h - ph and x <= w - pw), key=lambda p: (p[0] - y0) ** 2 + (p[1] - x0) ** 2)
    area = patch.sum()
    for y, x in pos:
        if (tissue[y:y + ph, x:x + pw] & patch).sum() >= need * area:
            out = np.zeros_like(tissue)
            out[y:y + ph, x:x + pw] = patch
            return out
    return None


def donor_for(neg, lesions: list, source_of) -> tuple[object, bool] | None:
    """(lesion case, same question?) for a lesion-free image: same source, same question if there is one."""
    from medscope.data.loaders.common import stable_index
    pool = [v for v in lesions if source_of(v.case_id) == source_of(neg.case_id)]
    same = [v for v in pool if v.question.strip().lower() == neg.question.strip().lower()]
    use = same or pool
    return (use[stable_index(neg.case_id + "#donor", len(use))], bool(same)) if use else None


def wide_margin(lesion: np.ndarray) -> int:
    return MARGIN + max(10, round(0.5 * float(np.sqrt(lesion.sum() / np.pi))))


def wide_mask(lesion: np.ndarray, limit: float = MAX_EDIT) -> tuple[np.ndarray, int]:
    from medscope.data.counterfactual import dilate
    m = wide_margin(lesion)
    out = dilate(lesion, m)
    while out.sum() > limit * out.size and m > MARGIN:
        m -= 1
        out = dilate(lesion, m)
    return out, m


def save(image: np.ndarray, mask: np.ndarray, folder: Path, name: str) -> tuple[str, str]:
    from PIL import Image
    folder.mkdir(parents=True, exist_ok=True)
    ip, mp = folder / f"{name}.png", folder / f"{name}_edit_mask.png"
    Image.fromarray(mask.astype(np.uint8) * 255).save(mp)
    Image.fromarray(image).save(ip)
    return str(ip), str(mp)


def finish(out: Path, views: list, dropped: list, extra: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "views.jsonl").write_text("".join(json.dumps(v.to_dict()) + "\n" for v in views))
    (out / "dropped.jsonl").write_text("".join(json.dumps(r) + "\n" for r in dropped))
    rep = {"views": len(views), "dropped": len(dropped), **extra}
    (out / "report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep))


def build_sham(views_files: list[str], neg_files: list[str], out: Path, tool: str) -> None:
    from medscope.colab import dataset_of
    from medscope.data.counterfactual import dilate, foreground_mask
    from medscope.data.inpaint import get_inpainter
    from medscope.data.schema import ViewKind, mask_to_box
    from medscope.data.views import load_image
    from medscope.eval.runner import load_views
    from reinpaint_views import _load_mask
    fill = get_inpainter(tool)
    lesions = sorted((v for f in views_files for v in load_views(f) if v.kind is ViewKind.TARGET_REMOVAL), key=lambda v: v.case_id)
    negs = [v for f in neg_files for v in load_views(f) if v.kind is ViewKind.NATURAL_NEGATIVE]
    kept, dropped, same = [], [], 0
    for i, v in enumerate(sorted(negs, key=lambda v: v.view_id)):
        d = donor_for(v, lesions, dataset_of)
        if d is None:
            dropped.append({"view_id": v.view_id, "reason": "no lesion case of this source"})
            continue
        donor, same_q = d
        img = load_image(v.image_path)
        src = load_image(donor.image_path)
        shape = dilate(_load_mask(donor.meta["lesion_mask"], src.shape[:2]), MARGIN)
        mask = shift_to_tissue(resized(shape, img.shape[:2]), foreground_mask(img))
        if mask is None:
            dropped.append({"view_id": v.view_id, "reason": "no position on tissue"})
            continue
        ip, mp = save(fill(img, mask), mask, out / "images", v.case_id)
        kept.append(replace(v, view_id=f"{v.view_id}#sham", image_path=ip,
                            meta={**v.meta, "edit_box": mask_to_box(mask), "edit_mask": mp, "donor": donor.case_id,
                                  "donor_same_question": same_q, "unedited_view": v.view_id}))
        same += same_q
        if (i + 1) % 50 == 0:
            print(f"  {i + 1}/{len(negs)} lesion-free images", flush=True)
    finish(out, kept, dropped, {"donor with the same question": same,
                                "by source": dict(Counter(dataset_of(v.case_id) for v in kept))})


def build_wide(views_files: list[str], out: Path, tool: str) -> None:
    from medscope.data.inpaint import get_inpainter
    from medscope.data.schema import ViewKind, mask_to_box
    from medscope.data.views import load_image
    from medscope.eval.runner import load_views
    from reinpaint_views import _load_mask
    fill = get_inpainter(tool)
    todo = sorted((v for f in views_files for v in load_views(f) if v.kind is ViewKind.TARGET_REMOVAL), key=lambda v: v.case_id)
    kept, dropped, grow, share = [], [], [], []
    for i, v in enumerate(todo):
        try:
            img = load_image(v.meta["original_image"])
            lesion = _load_mask(v.meta["lesion_mask"], img.shape[:2])
            mask, m = wide_mask(lesion)
            if m <= MARGIN or not lesion.any():
                dropped.append({"case_id": v.case_id, "reason": "no room for a wider edit"})
                continue
            ip, mp = save(fill(img, mask), mask, out / "images", v.case_id)
        except (OSError, KeyError, ValueError) as e:
            dropped.append({"case_id": v.case_id, "reason": str(e)})
            continue
        grow.append(m)
        share.append(float(mask.mean()))
        kept.append(replace(v, view_id=f"{v.view_id}#wide", image_path=ip,
                            meta={**v.meta, "edit_box": mask_to_box(mask), "edit_mask": mp, "margin": m}))
        if (i + 1) % 50 == 0:
            print(f"  {i + 1}/{len(todo)} cases", flush=True)
    finish(out, kept, dropped, {"median margin (pixels)": float(np.median(grow)) if grow else None,
                                "median share of the image edited": round(float(np.median(share)), 4) if share else None})


def box_out(image: np.ndarray, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The bounding box of the region in black, and the pixels covered."""
    ys, xs = np.nonzero(mask)
    m = np.zeros_like(mask)
    m[ys.min():ys.max() + 1, xs.min():xs.max() + 1] = True
    out = image.copy()
    out[m] = 0
    return out, m


def blur_out(image: np.ndarray, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The region itself blurred (Gaussian, sigma a quarter of the region's longer side, at least 5 pixels)."""
    import cv2
    ys, xs = np.nonzero(mask)
    sigma = max(5.0, (max(ys.max() - ys.min(), xs.max() - xs.min()) + 1) / 4)
    soft = cv2.GaussianBlur(image, (0, 0), sigma)
    out = image.copy()
    out[mask] = soft[mask]
    return out, mask


OPERATORS = {"box": box_out, "blur": blur_out}


def build_operator(name: str, views_files: list[str], out: Path) -> None:
    from medscope.data.schema import ViewKind, mask_to_box
    from medscope.data.views import load_image
    from medscope.eval.runner import load_views
    from question_type import question_type
    from reinpaint_views import _load_mask, edit_mask
    todo = sorted((v for f in views_files for v in load_views(f) if v.kind in (ViewKind.TARGET_REMOVAL, ViewKind.RANDOM_REMOVAL)
                   and question_type(v.question) == "finding-specific"), key=lambda v: v.view_id)
    kept, dropped = [], []
    for v in todo:
        img = load_image(v.meta["original_image"])
        lesion = _load_mask(v.meta["lesion_mask"], img.shape[:2])
        edited, m = OPERATORS[name](img, edit_mask(v, lesion))
        if v.kind is ViewKind.RANDOM_REMOVAL and (m & lesion).any():      # a box can reach the lesion where its shape did not
            dropped.append({"view_id": v.view_id, "reason": "the control would touch the lesion"})
            continue
        ip, mp = save(edited, m, out / "images", f"{v.case_id}_{v.kind.value}")
        kept.append(replace(v, view_id=f"{v.view_id}#{name}", image_path=ip, meta={**v.meta, "edit_box": mask_to_box(m), "edit_mask": mp}))
    pairs = Counter(v.case_id for v in kept)
    kept = [v for v in kept if pairs[v.case_id] == 2]
    finish(out, kept, dropped, {"operator": name, "cases": len(kept) // 2})


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("sham", "wide"):
        a = sub.add_parser(name)
        a.add_argument("--views", nargs="+", required=True)
        a.add_argument("--out", required=True)
        a.add_argument("--inpainter", default="lama", choices=["lama", "telea"])
        if name == "sham":
            a.add_argument("--negatives", nargs="+", required=True)
    a = sub.add_parser("operator")
    a.add_argument("--operator", required=True, choices=sorted(OPERATORS))
    a.add_argument("--views", nargs="+", required=True)
    a.add_argument("--out", required=True)
    args = ap.parse_args()
    if args.cmd == "operator":
        build_operator(args.operator, args.views, Path(args.out))
    elif args.cmd == "sham":
        build_sham(args.views, args.negatives, Path(args.out), args.inpainter)
    else:
        build_wide(args.views, Path(args.out), args.inpainter)


if __name__ == "__main__":
    main()
