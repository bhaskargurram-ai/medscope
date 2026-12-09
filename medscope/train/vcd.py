"""Visual contrastive decoding (VCD) for the open-weight models: a training-free mitigation of answers that do not
depend on the image (Leng et al., "Mitigating Object Hallucinations in Large Vision-Language Models through Visual
Contrastive Decoding", CVPR 2024), used as the comparison method of R37 (docs/REVIEW_EXPERIMENTS.md, Amendment 13).

At every generated token, the scores the model gives with the real image are contrasted with the scores it gives with
a noise-corrupted copy of the same image:

    cd = (1 + alpha) * logits(image) - alpha * logits(noised image)

restricted to tokens whose probability with the real image is at least beta times that of the most likely token (the
adaptive plausibility constraint). Greedy decoding then picks the highest contrasted score. With alpha = 0 this is
plain greedy decoding, which the notebook uses as a check of the plumbing.

The noised image follows the published code: forward diffusion noise at step `noise_step` of a 1,000-step schedule
(betas = sigmoid(linspace(-6, 6, 1000)) * (0.5e-2 - 1e-5) + 1e-5), added to the model's preprocessed pixel tensor,
with a fixed seed so every run is reproducible. Every image in the conversation is noised, including the crops that
tool calls return. Defaults are the published ones (alpha 1, beta 0.1, step 500); nothing was tuned on test data.

The contrast branch is recomputed over the whole sequence at each step without a cache (as token_logprobs does), which
works for every architecture the project uses, at the cost of speed; VCD therefore runs one conversation at a time.
"""

from __future__ import annotations

import math
from typing import Optional

from .hf_policy import HFPolicy

NOISE_STEPS = 1000


def diffusion_noise(torch, x, step: int = 500, seed: int = 0):
    """Forward-diffusion noise at `step` of the VCD schedule, added to a pixel tensor (same shape, device, dtype)."""
    betas = torch.sigmoid(torch.linspace(-6, 6, NOISE_STEPS)) * (0.5e-2 - 1e-5) + 1e-5
    alpha_bar = torch.cumprod(1 - betas, dim=0)[step]
    gen = torch.Generator(device="cpu").manual_seed(seed)
    noise = torch.randn(tuple(x.shape), generator=gen, dtype=torch.float32)
    noisy = alpha_bar.sqrt() * x.detach().float().cpu() + (1 - alpha_bar).sqrt() * noise
    return noisy.to(device=x.device, dtype=x.dtype)


def contrast(torch, pos, neg, alpha: float, beta: float):
    """VCD scores from the logits with the real image (pos) and with the noised image (neg), both [batch, vocab]."""
    pos, neg = pos.float(), neg.float()
    cutoff = math.log(beta) + pos.max(dim=-1, keepdim=True).values
    cd = (1 + alpha) * pos - alpha * neg
    return cd.masked_fill(pos < cutoff, -float("inf"))


class VCDProcessor:
    """Logits processor: replaces the scores of the real-image branch by the VCD contrast."""

    def __init__(self, model, neg_inputs: dict, prompt_mask, alpha: float, beta: float):
        self.model, self.neg, self.prompt_mask = model, neg_inputs, prompt_mask
        self.alpha, self.beta = alpha, beta

    def __call__(self, input_ids, scores):
        import torch
        if self.alpha == 0:
            return scores
        n_prompt = self.prompt_mask.shape[1]
        n_new = input_ids.shape[1] - n_prompt
        mask = torch.cat([self.prompt_mask, self.prompt_mask.new_ones((input_ids.shape[0], n_new))], dim=1)
        extra = {}
        for k, v in self.neg.items():
            # per-token tensors of the prompt (e.g. token type ids) are extended over the generated tokens with zeros
            if (torch.is_tensor(v) and v.dim() == 2 and v.shape[1] == n_prompt and "pixel" not in k
                    and "grid" not in k):
                v = torch.cat([v, v.new_zeros((v.shape[0], n_new))], dim=1)
            extra[k] = v
        with torch.no_grad():
            try:
                logits = self.model(input_ids=input_ids, attention_mask=mask, **extra, use_cache=False,
                                    logits_to_keep=1).logits[:, -1]
            except TypeError:   # a model without logits_to_keep
                logits = self.model(input_ids=input_ids, attention_mask=mask, **extra, use_cache=False).logits[:, -1]
        return contrast(torch, scores, logits, self.alpha, self.beta).to(scores.dtype)


class VCDPolicy(HFPolicy):
    """HFPolicy whose greedy decoding is visual contrastive decoding. Everything else (prompt, tools, parsing,
    scoring) is unchanged."""

    def __init__(self, *args, alpha: float = 1.0, beta: float = 0.1, noise_step: int = 500, seed: int = 0, **kw):
        super().__init__(*args, **kw)
        self.vcd = dict(alpha=alpha, beta=beta, noise_step=noise_step, seed=seed)
        self._no_batch = True               # one conversation at a time (see the module docstring)
        print(f"visual contrastive decoding: alpha {alpha}, beta {beta}, noise step {noise_step}, seed {seed}")

    def _generate(self, inputs, sample: bool, n: int = 1):
        from transformers import LogitsProcessorList

        from ..confidence import GreedyProbRecorder
        if sample or n != 1:
            raise ValueError("VCD is used for greedy evaluation only")
        torch = self.torch
        neg: dict = {k: v for k, v in inputs.items() if k not in ("input_ids", "attention_mask")}
        if "pixel_values" in neg:
            neg["pixel_values"] = diffusion_noise(torch, neg["pixel_values"], self.vcd["noise_step"], self.vcd["seed"])
        procs = []
        if "pixel_values" in neg:
            procs.append(VCDProcessor(self.model, neg, inputs["attention_mask"], self.vcd["alpha"], self.vcd["beta"]))
        recorder = GreedyProbRecorder()      # records the probability of the chosen token under the VCD scores
        procs.append(recorder)
        kw = self._gen_kwargs(False)
        kw["logits_processor"] = LogitsProcessorList(procs)
        out = self.model.generate(**inputs, **kw)
        return out, recorder


def vcd_settings(policy) -> Optional[dict]:
    return getattr(policy, "vcd", None)
