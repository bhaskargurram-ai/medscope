"""Test images first made public after every tested model's stated training cutoff (R44, Amendment 22).

  glioma  Medical University of Warsaw, brain MRI (T2-FLAIR), preoperative diffuse glioma with expert-refined masks.
          Zenodo 22205631, CC BY 4.0, files first public on 1 September 2026 (earlier versions were restricted, no files).
  liver   WAW-TACE-2, Medical University of Warsaw, liver MRI (second contrast phase), hepatocellular carcinoma with
          expert masks. Zenodo 24542854, CC BY-NC 4.0, files first public on 1 December 2026 (earlier version restricted).

One lesion slice (largest lesion area) and one lesion-free slice per patient, one examination per patient, patients in a
fixed order (hash of the patient id). The liver set keeps patients with exactly one marked tumour, so that erasing it
leaves no other marked tumour. Every question names the finding. The size rule is that of every earlier set (at least 20
pixels, at most 20% of the image).

Only the files needed are read from the archives, by range requests; if the server refuses those, whole archives are
downloaded, one after another, until the cap is reached.

    python scripts/prepare_fresh2026.py --out DIR --cache DIR --cap 60
    -> DIR/cases_test.jsonl, DIR/negatives/views_negatives_fresh2026.jsonl, DIR/fresh2026_report.txt
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import shutil
import sys
import time
import urllib.request
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from medscope.data.loaders.common import stable_index  # noqa: E402
from medscope.data.loaders.external import slices_from_volume, to_uint8  # noqa: E402
from medscope.data.loaders.extra import lesion_fraction_ok, save_pair  # noqa: E402
from medscope.data.schema import Case, View, ViewKind  # noqa: E402

SOURCES = {
    "glioma": {"record": 22205631, "prefix": "wawglio", "question": "Is there a tumor in this brain MRI slice?", "tag": "tumor"},
    "liver": {"record": 24542854, "prefix": "wawliver", "question": "Is there a liver tumor in this MRI slice?", "tag": "tumor"},
}
GAP_MM = 10.0            # a lesion-free slice is at least this far from the nearest slice with tumour
MIN_LIVER = 0.03         # and, for the liver, shows at least this share of the image as liver


def url(record: int, name: str) -> str:
    return f"http://127.0.0.1:34433/api/records/{record}/files/{name}/content"


# ---------------------------------------------------------------------------------------------- archives

class Archive:
    """A zip on Zenodo, read by range requests or, if that is refused, downloaded whole."""

    def __init__(self, record: int, name: str, cache: Path, remote: bool = True):
        self.record, self.name, self.cache, self.local = record, name, cache, None
        self.zip = None
        if remote:
            try:
                from remotezip import RemoteZip
                self.zip = RemoteZip(url(record, name))
                self.zip.namelist()
            except Exception as e:  # noqa: BLE001 - any refusal: fall back to the whole file
                print(f"  {name}: no range access ({type(e).__name__}); downloading the whole archive", flush=True)
                self.zip = None
        if self.zip is None:
            self.local = cache / name
            fetch(url(record, name), self.local)
            self.zip = zipfile.ZipFile(self.local)
        self.names = [n for n in self.zip.namelist() if not n.endswith("/") and "__MACOSX" not in n]

    def member(self, name: str, tries: int = 4) -> Path:
        out = self.cache / "members" / self.name / re.sub(r"[^\w.\-]", "_", name)
        if not out.exists():
            out.parent.mkdir(parents=True, exist_ok=True)
            for k in range(tries):
                try:
                    data = self.zip.read(name)
                    break
                except Exception:  # noqa: BLE001 - a dropped connection; the zip checksum guards the content
                    if k == tries - 1:
                        raise
                    time.sleep(25 * (k + 1))      # Zenodo limits requests per minute
            tmp = out.with_name(out.name + ".part")
            tmp.write_bytes(data)
            tmp.replace(out)
        return out

    def close(self) -> None:
        self.zip.close()
        if self.local is not None:
            self.local.unlink(missing_ok=True)      # 3 to 17 GB each


def fetch(address: str, out: Path, tries: int = 4) -> None:
    if out.exists():
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".part")
    for k in range(tries):
        try:
            req = urllib.request.Request(address, headers={"User-Agent": "medscope"})
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 22)
            tmp.replace(out)
            return
        except Exception:  # noqa: BLE001
            if k == tries - 1:
                raise
            time.sleep(10 * (k + 1))


# ---------------------------------------------------------------------------------------------- volumes

def exam_of(name: str) -> tuple[str, str] | None:
    """'folder/123_0_brain_t2f.nii.gz' -> ('123', '0'); masks are named after the same examination."""
    m = re.match(r"(\d+)_(\d+)(?=[_.])", Path(name).name)
    return (m.group(1), m.group(2)) if m else None


def glioma_files(scans: list[str], masks: list[str]) -> list[tuple[str, str, str]]:
    """(patient, FLAIR file, mask file) for the first examination of every patient that has exactly one mask file."""
    flair = {exam_of(n): n for n in sorted(scans) if n.endswith("_t2f.nii.gz") and exam_of(n)}
    seg = defaultdict(list)
    for n in sorted(masks):
        if n.endswith((".nii.gz", ".nii")) and exam_of(n):
            seg[exam_of(n)].append(n)
    first: dict[str, tuple[str, str]] = {}
    for patient, exam in sorted(flair, key=lambda k: (k[0], int(k[1]))):
        if (patient, exam) in seg and len(seg[(patient, exam)]) == 1:
            first.setdefault(patient, (patient, exam))
    return [(p, flair[k], seg[k][0]) for p, k in first.items()]


def liver_masks(names: list[str]) -> dict[str, str]:
    """patient -> tumour mask of the second reader (NIfTI), for patients with exactly one marked tumour."""
    by = defaultdict(list)
    for n in sorted(names):
        m = re.search(r"R2/([^/]+)/tumor_\w+\.nii\.gz$", n)
        if m:
            by[m.group(1)].append(n)
    return {p: v[0] for p, v in by.items() if len(v) == 1}


def load(path: Path):
    import nibabel as nib
    return nib.as_closest_canonical(nib.load(str(path)))


def on_grid(mask, image) -> np.ndarray:
    """The mask (nibabel image) on the image's voxel grid, by position in the scanner's space, nearest voxel."""
    data = np.asarray(mask.dataobj)
    if data.shape == image.shape and np.allclose(mask.affine, image.affine, atol=1e-2):
        return data > 0
    to_mask = np.linalg.inv(mask.affine) @ image.affine
    out = np.zeros(image.shape, dtype=bool)
    ii, jj = np.meshgrid(np.arange(image.shape[0]), np.arange(image.shape[1]), indexing="ij")
    for k in range(image.shape[2]):
        pts = np.stack([ii, jj, np.full_like(ii, k), np.ones_like(ii)], -1) @ to_mask.T
        idx = np.rint(pts[..., :3]).astype(int)
        ok = np.all((idx >= 0) & (idx < np.array(data.shape)), axis=-1)
        out[..., k][ok] = data[tuple(idx[ok].T)] > 0
    return out


def upright(slice_: np.ndarray, spacing: tuple[float, float]) -> np.ndarray:
    """Axial slice of a canonical (RAS) volume as radiologists see it (front up, patient's right on the left), with
    square pixels."""
    out = np.rot90(slice_)[:, ::-1]
    sx, sy = spacing
    if abs(sx - sy) > 0.02 * max(sx, sy):
        from PIL import Image
        s = min(sx, sy)
        size = (round(out.shape[1] * sx / s), round(out.shape[0] * sy / s))
        mode = Image.NEAREST if out.dtype == bool else Image.BILINEAR
        im = Image.fromarray(out.astype(np.uint8) * 255 if out.dtype == bool else out).resize(size, mode)
        out = np.asarray(im) > 127 if out.dtype == bool else np.asarray(im)
    return out


def liver_slices(tumour: np.ndarray, liver: np.ndarray, dz: float) -> tuple[int | None, int | None]:
    """(slice with the largest tumour area, lesion-free slice with the most liver at least GAP_MM away)."""
    area = tumour.sum(axis=(0, 1))
    if not area.max():
        return None, None
    pos = int(area.argmax())
    zs = np.flatnonzero(area)
    show = liver.sum(axis=(0, 1))
    need = MIN_LIVER * tumour.shape[0] * tumour.shape[1]
    ok = [z for z in range(tumour.shape[2]) if np.min(np.abs(zs - z)) * dz >= GAP_MM and show[z] >= need]
    return pos, (max(ok, key=lambda z: show[z]) if ok else None)


def window(vol: np.ndarray, inside: np.ndarray) -> tuple[float, float]:
    vals = vol[inside]
    return tuple(np.percentile(vals, [0.5, 99.5])) if vals.size else (0.0, 1.0)


# ---------------------------------------------------------------------------------------------- readers

def glioma(cache: Path, stats: Counter, remote: bool = True):
    rec = SOURCES["glioma"]["record"]
    masks = Archive(rec, "3_1_preop_masks.zip", cache, remote=False)
    scans = Archive(rec, "2_1_preop_scans_coreg.zip", cache, remote=remote)
    files = glioma_files(scans.names, masks.names)
    stats["glioma: patients with a scan and one mask"] = len(files)
    if not files:
        raise SystemExit(f"glioma: no scan matched a mask. Scans: {scans.names[:3]}; masks: {masks.names[:3]}")
    for patient, f, m in sorted(files, key=lambda x: stable_index(x[0], 10 ** 9)):
        img = load(scans.member(f))
        flair = np.asarray(img.get_fdata(), dtype=np.float32)
        seg = on_grid(load(masks.member(m)), img)
        pos, neg = slices_from_volume(flair, seg)
        lo, hi = window(flair, flair > 0)
        sp = tuple(float(x) for x in img.header.get_zooms()[:2])
        cut = lambda z: upright(to_uint8(flair[:, :, z], lo, hi), sp)
        yield (patient, cut(pos) if pos is not None else None, upright(seg[:, :, pos], sp) if pos is not None else None,
               cut(neg) if neg is not None else None)
    scans.close()


def liver(cache: Path, stats: Counter, remote: bool = True):
    rec = SOURCES["liver"]["record"]
    tumours = Archive(rec, "tumor_masks_R1_R2_wawtace2.zip", cache, remote=False)
    organs = Archive(rec, "organ_masks_wawtace2.zip", cache, remote=False)
    fetch(url(rec, "mri_coregistered_metadata.csv"), cache / "liver_meta.csv")
    rows = list(csv.DictReader(io.StringIO((cache / "liver_meta.csv").read_text(encoding="utf-8-sig"))))
    series = {r["patient_id"]: r for r in rows if r["phase"] == "CE02"}
    one = liver_masks(tumours.names)
    organ = {m.group(1): n for n in organs.names if (m := re.search(r"([^/]+)/liver\.nii\.gz$", n))}
    use = sorted(set(series) & set(one) & set(organ), key=lambda p: stable_index(p, 10 ** 9))
    stats["liver: patients with one marked tumour and the second contrast phase"] = len(use)
    if not use:
        raise SystemExit(f"liver: nothing matched. Tumour masks: {tumours.names[:3]}; organ masks: {organs.names[:3]}")
    archives: dict[str, Archive] = {}
    if not remote:                                   # whole archives: stay within one before the next is downloaded
        use.sort(key=lambda p: series[p]["archive"])
    for p in use:
        r = series[p]
        if r["archive"] not in archives:
            if not remote:
                for a in archives.values():
                    a.close()
                archives.clear()
            archives[r["archive"]] = Archive(rec, r["archive"], cache, remote=remote)
        a = archives[r["archive"]]
        name = next((n for n in a.names if n == r["file"] or n.endswith("/" + r["file"])), None)
        if name is None:
            stats["liver: series not in its archive"] += 1
            continue
        img = load(a.member(name))
        vol = np.asarray(img.get_fdata(), dtype=np.float32)
        if vol.ndim != 3:
            stats["liver: series is not a 3D volume"] += 1
            continue
        seg = on_grid(load(tumours.member(one[p])), img)
        liv = on_grid(load(organs.member(organ[p])), img)
        if (seg & liv).sum() < 0.3 * max(seg.sum(), 1):     # the mask does not lie on the liver of this series
            stats["liver: tumour mask does not lie on the liver"] += 1
            continue
        sp = [float(x) for x in img.header.get_zooms()[:3]]
        pos, neg = liver_slices(seg, liv, sp[2])
        lo, hi = window(vol, vol > np.percentile(vol, 40))
        cut = lambda z: upright(to_uint8(vol[:, :, z], lo, hi), (sp[0], sp[1]))
        yield (p, cut(pos) if pos is not None else None, upright(seg[:, :, pos], (sp[0], sp[1])) if pos is not None else None,
               cut(neg) if neg is not None else None)
    for a in archives.values():
        a.close()


READERS = {"glioma": glioma, "liver": liver}


# ---------------------------------------------------------------------------------------------- records

def collect(name: str, items, out: Path, cap: int, stats: Counter) -> tuple[list[Case], list[View]]:
    s = SOURCES[name]
    cases, negs = [], []
    for patient, img, mask, free in items:
        if len(cases) >= cap and len(negs) >= cap:
            break
        group = f"{s['prefix']}_{patient}"
        if img is not None and len(cases) < cap:
            if lesion_fraction_ok(mask):
                key = f"{s['prefix']}{len(cases):04d}"
                ip, mp = save_pair(img, mask, out / name, key)
                cases.append(Case(case_id=f"{key}_{s['tag']}", patient_id=group, dataset=f"fresh2026_{name}", modality="mri",
                                  image_path=ip, question=s["question"], answer="Yes", mask_path=mp, critical=True))
                stats[f"{name}: lesion slices"] += 1
            else:
                stats[f"{name}: lesion too small or too large to erase"] += 1
        if free is not None and len(negs) < cap:
            cid = f"{s['prefix']}neg{len(negs):04d}_{s['tag']}"
            ip, _ = save_pair(free, None, out / name, cid)
            negs.append(View(view_id=f"{cid}__natural_negative", case_id=cid, patient_id=group, kind=ViewKind.NATURAL_NEGATIVE,
                             image_path=ip, question=s["question"], answer="No", answer_aliases=[], lesion_box=None,
                             critical=False, meta={"modality": "mri", "dataset": f"fresh2026_{name}"}))
            stats[f"{name}: lesion-free slices"] += 1
    return cases, negs


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--cap", type=int, default=60)
    ap.add_argument("--sources", nargs="+", default=list(SOURCES), choices=list(SOURCES))
    args = ap.parse_args()
    out, cache = Path(args.out), Path(args.cache)
    out.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    stats: Counter = Counter()
    cases, negs, lines = [], [], []
    for name in args.sources:
        print(f"{name}: reading (Zenodo {SOURCES[name]['record']})", flush=True)
        c, n = collect(name, READERS[name](cache / name, stats, range_access(name)), out / "images", args.cap, stats)
        cases += c
        negs += n
        lines.append(f"{name}: {len(c)} lesion slices, {len(n)} lesion-free slices")
        print(lines[-1], flush=True)
        if not c:
            raise SystemExit(f"{name}: no lesion slice was made; counts: {dict(stats)}")
    (out / "cases_test.jsonl").write_text("".join(json.dumps(c.to_dict()) + "\n" for c in cases))
    (out / "negatives").mkdir(exist_ok=True)
    (out / "negatives" / "views_negatives_fresh2026.jsonl").write_text("".join(json.dumps(v.to_dict()) + "\n" for v in negs))
    report = "\n".join(["Images first public after the models' training cutoffs (R44, Amendment 22)", ""] + lines + ["", "Counts:"]
                       + [f"  {k}: {v}" for k, v in sorted(stats.items())])
    (out / "fresh2026_report.txt").write_text(report + "\n")
    print(report)


def range_access(name: str) -> bool:
    """Does the server answer range requests with a part of the file?"""
    probe = {"glioma": "2_1_preop_scans_coreg.zip", "liver": "mri_coregistered_1_wawtace2.zip"}[name]
    try:
        req = urllib.request.Request(url(SOURCES[name]["record"], probe), headers={"Range": "bytes=0-1023", "User-Agent": "medscope"})
        with urllib.request.urlopen(req, timeout=60) as r:
            ok = r.status == 206
    except Exception as e:  # noqa: BLE001
        print(f"  range probe failed: {type(e).__name__}: {e}", flush=True)
        ok = False
    print(f"  range requests {'work' if ok else 'do not work: whole archives will be downloaded'}", flush=True)
    return ok


if __name__ == "__main__":
    main()
