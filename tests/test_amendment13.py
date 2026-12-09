"""Amendment 13 (R37): visual contrastive decoding and its pre-registered reading."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from medscope.rewards import Outcome  # noqa: E402


def o(case, kind, action="answer", correct=False):
    return Outcome(view_id=f"{case}__{kind}", case_id=case, kind=kind, action=action, correct=correct, iou=0.0,
                   confidence=None, tool_calls=0, malformed=False, reward=0.0, breakdown={})


def test_contrast_matches_published_formula():
    torch = pytest.importorskip("torch")
    from medscope.train.vcd import contrast
    pos = torch.tensor([[4.0, 3.0, 0.0, -5.0]])
    neg = torch.tensor([[4.0, 1.0, 2.0, 0.0]])
    cd = contrast(torch, pos, neg, alpha=1.0, beta=0.1)
    # plausibility: keep tokens with p >= 0.1 * p_max under the real image, i.e. logit >= 4 + ln 0.1 = 1.70
    assert torch.isinf(cd[0, 2]) and torch.isinf(cd[0, 3])
    # (1 + a) * pos - a * neg on the kept tokens: token 1 (image-dependent) now beats token 0 (image-independent)
    assert cd[0, 0].item() == pytest.approx(4.0) and cd[0, 1].item() == pytest.approx(5.0)
    assert int(cd.argmax()) == 1
    # alpha 0 is plain greedy decoding
    assert int(contrast(torch, pos, neg, alpha=0.0, beta=0.1).argmax()) == int(pos.argmax())


def test_noise_is_reproducible_and_scaled():
    torch = pytest.importorskip("torch")
    from medscope.train.vcd import diffusion_noise
    x = torch.zeros(64, 32)
    a, b = diffusion_noise(torch, x, 500, 0), diffusion_noise(torch, x, 500, 0)
    assert torch.equal(a, b) and a.shape == x.shape
    assert 0.3 < float(a.std()) < 1.0            # at step 500 the image is mostly, not entirely, noise


def test_primary_reading(tmp_path, monkeypatch):
    from scripts import vcd_check as vc
    cases = [f"c{i:03d}" for i in range(60)]
    ours = [o(c, "target_removal", "answer", True) for c in cases] + [o(c, "random_removal", "answer", True) for c in cases]
    vcd = [o(c, "target_removal", "answer", False) for c in cases] + [o(c, "random_removal", "answer", True) for c in cases]
    runs = {"ours": ours, "vcd": vcd, "base": vcd}
    for name in runs:
        (tmp_path / name).mkdir()
        (tmp_path / name / "outcomes.jsonl").write_text("")
    monkeypatch.setattr(vc, "load_outcomes", lambda d: runs[Path(d).name])
    out = tmp_path / "r37.md"
    monkeypatch.setattr(sys, "argv", ["vcd_check", "--results", str(tmp_path), "--title", "t", "--ours", "M=ours",
                                      "--vcd", "V=vcd", "--base", "B=base", "--primary", "--out", str(out)])
    vc.main()
    assert "**holds against VCD**" in out.read_text()


def test_vcd_flag_registered():
    src = (ROOT / "scripts" / "evaluate.py").read_text()
    assert '"--decoding"' in src and "VCDPolicy" in src
    assert json.dumps({"alpha": 1.0}) == '{"alpha": 1.0}'
