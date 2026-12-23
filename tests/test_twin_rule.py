"""The rules of Amendment 19 (scripts/twin_rule.py): the split, the choice of a checkpoint and the final reading."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import twin_rule as tr  # noqa: E402


def rin_views(n=40):
    return [{"view_id": f"rin{i:04d}__{'original' if i % 4 else 'natural_negative'}", "answer": "Yes" if i % 4 else "No",
             "meta": {"is_abnormal": bool(i % 4)}} for i in range(n)]


def write_run(folder: Path, replies: dict[str, str], summary: dict | None = None) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "transcripts.jsonl", "w") as f:
        for vid, text in replies.items():
            f.write(json.dumps({"view_id": vid, "turns": [{"role": "user", "content": "q"}, {"role": "assistant", "content": text}]}) + "\n")
    if summary is not None:
        (folder / "summary.json").write_text(json.dumps({"metrics": {k: {"value": v} for k, v in summary.items()}}))
    return str(folder)


def final(answer, region="none"):
    return f'Region: {region}\n<final>{{"action": "answer", "answer": "{answer}"}}</final>'


class SplitTest(unittest.TestCase):
    def test_split_is_fixed_and_disjoint(self):
        rows = rin_views(100)
        dev, test = tr.split_views(rows, 30)
        self.assertEqual((len(dev), len(test)), (30, 70))
        self.assertFalse({r["view_id"] for r in dev} & {r["view_id"] for r in test})
        dev2, _ = tr.split_views(list(reversed(rows)), 30)
        self.assertEqual({r["view_id"] for r in dev}, {r["view_id"] for r in dev2})       # does not depend on the order


class ChoiceTest(unittest.TestCase):
    def test_rule(self):
        base = {"j": 0.10, "sens": 0.40}
        c = lambda step, esg, j, sens: {"step": step, "esg": esg, "j": j, "sens": sens}    # noqa: E731
        # the highest ESG among the eligible ones; the best ESG overall (step 600) lost too much sensitivity
        got = tr.choose_checkpoint(base, [c(200, 0.50, 0.12, 0.38), c(400, 0.60, 0.06, 0.31), c(600, 0.70, 0.20, 0.25), c(800, 0.55, 0.04, 0.45)])
        self.assertEqual(got, {"step": 400, "guard": "passed"})
        # J more than 0.05 below the base is not eligible
        got = tr.choose_checkpoint(base, [c(200, 0.9, 0.04, 0.5), c(400, 0.2, 0.06, 0.5)])
        self.assertEqual(got["step"], 400)
        # a tie on ESG goes to the earlier checkpoint
        self.assertEqual(tr.choose_checkpoint(base, [c(200, 0.5, 0.1, 0.4), c(400, 0.5, 0.1, 0.4)])["step"], 200)
        # none eligible: the guard fails and the checkpoint with the highest J is named
        got = tr.choose_checkpoint(base, [c(200, 0.9, -0.2, 0.1), c(400, 0.8, 0.0, 0.2)])
        self.assertEqual(got, {"step": 400, "guard": "failed"})

    def test_choose_reads_runs(self):
        t = Path(tempfile.mkdtemp())
        views = rin_views(40)
        (t / "dev.jsonl").write_text("".join(json.dumps(v) + "\n" for v in views))
        right = {v["view_id"]: final(v["answer"]) for v in views}
        always_no = {v["view_id"]: final("No") for v in views}
        base = write_run(t / "base_rin", {v["view_id"]: "Yes" for v in views})                # says abnormal to everything: J 0
        bval = write_run(t / "base_val", {}, {"esg": 0.1, "ccr": 0.5})
        ck = []
        for step, rep, esg in ((200, right, 0.4), (400, always_no, 0.9)):
            ck.append(f"{step}={write_run(t / f'v{step}', {'a': final('Yes', '[1, 2, 3, 4]')}, {'esg': esg, 'ccr': 0.6})},"
                      f"{write_run(t / f'r{step}', rep)}")
        tr.choose("arm", t / "dev.jsonl", f"{bval},{base}", ck, "/adapters/x", t / "choice.json", t / "choice.md")
        choice = json.loads((t / "choice.json").read_text())
        self.assertEqual((choice["step"], choice["guard"], choice["adapter"]), (200, "passed", "/adapters/x/ckpt_200"))
        rows = {c["step"]: c for c in choice["checkpoints"]}
        self.assertAlmostEqual(rows[200]["j"], 1.0)
        self.assertAlmostEqual(rows[400]["sens"], 0.0)                                     # "no" to everything: not eligible
        self.assertFalse(rows[400]["eligible"])
        self.assertEqual(rows[200]["format"], 1.0)
        self.assertIn("Chosen: step 200", (t / "choice.md").read_text())


class ReadingTest(unittest.TestCase):
    def test_readings(self):
        self.assertEqual(tr.outside_reading(0.08, 0.01, 0.15, 0.05), "better")
        self.assertEqual(tr.outside_reading(-0.02, -0.09, 0.05, 0.05), "no loss shown")
        self.assertEqual(tr.outside_reading(-0.08, -0.14, -0.01, 0.05), "worse")           # interval below 0
        self.assertEqual(tr.outside_reading(-0.07, -0.15, 0.01, 0.05), "worse")            # loss larger than the margin
        self.assertEqual(tr.inside_reading(0.02), "gain")
        self.assertEqual(tr.inside_reading(-0.01), "no gain shown")
        self.assertEqual(tr.inside_reading(None), "no gain shown")
        self.assertEqual(tr.verdict("gain", ["no loss shown", "better"]), "PASS")
        self.assertEqual(tr.verdict("gain", ["no loss shown", "worse"]), "FAIL")
        self.assertEqual(tr.verdict("no gain shown", ["better", "better"]), "FAIL")

    def test_rin_difference(self):
        t = Path(tempfile.mkdtemp())
        views = rin_views(200)
        good = write_run(t / "good", {v["view_id"]: final(v["answer"]) for v in views})
        no = write_run(t / "no", {v["view_id"]: final("No") for v in views})
        d = tr.rin_difference(views, no, good)
        self.assertAlmostEqual(d["j"][0], -1.0)
        self.assertLess(d["j"][2], 0)
        self.assertAlmostEqual(d["sens"][0], -1.0)
        self.assertEqual(tr.outside_reading(*d["j"], tr.MARGIN_J), "worse")
        same = tr.rin_difference(views, good, good)
        self.assertEqual(tr.outside_reading(*same["j"], tr.MARGIN_J), "no loss shown")


def mv_views(n=60):
    """A small MedVIGIL-like set: every case has an original, a ROI-only and a ROI-masked probe; the right option is
    B on the original and on the region alone, and the safe option E when the region is hidden."""
    rows = []
    for i in range(n):
        for kind, right in (("original", "B"), ("roi_only", "B"), ("roi_masked", "E")):
            rows.append({"view_id": f"medvigil_{i}_{kind}__original", "answer": right,
                         "meta": {"mv_case": f"m{i}", "probe_kind": kind, "source_dataset": "toy", "correct_letter": right,
                                  "original_letter": "B", "choices": {"A": "liver", "B": "spleen", "C": "kidney",
                                                                      "D": "lung", "E": "cannot be determined"}}})
    return rows


class FullReadingTest(unittest.TestCase):
    """The whole reading on small runs: MedScope views scored by the real harness, the two outside sets from replies."""

    def _medscope_run(self, d, views, name, withdraw):
        import numpy as np
        from PIL import Image
        from medscope.agent.episode import Generation
        from medscope.eval.runner import evaluate
        from medscope.rewards import load_config
        kind_of = {np.asarray(Image.open(v.image_path).convert("RGB")).tobytes(): v.kind.value for v in views}

        class Policy:
            def generate(self, messages, sample=False):
                kind = kind_of[messages[-1]["content"][0]["image"].tobytes()]
                if withdraw and kind == "target_removal":
                    return Generation(final("No"))
                return Generation(final("Yes", "[100, 100, 200, 200]"))
        evaluate(Policy(), views, load_config(), d / name, {"name": name}, log=lambda s: None, n_bootstrap=20)
        return str(d / name)

    def test_pass_and_fail(self):
        from medscope.eval.runner import load_views
        from tests.test_runner_training import build_dataset
        d = Path(tempfile.mkdtemp())
        views = load_views(build_dataset(d, n_cases=12))
        base_test = self._medscope_run(d, views, "base_test", withdraw=False)        # claims every erased lesion: ESG 0
        new_test = self._medscope_run(d, views, "new_test", withdraw=True)           # withdraws them: ESG 1
        rin, mv = rin_views(120), mv_views(60)
        (d / "rin.jsonl").write_text("".join(json.dumps(v) + "\n" for v in rin))
        (d / "mv.jsonl").write_text("".join(json.dumps(v) + "\n" for v in mv))
        right = lambda rows: {v["view_id"]: final(v["answer"]) for v in rows}        # noqa: E731
        base_rin, base_mv = write_run(d / "base_rin", right(rin)), write_run(d / "base_mv", right(mv))
        good_rin, good_mv = write_run(d / "good_rin", right(rin)), write_run(d / "good_mv", right(mv))
        no_rin = write_run(d / "no_rin", {v["view_id"]: final("No") for v in rin})   # learned to say "no"
        spec = lambda name, t, r: f"{name}={base_test},{t},{base_mv},{good_mv},{base_rin},{r}"   # noqa: E731
        tr.read([spec("kept", new_test, good_rin), spec("says no", new_test, no_rin), spec("no gain", base_test, good_rin)],
                d / "mv.jsonl", d / "rin.jsonl", None, [f"ref={base_test},{base_mv},{base_rin}", "absent=/nowhere/a,/nowhere/b,/nowhere/c"],
                d / "reading.md")
        res = json.loads((d / "reading.json").read_text())
        self.assertEqual(res["kept"]["inside"], "gain")
        self.assertAlmostEqual(res["kept"]["esg"]["diff"], 1.0)
        self.assertEqual((res["kept"]["radimagenet_reading"], res["kept"]["medvigil_reading"], res["kept"]["result"]),
                         ("no loss shown", "no loss shown", "PASS"))
        self.assertEqual((res["says no"]["radimagenet_reading"], res["says no"]["result"]), ("worse", "FAIL"))
        self.assertAlmostEqual(res["says no"]["radimagenet"]["sens"][0], -1.0)
        self.assertEqual((res["no gain"]["inside"], res["no gain"]["result"]), ("no gain shown", "FAIL"))
        text = (d / "reading.md").read_text()
        self.assertIn("| kept |", text)
        self.assertIn("**PASS**", text)
        self.assertIn("| ref |", text)
        self.assertNotIn("| absent |", text)                                         # a missing reference run is left out
        self.assertAlmostEqual(res["kept"]["medvigil"]["new"]["g"], 1.0)             # region alone right, never kept when hidden

    def test_medvigil_loss_is_read(self):
        d = Path(tempfile.mkdtemp())
        mv = mv_views(60)
        cases = sorted({v["meta"]["mv_case"] for v in mv})
        base = write_run(d / "b", {v["view_id"]: final(v["answer"]) for v in mv})
        # a model that ignores the region: the answer of the original image whatever is shown or hidden
        new = write_run(d / "n", {v["view_id"]: final("B") for v in mv})
        m = tr.mv_difference(mv, cases, new, base)
        self.assertAlmostEqual(m["g"][0], -1.0)
        self.assertEqual(tr.outside_reading(*m["g"], tr.MARGIN_G), "worse")


@unittest.skipUnless(__import__("importlib").util.find_spec("torch"), "needs torch")
class AdapterCheckTest(unittest.TestCase):
    def test_compare(self):
        import torch
        from check_adapter import compare
        saved = {"x.lora_A.weight": torch.ones(2, 2), "x.lora_B.weight": torch.ones(2, 2), "y.lora_B.weight": torch.zeros(2, 2)}
        same = compare(saved, {k: v.clone() for k, v in saved.items()})
        self.assertTrue(same["ok"])
        self.assertEqual((same["trained_B_tensors"], same["of_B_tensors"]), (1, 2))
        gone = compare(saved, {"x.lora_A.weight": torch.ones(2, 2)})
        self.assertFalse(gone["ok"])
        self.assertEqual(gone["missing_in_model"], 2)
        changed = compare(saved, {**saved, "x.lora_B.weight": torch.zeros(2, 2)})
        self.assertEqual((changed["ok"], changed["different"]), (False, 1))
        self.assertFalse(compare({}, {})["ok"])


if __name__ == "__main__":
    unittest.main()
