"""R35 (Amendment 12): the replication set is built from image/mask folders with the usual lesion rule."""

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import prepare_external3 as px  # noqa: E402


def _img(p, shape=(64, 64), box=None):
    a = np.zeros(shape, np.uint8)
    if box:
        y0, y1, x0, x1 = box
        a[y0:y1, x0:x1] = 255
    Image.fromarray(a).save(p)


def _tree(root):
    for split in ("Train_Folder", "Test_Folder"):
        (root / split / "img").mkdir(parents=True)
        (root / split / "label").mkdir(parents=True)
    _img(root / "Train_Folder/img/a1.png")
    _img(root / "Train_Folder/label/a1.png", box=(10, 20, 10, 20))       # lesion 100 px: kept
    _img(root / "Train_Folder/img/a2.png")
    _img(root / "Train_Folder/label/a2.png", box=(0, 60, 0, 60))         # 88% of the image: too large
    _img(root / "Test_Folder/img/a3.png")
    _img(root / "Test_Folder/label/a3.png")                               # empty mask: lesion-free
    _img(root / "Test_Folder/img/a1.png")                                 # same file in two splits
    _img(root / "Test_Folder/label/a1.png", box=(10, 20, 10, 20))


def test_pairs_from_every_split_and_rules(tmp_path):
    _tree(tmp_path / "src")
    pairs = px.dedupe_by_name(px.all_pairs(tmp_path / "src"))
    assert sorted(p[0].name for p in pairs) == ["a1.png", "a2.png", "a3.png"]
    stats = Counter()
    cases, negs = px.records("bkai", pairs, tmp_path / "out", cap=10, stats=stats)
    assert len(cases) == 1 and len(negs) == 1
    assert stats["bkai: lesion too small or too large to erase"] == 1
    c = cases[0].to_dict()
    assert c["dataset"] == "external3_bkai" and c["answer"] == "Yes" and c["mask_path"]
    assert negs[0].to_dict()["answer"] == "No"
    json.dumps(c)


def test_sources_are_new():
    used = {"ClinicDB.zip", "Covid19.zip", "BUSBRA.zip", "BUSI.zip", "BUSUC.zip", "Kvasir.zip"}
    assert not ({s["zip"] for s in px.SOURCES.values()} & used)
