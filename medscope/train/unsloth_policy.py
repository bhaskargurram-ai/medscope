"""Load a vision-language model for training with Unsloth, behind the same interface as HFPolicy.

Unsloth loads the model (4-bit or 16-bit) and attaches the LoRA adapters; the rest of the code (prompt encoding,
log-probabilities, saving) is HFPolicy's, so a model trained here is evaluated by scripts/evaluate.py like any other
adapter. `import unsloth` has to come before transformers, so the training script imports this module first.
"""

from __future__ import annotations

from typing import Optional


def unsloth_policy(model_id: str, load_in_4bit: Optional[bool] = None, lora_r: int = 16, lora_alpha: int = 32,
                   vision: bool = False, seed: int = 0, max_image_side: int = 768):
    """An HFPolicy whose model was loaded and given LoRA adapters by Unsloth, ready for training.
    `vision`: also adapt the vision layers (off in the recipe: Amendment 19 gives the reason)."""
    import unsloth  # noqa: F401  (first: it patches transformers)
    from unsloth import FastVisionModel
    import torch

    from .hf_policy import HFPolicy, pick_dtype, pick_quantization

    if load_in_4bit is None:
        load_in_4bit = pick_quantization(torch)
    print(f"loading {model_id} with Unsloth {unsloth.__version__} in {'4-bit' if load_in_4bit else '16-bit'}")
    model, _ = FastVisionModel.from_pretrained(model_id, load_in_4bit=load_in_4bit,
                                               use_gradient_checkpointing="unsloth")
    # prompts are encoded by the model's own processor, the one scripts/evaluate.py uses: training and testing
    # then see the same tokens whatever copy of the weights Unsloth chose to download
    from transformers import AutoProcessor
    processor = AutoProcessor.from_pretrained(model_id)
    model = FastVisionModel.get_peft_model(
        model, finetune_vision_layers=vision, finetune_language_layers=True, finetune_attention_modules=True,
        finetune_mlp_modules=True, r=lora_r, lora_alpha=lora_alpha, lora_dropout=0, bias="none", random_state=seed,
        use_rslora=False)
    FastVisionModel.for_training(model)

    p = HFPolicy.__new__(HFPolicy)
    p.torch = torch
    p.model_id = model_id
    p.max_new_tokens, p.temperature, p.top_p = 384, 1.0, 1.0
    p.max_image_side = max_image_side
    p.dtype = pick_dtype(torch, model_id)
    p.load_in_4bit = load_in_4bit
    p.processor = processor
    p.tokenizer = getattr(processor, "tokenizer", processor)
    if p.tokenizer.pad_token_id is None:
        p.tokenizer.pad_token = p.tokenizer.eos_token
    template = getattr(processor, "chat_template", None) or getattr(p.tokenizer, "chat_template", None) or ""
    p.template_kwargs = {"enable_thinking": False} if "enable_thinking" in str(template) else {}
    p.model = model
    p.end_of_turn_id = p._find_end_of_turn_id()
    n = sum(x.numel() for x in model.parameters() if x.requires_grad)
    print(f"LoRA rank {lora_r} (alpha {lora_alpha}), vision adapted: {vision}; trainable {n / 1e6:.1f}M")
    p.loader = f"unsloth {unsloth.__version__}"
    return p
