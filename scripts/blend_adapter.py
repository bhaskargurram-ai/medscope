"""Amendment 24: keep only part of a LoRA adapter's effect (a blend of the trained model with its base).

A LoRA layer adds scale * B @ A to a base weight, so multiplying every B by `share` gives the straight line between the
base model (share 0) and the trained model (share 1). Nothing is trained.

    python scripts/blend_adapter.py --adapter ADAPTER --share 0.5 --out FOLDER
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path


def blend(adapter: Path, share: float, out: Path) -> int:
    """Write the adapter with every B matrix times `share`; returns the number of layers scaled."""
    from safetensors.torch import load_file, save_file
    if not 0 < share < 1:
        raise ValueError("share must lie between 0 and 1")
    cfg = json.loads((adapter / "adapter_config.json").read_text())
    if cfg.get("modules_to_save") or cfg.get("use_dora") or cfg.get("bias", "none") != "none":
        raise SystemExit(f"{adapter}: not a plain LoRA adapter, scaling B would not give the blend")
    tensors = load_file(str(adapter / "adapter_model.safetensors"))
    other = [k for k in tensors if ".lora_A." not in k and ".lora_B." not in k]
    if other:
        raise SystemExit(f"{adapter}: weights that are not LoRA matrices: {other[:3]}")
    n = 0
    for k in tensors:
        if ".lora_B." in k:
            tensors[k] = (tensors[k].float() * share).contiguous()      # float: no rounding in 16-bit
            n += 1
    if not n:
        raise SystemExit(f"{adapter}: no LoRA matrices found")
    out.mkdir(parents=True, exist_ok=True)
    save_file(tensors, str(out / "adapter_model.safetensors"), metadata={"format": "pt"})
    (out / "blend.json").write_text(json.dumps({"adapter": str(adapter), "share": share, "layers": n}, indent=1))
    shutil.copy(adapter / "adapter_config.json", out / "adapter_config.json")     # last: marks a finished folder
    return n


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--adapter", required=True, type=Path)
    ap.add_argument("--share", required=True, type=float)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    print(f"{a.out}: {blend(a.adapter, a.share, a.out)} layers at {a.share:g} of the trained effect")
