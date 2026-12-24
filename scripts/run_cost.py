"""What one answer costs on one GPU (R51, Amendment 22): time per image, peak GPU memory and size, one image at a time.

    python scripts/run_cost.py --model BASE [--adapter DIR] --views VIEWS... --n 60 --name NAME --out cost.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True)
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--views", nargs="+", required=True)
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--name", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    import torch
    from medscope.agent.episode import run_episodes
    from medscope.data.loaders.common import stable_index
    from medscope.eval.runner import load_views
    from medscope.rewards import load_config
    from medscope.train.hf_policy import HFPolicy
    views = sorted((v for f in args.views for v in load_views(f)), key=lambda v: stable_index(v.view_id, 10 ** 9))[:args.n + 3]
    policy = HFPolicy(args.model, adapter=args.adapter, load_in_4bit=False, max_new_tokens=1536)
    cfg = load_config()
    torch.cuda.reset_peak_memory_stats()
    secs = []
    for i, v in enumerate(views):
        t0 = time.time()
        run_episodes(policy, [v], cfg, sample=False)
        if i >= 3:                       # the first three warm up
            secs.append(time.time() - t0)
    params = sum(p.numel() for p in policy.model.parameters())
    row = {"name": args.name, "images": len(secs), "median_s": round(float(np.median(secs)), 2), "p95_s": round(float(np.quantile(secs, 0.95)), 2),
           "peak_gpu_gb": round(torch.cuda.max_memory_allocated() / 2 ** 30, 1), "parameters_bn": round(params / 1e9, 2),
           "gpu": torch.cuda.get_device_name(0)}
    path = Path(args.out)
    rows = [r for r in (json.loads(path.read_text()) if path.exists() else []) if r["name"] != args.name] + [row]
    path.write_text(json.dumps(rows, indent=1))
    print(json.dumps(row))


if __name__ == "__main__":
    main()
