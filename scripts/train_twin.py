"""Twin training of a LoRA adapter (Amendment 19; medscope/train/twin.py), with Unsloth where it loads.

    python scripts/train_twin.py --model lingshu-medical-mllm/Lingshu-7B --views TRAIN_VIEWS... --negatives NEG... \
        --replay REPLAY --steps 1000 --out ADAPTERS/v12_lingshu
    --loader auto     Unsloth; if it cannot load the model, the PEFT loader of this repository (same adapters:
                      rank 16 on the language layers, vision layers frozen). The one used is written to OUT/loader.json.
    --mix-only FILE   write the training pools (numbers of cases, views, anchors) to FILE and stop; no model is loaded.
Rerunning with the same --out resumes from the last checkpoint. OUT/ckpt_<step> are the checkpoints kept for the
choice on validation data; OUT/final is the last step.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True)
    ap.add_argument("--loader", choices=["auto", "unsloth", "peft"], default="auto")
    ap.add_argument("--quant", choices=["auto", "4bit", "none"], default="auto",
                    help="auto: 4-bit only on a GPU under 20 GB. Test the adapter at the precision it was trained in.")
    ap.add_argument("--views", nargs="+", required=True, help="lesion views (original, erased, control edit)")
    ap.add_argument("--negatives", nargs="*", default=[], help="unedited images without the finding asked about")
    ap.add_argument("--replay", nargs="*", default=[], help="general questions: the anchor (views with meta.benchmark)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--steps", type=int, default=1000)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--mix", type=int, nargs=4, default=[3, 2, 2, 1], metavar=("CASES", "NEGATIVES", "REPLAY", "GENERIC"),
                    help="units of each kind in one optimizer step")
    ap.add_argument("--tau", type=float, default=4.0, help="margin between twins, in log-odds")
    ap.add_argument("--lam", type=float, default=0.1, help="weight of the centring term")
    ap.add_argument("--w-pair", type=float, default=1.0)
    ap.add_argument("--w-kl", type=float, default=1.0, help="weight of the anchor (0: no anchor term)")
    ap.add_argument("--paraphrase-prob", type=float, default=0.5)
    ap.add_argument("--lora-r", type=int, default=16)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--save-every", type=int, default=250)
    ap.add_argument("--limit", type=int, default=None, help="use only the first N units of each pool (trial runs)")
    ap.add_argument("--mix-only", default=None, metavar="FILE.json")
    return ap


def load_pools(args) -> dict:
    from medscope.eval.runner import load_views
    from medscope.train.twin import build_pools
    views = [v for f in args.views for v in load_views(f)]
    negs = [v for f in args.negatives for v in load_views(f)]
    replay = [v for f in args.replay for v in load_views(f)]
    pools = build_pools(views, negs, replay, args.paraphrase_prob)
    if args.limit:
        pools = {k: u[:args.limit] for k, u in pools.items()}
    return pools


def load_policy(args):
    """(policy, loader name). Unsloth first; with --loader auto a failure to import or load falls back to PEFT."""
    quant = {"auto": None, "4bit": True, "none": False}[args.quant]
    if args.loader in ("auto", "unsloth"):
        try:
            from medscope.train.unsloth_policy import unsloth_policy
            p = unsloth_policy(args.model, load_in_4bit=quant, lora_r=args.lora_r, lora_alpha=2 * args.lora_r, seed=args.seed)
            return p, p.loader
        except Exception as e:  # noqa: BLE001 - any failure of the optional loader is reported, then the fallback runs
            if args.loader == "unsloth":
                raise
            print(f"Unsloth could not load {args.model} ({type(e).__name__}: {str(e)[:300]}); using the PEFT loader")
    from medscope.train.hf_policy import HFPolicy
    return HFPolicy(args.model, trainable=True, new_lora=True, load_in_4bit=quant, lora_r=args.lora_r), "peft"


def main() -> None:
    args = parser().parse_args()
    from medscope.train.twin import POOLS, pool_summary, train_twin

    pools = load_pools(args)
    summary = pool_summary(pools)
    print("training pools:", json.dumps(summary))
    if args.mix_only:
        Path(args.mix_only).parent.mkdir(parents=True, exist_ok=True)
        Path(args.mix_only).write_text(json.dumps(summary, indent=1))
        return
    mix = dict(zip(POOLS, args.mix))
    empty = [k for k in POOLS if mix[k] and not pools[k]]
    if empty:
        raise SystemExit(f"no training units for {empty}: check --views, --negatives and --replay")
    out = Path(args.out)
    state = json.loads((out / "state.json").read_text()) if (out / "state.json").exists() else {}
    if state.get("finished") and (out / "final").exists():
        print(f"already finished; final adapter is at {out / 'final'}")
        return

    policy, loader = load_policy(args)
    import random
    import numpy as np
    import torch
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    out.mkdir(parents=True, exist_ok=True)
    (out / "loader.json").write_text(json.dumps({
        "loader": loader, "model": args.model, "precision": "4bit" if policy.load_in_4bit else "16bit",
        "trainable_millions": round(sum(p.numel() for p in policy.model.parameters() if p.requires_grad) / 1e6, 1),
        "pools": summary}, indent=1))
    print(f"loader: {loader}; precision: {'4-bit' if policy.load_in_4bit else '16-bit'}")
    train_twin(policy, pools, out, steps=args.steps, lr=args.lr, mix=mix, tau=args.tau, lam=args.lam,
               w_pair=args.w_pair, w_kl=args.w_kl, seed=args.seed, save_every=args.save_every)


if __name__ == "__main__":
    main()
