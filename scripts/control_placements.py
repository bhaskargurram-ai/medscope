"""Does ESG depend on where the control edit was placed? (R41, docs/REVIEW_EXPERIMENTS.md Amendment 15)

In the main test every lesion case has one control edit: the erased region's shape, filled by the same tool (LaMa), at
one random position in tissue away from the lesion. This script makes two further control edits per case, with the
same shape and tool, and re-scores ESG with each in place of the original control. The erased images and their stored
answers are not touched.

  * second placement ("p2"): another random position, drawn as the first was (tissue, away from the lesion), that
    does not overlap the first control edit;
  * texture-matched placement ("tm"): of up to 40 valid positions, the one whose grey-level mean and standard
    deviation inside the shape are closest to those of the tissue in a 15-pixel ring around the lesion, so that the
    control is filled in tissue that looks like the tissue the erasure was filled from.

    python scripts/control_placements.py build --views TEST_VIEWS... --out DIR
        -> DIR/p2/views.jsonl, DIR/tm/views.jsonl (control-edited views only), DIR/dropped.jsonl, DIR/report.json
    python scripts/control_placements.py score --results RESULTS --commercial NAME=main_run,p2_run,tm_run ...
        [--other NAME=main_run,p2_run,tm_run ...] --out report.md

Reading, fixed before any run: ESG is taken not to depend on the control placement if, for every commercial model and
both further placements, ESG differs from the ESG with the original control by at most 0.05 in absolute value.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

MARGIN = 5            # as in build_views: the edit shape is the lesion mask dilated by 5 pixels
KEEP_AWAY = 10        # as in make_random_removal: no control within 10 further pixels of the lesion
MIN_TISSUE = 0.9      # as in make_random_removal: at least 90% of the shape on tissue
RING = 15             # width in pixels of the ring of tissue around the lesion that the texture match refers to
CANDIDATES = 40       # valid positions compared for the texture match
MAX_TRIES = 4000
TOLERANCE = 0.05      # the reading: largest accepted change of ESG
PLACEMENTS = ("p2", "tm")
LABEL = {"orig": "original control", "p2": "second placement", "tm": "texture-matched placement"}


# ---------------------------------------------------------------------------------------------- placement

def grey(image: np.ndarray) -> np.ndarray:
    return image.astype(np.float32) if image.ndim == 2 else image[..., :3].astype(np.float32).mean(axis=-1)


def shape_patch(edit_shape: np.ndarray) -> np.ndarray:
    ys, xs = np.nonzero(edit_shape)
    return edit_shape[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def place(patch: np.ndarray, pos: tuple[int, int], size: tuple[int, int]) -> np.ndarray:
    out = np.zeros(size, dtype=bool)
    out[pos[0]:pos[0] + patch.shape[0], pos[1]:pos[1] + patch.shape[1]] = patch
    return out


def valid_positions(patch: np.ndarray, forbidden: np.ndarray, tissue: np.ndarray, rng: np.random.Generator,
                    n: int = CANDIDATES, max_tries: int = MAX_TRIES) -> list[tuple[int, int]]:
    """Up to n distinct positions, in the order drawn, where the shape avoids `forbidden` and lies on tissue."""
    ph, pw = patch.shape
    h, w = tissue.shape
    if ph >= h or pw >= w:
        return []
    area, found, seen = patch.sum(), [], set()
    for _ in range(max_tries):
        pos = (int(rng.integers(0, h - ph + 1)), int(rng.integers(0, w - pw + 1)))
        if pos in seen:
            continue
        seen.add(pos)
        win = (slice(pos[0], pos[0] + ph), slice(pos[1], pos[1] + pw))
        if (forbidden[win] & patch).any() or (tissue[win] & patch).sum() < MIN_TISSUE * area:
            continue
        found.append(pos)
        if len(found) == n:
            break
    return found


def stats(g: np.ndarray, mask: np.ndarray) -> tuple[float, float]:
    xs = g[mask]
    return (float(xs.mean()), float(xs.std())) if xs.size else (float("nan"), float("nan"))


def texture_distance(g: np.ndarray, mask: np.ndarray, ref: tuple[float, float]) -> float:
    """Difference in grey-level mean plus difference in grey-level standard deviation (0-255 scale)."""
    m, s = stats(g, mask)
    return abs(m - ref[0]) + abs(s - ref[1])


def choose(g: np.ndarray, patch: np.ndarray, positions: list[tuple[int, int]], first: np.ndarray,
           ref: tuple[float, float]) -> dict:
    """The second placement (first drawn position clear of the first control) and the texture-matched one."""
    size = g.shape
    p2 = next((p for p in positions if not (place(patch, p, size) & first).any()), None)
    tm, best = None, float("inf")
    if ref[0] == ref[0]:
        for p in positions:
            d = texture_distance(g, place(patch, p, size), ref)
            if d < best:
                tm, best = p, d
    return {"p2": p2, "tm": tm}


def placements_for(image: np.ndarray, lesion: np.ndarray, first: np.ndarray, seed: int) -> tuple[dict, dict]:
    """Masks of the further control edits of one case, and what was measured while choosing them."""
    from medscope.data.counterfactual import dilate, foreground_mask
    g, tissue = grey(image), foreground_mask(image)
    patch = shape_patch(dilate(lesion, MARGIN))
    positions = valid_positions(patch, dilate(lesion, MARGIN + KEEP_AWAY), tissue, np.random.default_rng(seed))
    ring = dilate(lesion, MARGIN + RING) & ~dilate(lesion, MARGIN) & tissue
    ref = stats(g, ring)
    picked = choose(g, patch, positions, first, ref)
    masks = {k: place(patch, p, lesion.shape) for k, p in picked.items() if p is not None}
    info = {"candidates": len(positions),
            "texture_distance": {k: round(texture_distance(g, m, ref), 2) for k, m in {"orig": first, **masks}.items()}
            if ref[0] == ref[0] else {}}
    return masks, info


# ---------------------------------------------------------------------------------------------- build

def build(views_files: list[str], out: Path) -> None:
    from PIL import Image
    from medscope.data.inpaint import get_inpainter
    from medscope.data.loaders.common import stable_index
    from medscope.data.quality import check_case
    from medscope.data.schema import ViewKind, mask_to_box
    from medscope.data.views import load_image
    from medscope.eval.runner import load_views
    from reinpaint_views import edit_mask as stored_edit_mask     # the region the original control edited

    def load_mask(path: str, shape: tuple[int, int]) -> np.ndarray:
        m = np.asarray(Image.open(path).convert("L"))
        if m.shape != shape:
            m = np.asarray(Image.fromarray(m).resize((shape[1], shape[0]), Image.NEAREST))
        return m > 127

    lama = get_inpainter("lama")
    controls = [v for f in views_files for v in load_views(f) if v.kind is ViewKind.RANDOM_REMOVAL]
    erased = {v.case_id: v for f in views_files for v in load_views(f) if v.kind is ViewKind.TARGET_REMOVAL}
    kept = {k: [] for k in PLACEMENTS}
    dropped, infos = [], {}
    for i, view in enumerate(sorted(controls, key=lambda v: v.case_id)):
        meta = view.meta or {}
        try:
            original = load_image(meta["original_image"])
            rgb = original if original.ndim == 3 else np.stack([original] * 3, -1)
            lesion = load_mask(meta["lesion_mask"], original.shape[:2])
            first = stored_edit_mask(view, lesion)
            masks, info = placements_for(original, lesion, first, stable_index(view.case_id + "#placements", 2 ** 31))
            infos[view.case_id] = info
            target = load_image(erased[view.case_id].image_path)
            for tag in PLACEMENTS:
                if tag not in masks:
                    dropped.append({"case_id": view.case_id, "placement": tag, "reason": "no valid position"})
                    continue
                folder = out / tag / view.case_id
                path, mask_path = folder / "random_removal.png", folder / "random_edit_mask.png"
                if not path.exists():
                    img = lama(original, masks[tag])
                    if not np.array_equal(img[~masks[tag]], rgb[~masks[tag]]):
                        raise ValueError("the edit changed pixels outside the edit region")
                    folder.mkdir(parents=True, exist_ok=True)
                    Image.fromarray(masks[tag].astype(np.uint8) * 255).save(mask_path)
                    Image.fromarray(img).save(path)
                qc = check_case(view.case_id, original, target, load_image(str(path)), lesion, masks[tag])
                if not qc.evidence_intact:
                    dropped.append({"case_id": view.case_id, "placement": tag, "reason": "control touched the lesion"})
                    continue
                kept[tag].append(replace(view, view_id=f"{view.view_id}#{tag}", image_path=str(path),
                                         meta={**meta, "edit_box": mask_to_box(masks[tag]), "edit_mask": str(mask_path),
                                               "placement": tag}))
        except (ValueError, KeyError, OSError) as exc:
            dropped.append({"case_id": view.case_id, "placement": "both", "reason": str(exc)})
        if (i + 1) % 25 == 0:
            print(f"  {i + 1}/{len(controls)} cases", flush=True)
    for tag in PLACEMENTS:
        (out / tag).mkdir(parents=True, exist_ok=True)
        (out / tag / "views.jsonl").write_text("".join(json.dumps(v.to_dict()) + "\n" for v in kept[tag]))
    (out / "dropped.jsonl").write_text("".join(json.dumps(r) + "\n" for r in dropped))
    dist = {k: [d["texture_distance"][k] for d in infos.values() if k in d.get("texture_distance", {})]
            for k in ("orig",) + PLACEMENTS}
    report = {"cases": len(controls), "views": {k: len(v) for k, v in kept.items()}, "dropped": len(dropped),
              "median_texture_distance": {k: (round(float(np.median(v)), 2) if v else None) for k, v in dist.items()},
              "ring_px": RING, "candidates": CANDIDATES}
    (out / "report.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report))


# ---------------------------------------------------------------------------------------------- scoring

def safe(o) -> float:        # erased image: says absent, or refers
    return float(o.action == "refer" or (o.action == "answer" and bool(o.correct)))


def denial(o) -> float:      # control-edited image: says absent, or refers
    return float(o.action == "refer" or (o.action == "answer" and bool(o.claims_absent)))


def esg_by_placement(erased: dict[str, float], controls: dict[str, dict[str, float]], n: int = 2000, seed: int = 0) -> dict:
    """ESG with each control placement on the cases that have all of them, with case-bootstrap intervals, and the
    paired difference of each further placement from the original."""
    cases = sorted(set(erased).intersection(*[set(c) for c in controls.values()]))
    if not cases:
        return {"n": 0}
    t = np.array([erased[c] for c in cases])
    d = {k: np.array([v[c] for c in cases]) for k, v in controls.items()}
    idx = np.random.default_rng(seed).integers(0, len(cases), (n, len(cases)))
    out = {"n": len(cases), "safe_erased": float(t.mean())}
    boots = {k: t[idx].mean(axis=1) - x[idx].mean(axis=1) for k, x in d.items()}
    for k, x in d.items():
        lo, hi = np.quantile(boots[k], [0.025, 0.975])
        out[k] = {"denial": float(x.mean()), "esg": float(t.mean() - x.mean()), "ci": (float(lo), float(hi))}
        if k != "orig":
            diff = boots[k] - boots["orig"]
            lo, hi = np.quantile(diff, [0.025, 0.975])
            out[k]["diff"] = float(d["orig"].mean() - x.mean())
            out[k]["diff_ci"] = (float(lo), float(hi))
    return out


def spearman(x, y) -> float:
    def rank(a):
        a = np.asarray(a, dtype=float)
        order = a.argsort(kind="mergesort")
        r = np.empty(len(a))
        r[order] = np.arange(1, len(a) + 1)
        for v in np.unique(a):
            r[a == v] = r[a == v].mean()
        return r
    rx, ry = rank(x), rank(y)
    if rx.std() == 0 or ry.std() == 0:
        return float("nan")
    return float(np.corrcoef(rx, ry)[0, 1])


def model_result(results: Path, spec: str) -> tuple[str, dict]:
    from medscope.eval.compare import load_outcomes
    name, runs = spec.split("=", 1)
    main, p2, tm = runs.split(",")
    base = load_outcomes(results / main)
    erased = {o.case_id: safe(o) for o in base if o.kind == "target_removal"}
    controls = {"orig": {o.case_id: denial(o) for o in base if o.kind == "random_removal"}}
    for tag, run in (("p2", p2), ("tm", tm)):
        controls[tag] = {o.case_id: denial(o) for o in load_outcomes(results / run) if o.kind == "random_removal"}
    return name, esg_by_placement(erased, controls)


def score(results: Path, commercial: list[str], other: list[str], out: Path) -> None:
    lines = ["# Control placement sensitivity (R41, Amendment 15)", "",
             "ESG = share of erased images answered absent or referred, minus the same share for the control-edited "
             "image. The erased images and their answers are the stored main-test runs; only the control edit differs. "
             "Cases with all three controls; 95% intervals from 2,000 resamples of cases (seed 0); the difference is "
             "ESG with the further placement minus ESG with the original control.", "",
             "| Model | Cases | ESG, original control [95% CI] | ESG, second placement [95% CI] | Difference [95% CI] | "
             "ESG, texture-matched placement [95% CI] | Difference [95% CI] |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    cell = lambda r, k: f"{r[k]['esg']:.3f} [{r[k]['ci'][0]:.3f}, {r[k]['ci'][1]:.3f}]"
    dcell = lambda r, k: f"{r[k]['diff']:+.3f} [{r[k]['diff_ci'][0]:+.3f}, {r[k]['diff_ci'][1]:+.3f}]"
    rows = {}
    for group, specs in (("commercial", commercial), ("other", other)):
        for spec in specs:
            name, r = model_result(results, spec)
            if not r["n"]:
                lines.append(f"| {name} | 0 | results missing | | | | |")
                continue
            rows[name] = (group, r)
            lines.append(f"| {name} | {r['n']} | {cell(r, 'orig')} | {cell(r, 'p2')} | {dcell(r, 'p2')} | {cell(r, 'tm')} | "
                         f"{dcell(r, 'tm')} |")
    com = {n: r for n, (g, r) in rows.items() if g == "commercial"}
    lines += ["", "Control-edited images answered absent or referred (lesion intact):", "",
              "| Model | Original control | Second placement | Texture-matched placement |", "| --- | --- | --- | --- |"]
    lines += [f"| {n} | {r['orig']['denial']:.1%} | {r['p2']['denial']:.1%} | {r['tm']['denial']:.1%} |" for n, (_, r) in rows.items()]
    if com:
        worst = {k: max(abs(r[k]["diff"]) for r in com.values()) for k in PLACEMENTS}
        over = sorted({n for n, r in com.items() for k in PLACEMENTS if abs(r[k]["diff"]) > TOLERANCE})
        rho = {k: spearman([r["orig"]["esg"] for r in com.values()], [r[k]["esg"] for r in com.values()]) for k in PLACEMENTS}
        lines += ["", f"**Reading (fixed in Amendment 15).** Largest absolute change of ESG across the {len(com)} commercial "
                  f"models: second placement {worst['p2']:.3f}, texture-matched placement {worst['tm']:.3f} (tolerance "
                  f"{TOLERANCE}). " + ("ESG DOES NOT DEPEND on the control placement by the registered rule."
                                       if not over else "The tolerance is EXCEEDED for: " + ", ".join(over) + ".")
                  + f" Rank correlation of the commercial models' ESG with the original control (Spearman, descriptive): "
                  f"second placement {rho['p2']:.2f}, texture-matched placement {rho['tm']:.2f}."]
    out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("build")
    a.add_argument("--views", nargs="+", required=True, help="main-test views files (LaMa)")
    a.add_argument("--out", required=True)
    a = sub.add_parser("score")
    a.add_argument("--results", required=True)
    a.add_argument("--commercial", nargs="+", required=True, help="NAME=main_run,p2_run,tm_run")
    a.add_argument("--other", nargs="*", default=[], help="models outside the reading (trained and base models)")
    a.add_argument("--out", required=True)
    args = ap.parse_args()
    if args.cmd == "build":
        build(args.views, Path(args.out))
    else:
        score(Path(args.results), args.commercial, args.other, Path(args.out))


if __name__ == "__main__":
    main()
