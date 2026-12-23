"""Does the test loader attach a saved LoRA adapter in full?

    python scripts/check_adapter.py --model HF_MODEL_ID --adapter ADAPTER_DIR [--quant none]

The adapter is loaded the way scripts/evaluate.py loads it (HFPolicy with --adapter), and every tensor of the saved
file is compared with the tensor the loaded model holds under the same name. Prints one line, "RESULT {json}", and
exits with an error if a saved tensor is missing from the loaded model or differs. Used before an adapter trained by
another loader (Unsloth) is tested: a module the test loader did not match would otherwise go unnoticed and the test
would silently measure a different model.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def compare(saved: dict, loaded: dict) -> dict:
    """saved, loaded: tensor name -> tensor (adapter file, loaded model). Counts and the first few problem names."""
    import torch
    missing = [k for k in saved if k not in loaded]
    differ = [k for k in saved if k in loaded and (saved[k].shape != loaded[k].shape or not torch.equal(
        saved[k].float().cpu(), loaded[k].float().cpu()))]
    nonzero = sum(1 for k, v in saved.items() if "lora_B" in k and bool((v != 0).any()))
    return {"saved_tensors": len(saved), "missing_in_model": len(missing), "different": len(differ),
            "extra_in_model": len([k for k in loaded if k not in saved]),
            "trained_B_tensors": nonzero, "of_B_tensors": sum("lora_B" in k for k in saved),
            "ok": bool(saved) and not missing and not differ, "examples": (missing + differ)[:5]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True)
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--quant", choices=["auto", "4bit", "none"], default="auto")
    args = ap.parse_args()

    from peft.utils import get_peft_model_state_dict
    from safetensors.torch import load_file

    from medscope.train.hf_policy import HFPolicy
    path = Path(args.adapter) / "adapter_model.safetensors"
    if not path.exists():
        raise SystemExit(f"no adapter_model.safetensors in {args.adapter}")
    saved = load_file(str(path))
    policy = HFPolicy(args.model, adapter=args.adapter, load_in_4bit={"auto": None, "4bit": True, "none": False}[args.quant])
    res = compare(saved, get_peft_model_state_dict(policy.model))
    print("RESULT " + json.dumps(res))
    if not res["ok"]:
        raise SystemExit("the adapter is not attached in full: do not test it with this loader")


if __name__ == "__main__":
    main()
