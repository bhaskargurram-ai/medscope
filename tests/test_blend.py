"""Amendment 24 (R56): scaling an adapter, choosing a blend, the reading."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import blend_check as bc  # noqa: E402


def adapter(folder, extra=None, **cfg):
    torch = pytest.importorskip("torch")
    st = pytest.importorskip("safetensors.torch")
    folder.mkdir()
    a, b = torch.randn(4, 6), torch.randn(5, 4)
    st.save_file({"m.lora_A.weight": a, "m.lora_B.weight": b, **(extra or {})}, str(folder / "adapter_model.safetensors"))
    (folder / "adapter_config.json").write_text(json.dumps({"r": 4, "lora_alpha": 8, **cfg}))
    return a, b


def test_the_added_weight_is_exactly_the_share(tmp_path):
    import blend_adapter as ba
    a, b = adapter(tmp_path / "x")
    from safetensors.torch import load_file
    assert ba.blend(tmp_path / "x", 0.25, tmp_path / "y") == 1
    t = load_file(str(tmp_path / "y" / "adapter_model.safetensors"))
    assert np.allclose((t["m.lora_B.weight"] @ t["m.lora_A.weight"]).numpy(), 0.25 * (b @ a).numpy(), atol=1e-6)


def test_other_adapters_are_refused(tmp_path):
    import blend_adapter as ba
    adapter(tmp_path / "x", use_dora=True)
    with pytest.raises(SystemExit):
        ba.blend(tmp_path / "x", 0.5, tmp_path / "y")
    import torch
    adapter(tmp_path / "z", extra={"head.weight": torch.ones(2)})
    with pytest.raises(SystemExit):
        ba.blend(tmp_path / "z", 0.5, tmp_path / "y")


def test_choice_and_stop_rule():
    per = {m: {"a": 0.5, "b": 0.5} for m in ("base", "v4", "v6", *bc.blends())}
    r = bc.choose(per)
    assert r["chosen"].endswith("@0.25") and not r["goes_on"]            # a tie: the smaller share, and no gain
    per["v6@0.50"] = {"a": 0.4, "b": 0.8}
    r = bc.choose(per)
    assert r["chosen"] == "v6@0.50" and r["goes_on"]
    per["v4"] = {"a": 0.7, "b": 0.7}
    assert not bc.choose(per)["goes_on"]


def test_verdict_needs_all_three():
    ok = bc.verdict((0, -0.04, 0.04), (-0.1, -0.2, -0.01), (0.1, 0.02, 0.2))
    assert ok["passed"]
    assert not bc.verdict((0, -0.06, 0.04), (-0.1, -0.2, -0.01), (0.1, 0.02, 0.2))["passed"]
    assert not bc.verdict((0, -0.04, 0.04), (-0.1, -0.2, 0.01), (0.1, 0.02, 0.2))["passed"]
    assert not bc.verdict((0, -0.04, 0.04), (-0.1, -0.2, -0.01), (0.1, 0.0, 0.2))["passed"]


def test_names_match_the_stored_runs():
    assert bc.run_name("base", "ext3") == "v2_base_qwen35_ext3" and bc.run_name("v4", "main") == "v4_final_test"
    assert bc.run_name("v6@0.50", "ext3") == "v16_v6_b050_ext3" and bc.run_name("v4", "val") == "v16_v4_val"
