"""Twin training (Amendment 19): locate, then answer; the present/absent decision is trained on pairs; an anchor
keeps the base model's answers on everything else.

Why it exists. MedScope-4B and MedScope-4B-N withdraw an erased finding, but on two benchmarks built by others they
do worse than their own base model: they learned to say "no" (Amendment 17). The earlier recipe (i) put an unbounded
cross-entropy on the yes/no answer, with a third or more of the training views labelled "absent", (ii) taught "no
abnormality" for an erased lesion whatever the question was, and (iii) had nothing that held the model's answers
in place on images and questions outside the task. This trainer changes those three things.

One reply format, one turn, under the benchmark's own prompt:

    Region: [x1, y1, x2, y2]                      the finding the question names is here
    <final>{"action": "answer", "answer": "Yes", "box": [x1, y1, x2, y2]}</final>

    Region: none                                  looked for it; it is not there
    <final>{"action": "answer", "answer": "No"}</final>

    Region: whole image                           the question is not about one finding
    <final>{"action": "answer", "answer": "..."}</final>

Four kinds of training unit:

  case      the views of one lesion case: the original and the control edit (finding present, with its box) and the
            erased twin (finding absent). The erased twin is used only when the question names the finding (a yes/no
            question): an erased lesion shows that this finding is gone, not that the image is normal.
  negative  an unedited image without the finding the question names.
  replay    an ordinary question from the general-VQA training pool, answered from the whole image.
  generic   "is anything abnormal here?" (own wordings) on an unedited image of that pool.

Losses:

  decision  s(x) = log p(first token of a box | x) - log p("none" | x), read at the one position where the two replies
            part. For a case, over its present views P and absent views A:
                mean softplus(tau - (s_p - s_a))   +   lam * ((mean s_P + mean s_A) / 2)^2
            a margin between twins, bounded at tau, and a centring term for the pair. A unit with one side only gets
            softplus(tau/2 - s) or softplus(tau/2 + s). No cross-entropy is put on this token, so the decision is
            never pushed beyond the margin.
  format    cross-entropy on every other token of the reply (the box, the answer, the closing tags).
  anchor    replay and generic units: KL(base || model) on the first token of the answer, the base being the same
            network with its adapters switched off. Cross-entropy only on the fixed tokens around the answer; the
            gold answer of a replay question is used to place the positions and is not a training target.

A case is two passes: s for all its views without gradients, the gradient of the decision loss with respect to each
s, then one view at a time with gradients (loss = format + g_i * s_i). This gives the exact gradient of the pair loss
while only one view's graph is in memory.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from ..actions import absent_reply, normalise_answer
from ..agent.prompts import start_messages
from ..data.loaders.common import stable_index
from ..data.schema import View, ViewKind
from ..data.views import load_image
from .common import append_log, checkpoint_path, load_adapter_weights, load_optimizer, lr_at, read_state, save_optimizer, write_state

TRAINER = "twin-v1"
REGION_NONE, REGION_WHOLE = "none", "whole image"
REF_BOX = [100, 100, 200, 200]          # stands in for a box where only its first token matters
# Own wordings of "is anything abnormal?"; none is a template of RadImageNet-VQA (scripts/outside_benchmarks.py)
GENERIC = (
    "Is anything abnormal in this picture?",
    "Do you see any abnormal finding?",
    "Is there any abnormal finding in this image?",
    "Can you see an abnormality here?",
    "Is there a visible abnormality?",
)
POOLS = ("case", "negative", "replay", "generic")


# ------------------------------------------------------------------------------------------------ replies
def reply(region: str, answer: str, box: Optional[list[int]] = None) -> str:
    obj: dict = {"action": "answer", "answer": answer}
    if box is not None:
        obj["box"] = [int(x) for x in box]
    return f"Region: {region}\n<final>{json.dumps(obj)}</final>"


def present_reply(answer: str, box: list[int]) -> str:
    return reply(json.dumps([int(x) for x in box]), answer, box)


def absent_answer(view: View) -> Optional[str]:
    """The answer that says the named finding is not there, for a lesion view whose gold answer says it is.
    None when the question does not name the finding (an open question)."""
    return absent_reply(view.question, view.answer)


@dataclass
class Item:
    """One reply to train on (or to hold in place), for one image and question."""
    view: View
    role: str            # "present", "absent" or "anchor"
    target: str          # the reply that is teacher-forced
    alt: str             # the other reply: where the two part is the decision (or the first answer token)

    @property
    def key(self) -> str:
        return f"{self.view.view_id}|{self.role}"


@dataclass
class Unit:
    kind: str            # one of POOLS
    items: list[Item]


def lesion_items(views: dict[str, View]) -> list[Item]:
    """Items of one lesion case from its views by kind. The erased twin only for a question that names the finding."""
    out = []
    box = next((v.lesion_box for v in views.values() if v.lesion_box), None)
    for kind in ("original", "random_removal"):
        v = views.get(kind)
        if v is None or not (v.lesion_box or box):
            continue
        b = v.lesion_box or box
        no = absent_answer(v) or "No"
        out.append(Item(v, "present", present_reply(v.answer, b), reply(REGION_NONE, no)))
    e = views.get("target_removal")
    if e is not None and absent_answer(e) is not None:
        out.append(Item(e, "absent", reply(REGION_NONE, absent_answer(e)), present_reply(e.answer, e.lesion_box or box or REF_BOX)))
    return out


def negative_item(v: View) -> Item:
    present = "No" if normalise_answer(v.answer) == "yes" else "Yes"      # what the answer would be with the finding
    return Item(v, "absent", reply(REGION_NONE, v.answer), present_reply(present, REF_BOX))


def replay_item(v: View) -> Item:
    other = "Yes" if normalise_answer(v.answer) == "no" else "No"
    return Item(v, "anchor", reply(REGION_WHOLE, v.answer), reply(REGION_WHOLE, other))


def generic_item(v: View) -> Item:
    q = GENERIC[stable_index(v.image_path, len(GENERIC))]
    g = replace(v, view_id=f"{v.view_id}#generic", question=q, answer="Yes", lesion_box=None)
    return Item(g, "anchor", reply(REGION_WHOLE, "Yes"), reply(REGION_WHOLE, "No"))


def build_pools(views: list[View], negatives: list[View], replay: list[View], paraphrase_prob: float = 0.5) -> dict[str, list[Unit]]:
    """The four pools of training units. `views`: lesion views (any natural negatives among them join `negatives`);
    `replay`: general questions (views with meta.benchmark). Degraded copies are not used."""
    from ..data.paraphrase import TRAIN, paraphrase_view

    def reword(v: View) -> View:
        if paraphrase_prob > 0 and stable_index(v.case_id + "para", 1000) < 1000 * paraphrase_prob:
            return paraphrase_view(v, TRAIN)                 # one wording per case: all its views agree
        return v
    cases: dict[str, dict[str, View]] = {}
    negs = list(negatives)
    for v in views:
        if (v.meta or {}).get("benchmark"):
            continue                                          # a general question in a lesion file: not a lesion case
        if v.kind is ViewKind.NATURAL_NEGATIVE:
            negs.append(v)
        elif v.kind in (ViewKind.ORIGINAL, ViewKind.TARGET_REMOVAL, ViewKind.RANDOM_REMOVAL):
            cases.setdefault(v.case_id, {})[v.kind.value] = reword(v)
    pools: dict[str, list[Unit]] = {k: [] for k in POOLS}
    for cid in sorted(cases):
        items = lesion_items(cases[cid])
        if items:
            pools["case"].append(Unit("case", items))
    seen = set()
    for v in negs:
        if v.view_id not in seen:
            seen.add(v.view_id)
            pools["negative"].append(Unit("negative", [negative_item(reword(v))]))
    images = set()
    for v in replay:
        pools["replay"].append(Unit("replay", [replay_item(v)]))
        if v.image_path not in images:
            images.add(v.image_path)
            pools["generic"].append(Unit("generic", [generic_item(v)]))
    return pools


def pool_summary(pools: dict[str, list[Unit]]) -> dict:
    cases = pools["case"]
    roles = [it.role for u in cases for it in u.items]
    return {"cases": len(cases), "case_views_present": roles.count("present"), "case_views_absent": roles.count("absent"),
            "cases_with_erased_twin": sum(any(it.role == "absent" for it in u.items) for u in cases),
            "negatives": len(pools["negative"]), "replay": len(pools["replay"]), "generic": len(pools["generic"])}


# ------------------------------------------------------------------------------------------------ the schedule
def draw(pool: list, i: int, seed: int, salt: int):
    """The i-th unit drawn from a pool: pass after pass over a reshuffled order, a function of (seed, i) alone,
    so a resumed run continues exactly where it stopped."""
    n = len(pool)
    order = np.random.default_rng([seed, salt, i // n]).permutation(n)
    return pool[int(order[i % n])]


def step_units(pools: dict[str, list[Unit]], mix: dict[str, int], step: int, seed: int) -> list[Unit]:
    out = []
    for salt, kind in enumerate(POOLS):
        if not pools[kind]:
            continue
        for j in range(mix.get(kind, 0)):
            out.append(draw(pools[kind], step * mix[kind] + j, seed, salt))
    return out


# ------------------------------------------------------------------------------------------------ positions
def diverge(a: list[int], b: list[int]) -> int:
    k = 0
    while k < min(len(a), len(b)) and a[k] == b[k]:
        k += 1
    return k


def common_suffix(a: list[int], b: list[int]) -> int:
    k = 0
    while k < min(len(a), len(b)) and a[-1 - k] == b[-1 - k]:
        k += 1
    return k


@dataclass
class Encoded:
    item: Item
    inputs: object       # the tokenised conversation (CPU)
    target: object       # target token ids (1-D tensor)
    k: int               # the position where target and alt part
    tok_present: int     # decision items: first token of a box at k
    tok_absent: int      # decision items: the "none" token at k
    ce_positions: list[int]


def encode_item(policy, item: Item, image: Optional[np.ndarray] = None) -> Encoded:
    tgt, alt = policy.target_ids(item.target), policy.target_ids(item.alt)
    a, b = [int(x) for x in tgt], [int(x) for x in alt]
    k = diverge(a, b)
    if k >= min(len(a), len(b)):
        raise ValueError(f"the two replies of {item.key} do not part: {item.target!r} / {item.alt!r}")
    if item.role == "anchor":
        suffix = common_suffix(a, b)
        ce = list(range(k)) + list(range(len(a) - suffix, len(a)))       # the fixed tokens around the answer
        tp = ta = -1
    else:
        ce = [i for i in range(len(a)) if i != k]
        tp, ta = (a[k], b[k]) if item.role == "present" else (b[k], a[k])
    img = load_image(item.view.image_path) if image is None else image
    return Encoded(item, policy.encode_cpu(start_messages(img, item.view.question)), tgt, k, tp, ta, ce)


# ------------------------------------------------------------------------------------------------ losses
def pair_loss(sp, sa, tau: float, lam: float):
    """Decision loss of one unit from the decision values of its present views (sp) and absent views (sa), each a
    1-D tensor that may be empty."""
    import torch
    F = torch.nn.functional
    if len(sp) and len(sa):
        margin = F.softplus(tau - (sp[:, None] - sa[None, :])).mean()
        return margin + lam * ((sp.mean() + sa.mean()) / 2) ** 2
    if len(sp):
        return F.softplus(tau / 2 - sp).mean()
    return F.softplus(tau / 2 + sa).mean()


def decision_value(logp, e: Encoded):
    return logp[e.k, e.tok_present] - logp[e.k, e.tok_absent]


def format_loss(logp, e: Encoded):
    import torch
    idx = torch.tensor(e.ce_positions, dtype=torch.long, device=logp.device)
    return -logp[idx, e.target.to(logp.device)[idx]].mean()


def kl_to_base(base_logp_k, logp_k):
    """KL(base || model) at one position, both as log-probabilities over the vocabulary."""
    return (base_logp_k.exp() * (base_logp_k - logp_k)).sum()


# ------------------------------------------------------------------------------------------------ training
def train_twin(policy, pools: dict[str, list[Unit]], out_dir: str | Path, steps: int, lr: float = 1e-4,
               mix: Optional[dict[str, int]] = None, tau: float = 4.0, lam: float = 0.1, w_pair: float = 1.0,
               w_kl: float = 1.0, seed: int = 0, save_every: int = 250, keep_checkpoints: bool = True,
               log: Callable[[str], None] = print) -> Path:
    """Train for `steps` optimizer steps; each step is the units of `mix` (default 3 cases, 2 negatives, 2 replay,
    1 generic). The adapter is saved to OUT/ckpt_<step> every `save_every` steps (the candidates for selection on
    validation data) and to OUT/final at the end. Rerunning with the same OUT resumes."""
    import torch
    mix = mix or {"case": 3, "negative": 2, "replay": 2, "generic": 1}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    final = out / "final"
    state = read_state(out)
    if state.get("finished") and final.exists():
        log(f"already finished; final adapter is at {final}")
        return final
    if not pools["case"]:
        raise ValueError("no lesion cases to train on")
    model = policy.model
    model.train()
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=0.0)
    step = state.get("opt_step", 0)
    if step and state.get("trainer") != TRAINER:
        log(f"checkpoint from trainer {state.get('trainer')!r} discarded; starting over with {TRAINER}")
        step = 0
        (out / "train_log.jsonl").unlink(missing_ok=True)
    if step and checkpoint_path(out).exists():
        load_adapter_weights(model, checkpoint_path(out))
        load_optimizer(opt, out)
        log(f"resuming from optimizer step {step}")
    else:
        step = 0
    settings = {"trainer": TRAINER, "steps": steps, "lr": lr, "mix": mix, "tau": tau, "lam": lam, "w_pair": w_pair,
                "w_kl": w_kl, "seed": seed, "save_every": save_every}

    def save(tag_step: int, done: bool = False) -> None:
        policy.save_adapter(str(checkpoint_path(out)))
        save_optimizer(opt, out)
        if keep_checkpoints and not done:
            policy.save_adapter(str(out / f"ckpt_{tag_step}"))
        write_state(out, {**settings, "opt_step": tag_step, "finished": done})

    keys = ("format", "pair", "kl", "s_present", "s_absent", "right")
    running: dict[str, list[float]] = {k: [] for k in keys}
    t0 = time.time()
    while step < steps:
        units = step_units(pools, mix, step, seed)
        for unit in units:
            enc = [encode_item(policy, it) for it in unit.items]
            dec = [i for i, e in enumerate(enc) if e.item.role != "anchor"]
            grads = {}
            if len(dec) > 1:                      # first pass: the decision values, no gradients; then d(loss)/d(s)
                with torch.no_grad():
                    s0 = torch.stack([decision_value(policy.target_logprobs_full(None, enc[i].target, inputs=enc[i].inputs), enc[i])
                                      for i in dec]).float().cpu()
                leaf = s0.clone().requires_grad_(True)
                is_p = torch.tensor([enc[i].item.role == "present" for i in dec])
                lp = pair_loss(leaf[is_p], leaf[~is_p], tau, lam)
                lp.backward()
                grads = {i: float(g) for i, g in zip(dec, leaf.grad)}
                running["pair"].append(float(lp.detach()))
            for i, e in enumerate(enc):
                base_k = None
                if e.item.role == "anchor" and w_kl:     # the teacher first, so that only one graph is held
                    base_k = policy.base_logprobs_full(None, e.target, inputs=e.inputs)[e.k]
                logp = policy.target_logprobs_full(None, e.target, inputs=e.inputs)
                fmt = format_loss(logp, e)
                loss = fmt / len(enc)
                running["format"].append(float(fmt.detach()))
                if e.item.role == "anchor":
                    if base_k is not None:
                        kl = kl_to_base(base_k.to(logp.device), logp[e.k])
                        loss = loss + w_kl * kl / len(enc)
                        running["kl"].append(float(kl.detach()))
                else:
                    s = decision_value(logp, e)
                    present = e.item.role == "present"
                    sv = float(s.detach())
                    running["s_present" if present else "s_absent"].append(sv)
                    running["right"].append(float((sv > 0) == present))
                    if i in grads:
                        loss = loss + w_pair * grads[i] * s
                    else:                         # a unit with one side only: the loss is separable, one pass
                        z = s.new_zeros(0)
                        one = pair_loss(s[None] if present else z, z if present else s[None], tau, lam)
                        loss = loss + w_pair * one
                        running["pair"].append(float(one.detach()))
                (loss / len(units)).backward()
        for g in opt.param_groups:
            g["lr"] = lr_at(step, steps, lr)
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        opt.step()
        opt.zero_grad(set_to_none=True)
        step += 1
        if step % 10 == 0 or step == steps:
            rec = {"step": step, **{k: float(np.mean(v)) if v else float("nan") for k, v in running.items()},
                   "lr": opt.param_groups[0]["lr"], "secs": round(time.time() - t0)}
            append_log(out, rec)
            log(f"step {step}/{steps} format {rec['format']:.3f} pair {rec['pair']:.3f} kl {rec['kl']:.4f} | "
                f"s present {rec['s_present']:+.1f} absent {rec['s_absent']:+.1f} right {rec['right']:.0%} "
                f"({rec['secs']} s)")
            running = {k: [] for k in keys}
        if step % save_every == 0 and step < steps:
            save(step)
    policy.save_adapter(str(final))
    if keep_checkpoints:
        policy.save_adapter(str(out / f"ckpt_{steps}"))
    save(steps, done=True)
    log(f"saved final adapter to {final}")
    return final
