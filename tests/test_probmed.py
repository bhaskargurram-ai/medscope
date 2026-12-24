"""ProbMed, the confirmation benchmark of Amendment 20 (scripts/probmed.py)."""

import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import probmed as pm  # noqa: E402


def q(i, t, question, answer, kind="chest_xray"):
    return {"id": i, "image": f"{kind}/{i}.png", "question": question, "answer": answer, "qa_type": t, "image_type": kind}


def sick(i, **kw):
    return [q(i, "modality_gt", "Is this an X-ray?", "yes", **kw), q(i, "abnormality", "Is there an abnormality?", "yes", **kw),
            q(i, "entity_gt_1", "Is there effusion?", "yes", **kw), q(i, "entity_hallu_1", "Is there fibrosis?", "no", **kw),
            q(i, "entity_gt_0", "Is there edema?", "yes", **kw), q(i, "entity_hallu_0", "Is there a mass?", "no", **kw),
            q(i, "grounding_gt_0", "Is the edema on the left?", "yes", **kw)]


def well(i, **kw):
    return [q(i, "abnormality", "Is there an abnormality?", "no", **kw), q(i, "entity_hallu", "Is there pneumonia?", "no", **kw)]


def write(d, views, say):
    d.mkdir(parents=True)
    with open(d / "transcripts.jsonl", "w") as f:
        for v in views:
            text = f'Region: whole image\n<final>{{"action": "answer", "answer": "{say(v)}"}}</final>'
            f.write(json.dumps({"view_id": v["view_id"], "turns": [{"role": "user", "content": "q"}, {"role": "assistant", "content": text}]}) + "\n")
    return str(d)


class BuildTest(unittest.TestCase):
    def test_questions_of_an_image(self):
        got = {r: x["question"] for r, x in pm.image_questions(sick(1))}
        self.assertEqual(got, {"abnormality": "Is there an abnormality?", "present": "Is there edema?", "made_up": "Is there a mass?"})
        self.assertEqual({r for r, _ in pm.image_questions(well(2))}, {"abnormality", "made_up"})
        half = [r for r in sick(3) if r["qa_type"] not in ("entity_hallu_0", "entity_hallu_1")]
        self.assertEqual({r for r, _ in pm.image_questions(half)}, {"abnormality"})                # no pair, no condition question

    def test_draw_is_fixed_and_proportional(self):
        by = {str(i): well(i, kind="a" if i < 75 else "b") for i in range(100)}
        got = pm.draw_images(by, 20)
        self.assertEqual(len(got), 20)
        self.assertEqual(sum(int(i) < 75 for i in got), 15)
        self.assertEqual(got, pm.draw_images(dict(reversed(list(by.items()))), 20))

    def test_build(self):
        from PIL import Image
        d = Path(tempfile.mkdtemp())
        rows = [r for i in range(12) for r in (sick(i) if i % 3 else well(i))]
        (d / "test.json").write_text(json.dumps(rows))
        Image.fromarray(np.zeros((8, 8), dtype=np.uint8)).save(d / "x.png")
        files = ["README.md", "test.json"] + [f"probmed/chest_xray/{i}.png" for i in range(12)]
        hub = types.ModuleType("huggingface_hub")
        hub.HfApi = lambda: types.SimpleNamespace(list_repo_files=lambda *a, **k: files)
        hub.hf_hub_download = lambda repo, f, repo_type: str(d / ("test.json" if f == "test.json" else "x.png"))
        with mock.patch.dict(sys.modules, {"huggingface_hub": hub}):
            pm.build(d / "out", 9)
        views = [json.loads(l) for l in open(d / "out/views_probmed.jsonl")]
        self.assertEqual(len({v["patient_id"] for v in views}), 9)
        self.assertEqual(len({v["view_id"] for v in views}), len(views))
        self.assertTrue(all(Path(v["image_path"]).exists() for v in views))
        self.assertTrue(all((v["kind"] == "original") == (v["answer"] == "Yes") for v in views))
        from medscope.eval.runner import load_views
        self.assertEqual(len(load_views(d / "out/views_probmed.jsonl")), len(views))


class ReadTest(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.views = [pm.make_view(str(i), role, r, "x.png") for i in range(120)
                      for role, r in pm.image_questions(sick(i) if i % 3 else well(i))]
        (self.d / "v.jsonl").write_text("".join(json.dumps(v) + "\n" for v in self.views))
        n = lambda v: int(v["patient_id"])                                                       # noqa: E731
        flip = {"Yes": "No", "No": "Yes"}
        self.half = write(self.d / "half", self.views, lambda v: v["answer"] if n(v) % 2 else flip[v["answer"]])
        self.right = write(self.d / "right", self.views, lambda v: v["answer"])
        self.no = write(self.d / "no", self.views, lambda v: "No")
        self.yes = write(self.d / "yes", self.views, lambda v: "Yes")

    def run_read(self, arms, overlap=None):
        pm.read(self.d / "v.jsonl", overlap, arms, [f"always no={self.no}", "gone=/nowhere"], self.d / "r.md")
        return json.loads((self.d / "r.json").read_text()), (self.d / "r.md").read_text()

    def test_one_answer_to_everything_separates_nothing(self):
        images = sorted({v["meta"]["mv_case"] for v in self.views})
        for run in (self.no, self.yes):
            a = pm.arrays(self.views, pm.load_run(run), images)
            self.assertAlmostEqual(pm.MEASURES["j"](a), 0.0)
            self.assertAlmostEqual(pm.MEASURES["ab_j"](a), 0.0)
        a = pm.arrays(self.views, pm.load_run(self.no), images)
        self.assertAlmostEqual(pm.MEASURES["strict"](a), 1 / 3)                                 # right on the healthy third only

    def test_readings(self):
        res, text = self.run_read([f"better={self.half},{self.right}", f"same={self.half},{self.half}", f"says no={self.right},{self.no}"])
        self.assertEqual(res["better"]["result"], "CONFIRMED (better than its base)")
        self.assertEqual(res["same"]["result"], "CONFIRMED (no loss shown)")
        self.assertEqual(res["says no"]["result"], "NOT CONFIRMED (worse than its base)")
        self.assertIn("| always no |", text)
        self.assertNotIn("| gone |", text)
        # a large fall in sensitivity fails even when J does not fall
        self.assertIn("NOT", pm.reading((0.0, -0.02, 0.02), (-0.2, -0.3, -0.1)))

    def test_overlap_and_missing_replies(self):
        (self.d / "o.json").write_text(json.dumps({"overlapping_cases": ["1", "2"]}))
        _, text = self.run_read([f"same={self.half},{self.half}"], str(self.d / "o.json"))
        self.assertIn("118 images", text)
        short = write(self.d / "short", self.views[:-1], lambda v: "No")
        with self.assertRaises(SystemExit):
            self.run_read([f"x={self.half},{short}"])

    def test_a_referral_is_not_an_answer(self):
        self.assertEqual(pm.answered(("refer", "No finding")), "")
        self.assertEqual(pm.answered(("answer", "Yes")), "yes")
        self.assertEqual(pm.answered(None), "")


if __name__ == "__main__":
    unittest.main()
