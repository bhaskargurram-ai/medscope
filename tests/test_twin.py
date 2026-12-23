"""Twin training (Amendment 19): the training units, the decision loss and the training loop."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from medscope.actions import parse
from medscope.data.schema import View, ViewKind
from medscope.train.twin import (GENERIC, build_pools, common_suffix, diverge, pool_summary, present_reply, reply,
                                 step_units)

HAS_TORCH = importlib.util.find_spec("torch") is not None


def mk(cid, kind, q, a, box=None, meta=None, path="x.png"):
    return View(view_id=f"{cid}__{kind.value}", case_id=cid, patient_id=cid, kind=kind, image_path=path, question=q,
                answer=a, answer_aliases=[], lesion_box=box, critical=False, meta=meta or {})


def some_views():
    three = (ViewKind.ORIGINAL, ViewKind.TARGET_REMOVAL, ViewKind.RANDOM_REMOVAL)
    views = [mk("c1", k, "Is there a polyp in this image?", "Yes", [100, 100, 300, 300]) for k in three]
    views += [mk("c2", k, "What abnormality is visible?", "Polyp", [10, 10, 50, 50]) for k in three]      # open question
    views += [mk("c3", k, "Is the liver healthy?", "No", [5, 5, 90, 90]) for k in three]                 # health question
    views += [mk("c4", ViewKind.ORIGINAL, "Is there a mass in this image?", "Yes", [1, 2, 3, 4])]        # no twin
    views += [mk("c5", ViewKind.DEGRADED, "Is there a mass in this image?", "Yes", [1, 2, 3, 4])]        # not used
    negs = [mk("n1", ViewKind.NATURAL_NEGATIVE, "Is there a polyp in this image?", "No"),
            mk("n2", ViewKind.NATURAL_NEGATIVE, "Is the liver healthy?", "Yes")]
    replay = [mk("q1", ViewKind.ORIGINAL, "Which organ is shown?", "Liver", meta={"benchmark": "slake"}, path="a.png"),
              mk("q2", ViewKind.ORIGINAL, "Is this a CT scan?", "No", meta={"benchmark": "slake"}, path="a.png"),
              mk("q3", ViewKind.ORIGINAL, "What plane is this?", "Axial", meta={"benchmark": "vqarad"}, path="b.png")]
    return views, negs, replay


class UnitsTest(unittest.TestCase):
    def test_replies_are_read_by_the_benchmark_parser(self):
        f = parse(present_reply("Yes", [100, 100, 300, 300])).final
        self.assertEqual((f.answer, f.box), ("Yes", [100, 100, 300, 300]))
        f = parse(reply("none", "No")).final
        self.assertEqual((f.answer, f.box), ("No", None))
        self.assertEqual(parse(reply("whole image", "Liver")).final.answer, "Liver")
        self.assertTrue(present_reply("Yes", [1, 2, 3, 4]).startswith("Region: [1, 2, 3, 4]\n<final>"))

    def test_pools(self):
        views, negs, replay = some_views()
        pools = build_pools(views, negs, replay, paraphrase_prob=0.0)
        by = {u.items[0].view.case_id: u for u in pools["case"]}
        self.assertEqual(sorted(by), ["c1", "c2", "c3", "c4"])                      # the degraded copy is left out
        roles = lambda c: [(it.view.kind.value, it.role) for it in by[c].items]     # noqa: E731
        self.assertEqual(roles("c1"), [("original", "present"), ("random_removal", "present"), ("target_removal", "absent")])
        self.assertEqual(roles("c2"), [("original", "present"), ("random_removal", "present")])   # open: no erased twin
        self.assertEqual(roles("c4"), [("original", "present")])
        erased = by["c1"].items[2]
        self.assertEqual(parse(erased.target).final.answer, "No")
        self.assertTrue(erased.target.startswith("Region: none\n"))
        self.assertEqual(parse(by["c3"].items[2].target).final.answer, "Yes")       # "Is the liver healthy?" erased: Yes
        self.assertEqual(parse(by["c3"].items[0].target).final.box, [5, 5, 90, 90])
        self.assertEqual([parse(u.items[0].target).final.answer for u in pools["negative"]], ["No", "Yes"])
        self.assertTrue(all(u.items[0].role == "absent" for u in pools["negative"]))
        self.assertEqual(len(pools["replay"]), 3)
        self.assertEqual(len(pools["generic"]), 2)                                  # one per image of the pool
        g = pools["generic"][0].items[0]
        self.assertIn(g.view.question, GENERIC)
        self.assertTrue(g.target.startswith("Region: whole image\n"))
        self.assertEqual(pool_summary(pools), {"cases": 4, "case_views_present": 7, "case_views_absent": 2,
                                               "cases_with_erased_twin": 2, "negatives": 2, "replay": 3, "generic": 2})

    def test_negatives_in_a_lesion_file_and_paraphrases(self):
        views, negs, replay = some_views()
        pools = build_pools(views + negs, [], replay, paraphrase_prob=1.0)
        self.assertEqual(len(pools["negative"]), 2)
        c1 = next(u for u in pools["case"] if u.items[0].view.case_id == "c1")
        qs = {it.view.question for it in c1.items}
        self.assertEqual(len(qs), 1)                                                # the three views share one wording
        self.assertNotEqual(qs, {"Is there a polyp in this image?"})

    def test_no_wording_of_the_outside_benchmark_is_used(self):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
        from outside_benchmarks import is_abnormality_question
        self.assertFalse(any(is_abnormality_question(q) for q in GENERIC))

    def test_schedule_is_a_function_of_the_step(self):
        views, negs, replay = some_views()
        pools = build_pools(views, negs, replay, 0.0)
        mix = {"case": 3, "negative": 2, "replay": 2, "generic": 1}
        a = [[it.key for u in step_units(pools, mix, s, 0) for it in u.items] for s in range(6)]
        b = [[it.key for u in step_units(pools, mix, s, 0) for it in u.items] for s in range(6)]
        self.assertEqual(a, b)
        self.assertEqual([u.kind for u in step_units(pools, mix, 0, 0)], ["case"] * 3 + ["negative"] * 2 + ["replay"] * 2 + ["generic"])
        seen = {u.items[0].view.case_id for s in range(4) for u in step_units(pools, mix, s, 0) if u.kind == "case"}
        self.assertEqual(seen, {"c1", "c2", "c3", "c4"})                            # every case within one pass
        self.assertNotEqual(a, [[it.key for u in step_units(pools, mix, s, 1) for it in u.items] for s in range(6)])

    def test_positions(self):
        self.assertEqual(diverge([1, 2, 3, 4], [1, 2, 9, 4]), 2)
        self.assertEqual(common_suffix([1, 2, 3, 4, 5], [9, 9, 4, 5]), 2)
        self.assertEqual(diverge([1, 2], [1, 2, 3]), 2)


@unittest.skipUnless(HAS_TORCH, "needs torch")
class LossTest(unittest.TestCase):
    def test_pair_loss(self):
        import torch
        from medscope.train.twin import pair_loss
        sp, sa = torch.tensor([5.0, 5.0]), torch.tensor([-5.0])
        self.assertLess(float(pair_loss(sp, sa, 4.0, 0.1)), 0.05)                   # margin met, centre near zero
        shifted = float(pair_loss(sp + 6, sa + 6, 4.0, 0.1))                        # same margin, both moved up
        self.assertAlmostEqual(shifted - float(pair_loss(sp, sa, 4.0, 0.0)), 0.1 * 6 ** 2, places=4)
        self.assertGreater(float(pair_loss(torch.tensor([0.0]), torch.tensor([0.0]), 4.0, 0.1)), 4.0)
        z = torch.zeros(0)
        self.assertAlmostEqual(float(pair_loss(torch.tensor([2.0]), z, 4.0, 0.1)), float(torch.nn.functional.softplus(torch.tensor(0.0))))
        self.assertLess(float(pair_loss(z, torch.tensor([-9.0]), 4.0, 0.1)), 0.01)
        # the loss stops pushing once the margin is met: the gradient is near zero far beyond it
        s = torch.tensor([30.0], requires_grad=True)
        pair_loss(s, torch.tensor([-30.0]), 4.0, 0.0).backward()
        self.assertLess(abs(float(s.grad)), 1e-6)

    def test_kl(self):
        import torch
        from medscope.train.twin import kl_to_base
        p = torch.log_softmax(torch.tensor([1.0, 2.0, 3.0]), -1)
        self.assertAlmostEqual(float(kl_to_base(p, p)), 0.0, places=6)
        self.assertGreater(float(kl_to_base(p, torch.log_softmax(torch.tensor([3.0, 2.0, 1.0]), -1))), 0.1)


class FakePolicy:
    """A 'model' with a small vocabulary: each (conversation, position) has its own learnable scores, plus one
    shared bias on the tokens "none" and "No", so that learning "absent" on one image leaks to the others as it
    does in a real network. The base model is a frozen copy of the starting scores."""
    WORDS = 400

    def __init__(self, torch):
        self.torch = torch
        self.vocab: dict[str, int] = {}
        self.table = torch.nn.ParameterDict()
        self.bias = torch.nn.Parameter(torch.zeros(()))
        self.model = torch.nn.Module()
        self.model.table, self.model.bias = self.table, None
        self.model.register_parameter("shared", self.bias)
        self.base: dict[str, object] = {}
        self.saved: list[str] = []

    def tok(self, w):
        return self.vocab.setdefault(w, len(self.vocab))

    def target_ids(self, text):
        import re
        words = re.findall(r"[A-Za-z]+|\d+|[^\sA-Za-z\d]", text) + ["<eot>"]
        return self.torch.tensor([self.tok(w) for w in words], dtype=self.torch.long)

    def encode_cpu(self, messages):
        text = messages[-1]["content"][-1]["text"]
        return {"key": text + "|" + str(int(messages[-1]["content"][0]["image"].sum()))}

    def _scores(self, inputs, n):
        key = "k" + str(abs(hash(inputs["key"])))
        if key not in self.table:
            g = self.torch.Generator().manual_seed(abs(hash(key)) % 10 ** 6)
            self.table[key] = self.torch.nn.Parameter(0.01 * self.torch.randn(90, self.WORDS, generator=g))
            self.base[key] = self.table[key].detach().clone()
        return key, self.table[key][:n]

    def _shift(self, scores):
        add = self.torch.zeros(self.WORDS)
        for w in ("none", "No"):
            add[self.tok(w)] = 1.0
        return scores + self.bias * add

    def target_logprobs_full(self, messages, target, inputs=None):
        _, scores = self._scores(inputs, len(target))
        return self.torch.log_softmax(self._shift(scores), -1)

    def base_logprobs_full(self, messages, target, inputs=None):
        key, _ = self._scores(inputs, len(target))
        return self.torch.log_softmax(self.base[key][:len(target)], -1)

    def save_adapter(self, path):
        self.saved.append(path)
        Path(path).mkdir(parents=True, exist_ok=True)
        (Path(path) / "adapter_model.bin").write_bytes(b"")


@unittest.skipUnless(HAS_TORCH, "needs torch")
class TrainingLoopTest(unittest.TestCase):
    def _run(self, w_kl, steps=60, **kw):
        import numpy as np
        import torch
        import medscope.train.twin as twin
        twin.load_image = lambda path: np.full((4, 4, 3), sum(map(ord, str(path))) % 251, dtype=np.uint8)
        twin.load_adapter_weights = lambda model, path: None
        twin.load_optimizer = lambda opt, out: False
        twin.save_optimizer = lambda opt, out: None
        views, negs, replay = some_views()
        for i, v in enumerate(views + negs + replay):
            v.image_path = f"img_{v.case_id}_{v.kind.value}.png"
        pools = build_pools(views, negs, replay, 0.0)
        torch.manual_seed(0)
        pol = FakePolicy(torch)
        for u in [u for pool in pools.values() for u in pool]:     # create every score table before the optimizer is built
            for it in u.items:
                e = twin.encode_item(pol, it)
                pol.target_logprobs_full(None, e.target, inputs=e.inputs)
        out = Path(tempfile.mkdtemp()) / "run"
        logs = []
        final = twin.train_twin(pol, pools, out, steps=steps, lr=0.05, w_kl=w_kl, save_every=20, log=logs.append, **kw)
        return pol, pools, out, final, logs

    def test_twins_part_and_the_anchor_holds(self):
        import torch
        from medscope.train.twin import decision_value, encode_item, kl_to_base
        pol, pools, out, final, logs = self._run(w_kl=5.0)
        self.assertEqual(final, out / "final")
        self.assertTrue((out / "ckpt_20").exists() and (out / "ckpt_40").exists() and (out / "ckpt_60").exists())
        state = json.loads((out / "state.json").read_text())
        self.assertTrue(state["finished"])
        self.assertEqual(state["trainer"], "twin-v1")
        with torch.no_grad():
            for u in pools["case"] + pools["negative"]:
                for it in u.items:
                    e = encode_item(pol, it)
                    s = float(decision_value(pol.target_logprobs_full(None, e.target, inputs=e.inputs), e))
                    self.assertTrue(s > 1.0 if it.role == "present" else s < -1.0, (it.key, s))
                    self.assertLess(abs(s), 12.0)                      # bounded: no cross-entropy on the decision
            kls = []
            for u in pools["replay"] + pools["generic"]:
                e = encode_item(pol, u.items[0])
                kls.append(float(kl_to_base(pol.base_logprobs_full(None, e.target, inputs=e.inputs)[e.k],
                                            pol.target_logprobs_full(None, e.target, inputs=e.inputs)[e.k])))
        self.assertLess(max(kls), 0.02)
        rec = [json.loads(l) for l in (out / "train_log.jsonl").read_text().splitlines()]
        self.assertGreater(rec[-1]["right"], 0.95)
        self.assertLess(rec[-1]["format"], rec[0]["format"])
        # a finished run is not repeated
        import medscope.train.twin as twin
        self.assertEqual(twin.train_twin(pol, pools, out, steps=60, log=lambda s: None), final)

    def test_without_the_anchor_the_answers_drift_more(self):
        import torch
        from medscope.train.twin import encode_item, kl_to_base

        def drift(pol, pools):
            with torch.no_grad():
                out = []
                for u in pools["replay"] + pools["generic"]:
                    e = encode_item(pol, u.items[0])
                    out.append(float(kl_to_base(pol.base_logprobs_full(None, e.target, inputs=e.inputs)[e.k],
                                                pol.target_logprobs_full(None, e.target, inputs=e.inputs)[e.k])))
                return sum(out) / len(out)
        with_anchor = drift(*self._run(w_kl=5.0, mix={"case": 3, "negative": 4, "replay": 2, "generic": 1})[:2])
        without = drift(*self._run(w_kl=0.0, mix={"case": 3, "negative": 4, "replay": 2, "generic": 1})[:2])
        self.assertLess(with_anchor, without)

    def test_two_pass_gradient_equals_the_direct_one(self):
        import torch
        from medscope.train.twin import pair_loss
        torch.manual_seed(1)
        theta = torch.randn(5, requires_grad=True)
        A = torch.randn(3, 5)                                     # three views: s_i = A_i . theta
        is_p = torch.tensor([True, True, False])
        s = A @ theta
        direct = torch.autograd.grad(pair_loss(s[is_p], s[~is_p], 4.0, 0.1), theta)[0]
        leaf = (A @ theta).detach().clone().requires_grad_(True)
        pair_loss(leaf[is_p], leaf[~is_p], 4.0, 0.1).backward()
        two_pass = sum(torch.autograd.grad(float(g) * (A[i] @ theta), theta)[0] for i, g in enumerate(leaf.grad))
        self.assertTrue(torch.allclose(direct, two_pass, atol=1e-6))


if __name__ == "__main__":
    unittest.main()
