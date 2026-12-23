"""Can Unsloth load a vision-language model in 4-bit and attach LoRA adapters to its vision and language layers?

    python scripts/unsloth_probe.py HF_MODEL_ID

Prints one line, "RESULT {json}", with ok, the Unsloth version and the number of trainable parameters, or the error.
Used by notebook 66 (Amendment 18) to see which candidate base models can be trained with Unsloth. Nothing is trained.
"""

import json
import sys


def main() -> None:
    repo = sys.argv[1]
    try:
        import unsloth
        from unsloth import FastVisionModel
        model, _ = FastVisionModel.from_pretrained(repo, load_in_4bit=True, use_gradient_checkpointing="unsloth")
        model = FastVisionModel.get_peft_model(
            model, finetune_vision_layers=True, finetune_language_layers=True, finetune_attention_modules=True,
            finetune_mlp_modules=True, r=16, lora_alpha=16, lora_dropout=0, bias="none", random_state=3407)
        n = sum(p.numel() for p in model.parameters() if p.requires_grad)
        v = sum(p.numel() for k, p in model.named_parameters() if p.requires_grad and ("vision" in k or "visual" in k))
        out = {"ok": True, "unsloth": unsloth.__version__, "trainable_millions": round(n / 1e6, 1),
               "in_vision_millions": round(v / 1e6, 1)}
    except Exception as e:  # the point of the probe is to report any failure, whatever its kind
        out = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:400]}"}
    print("RESULT " + json.dumps(out))


if __name__ == "__main__":
    main()
