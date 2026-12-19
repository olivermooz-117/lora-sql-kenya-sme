#!/usr/bin/env python3
"""CPU-friendly LoRA supervised fine-tuning for Kenyan SME text-to-SQL.
Compatible with TRL 1.19.x
"""

import argparse
import json
import math
from pathlib import Path

import torch
from datasets import Dataset
from peft import LoraConfig, TaskType, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer, set_seed
from trl import SFTConfig, SFTTrainer

from src.config import TrainConfig
from src.prompts import build_prompt


def load_data(path: str, max_samples: int | None = None):
    """Build prompt-completion examples; loss is applied to SQL completion only."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))

    if max_samples is not None:
        if max_samples < 1:
            raise ValueError("--max-samples must be positive")
        data = data[:max_samples]

    if not data:
        raise ValueError("Training dataset is empty.")

    prompts = []
    completions = []

    for example in data:
        if not example.get("question") or not example.get("sql"):
            raise ValueError(f"Invalid training example: {example}")

        prompts.append(build_prompt(example["question"]))
        completions.append(example["sql"].strip() + "<|im_end|>")

    return Dataset.from_dict({
        "prompt": prompts,
        "completion": completions,
    })


def main():
    parser = argparse.ArgumentParser(description="LoRA fine-tune for Kenyan SME text-to-SQL")
    parser.add_argument("--model", default=None, help="Base model name or path")
    parser.add_argument("--r", type=int, default=None, help="LoRA rank")
    parser.add_argument("--lr", type=float, default=None, help="Learning rate")
    parser.add_argument("--epochs", type=int, default=None)
    parser.add_argument("--max-samples", type=int, default=None)
    parser.add_argument("--output", default=None, help="Output directory for the adapter")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--warmup-ratio", type=float, default=None)

    args = parser.parse_args()

    cfg = TrainConfig()

    if args.model:
        cfg.model_name = args.model
    if args.r is not None:
        if args.r < 1:
            raise ValueError("LoRA rank must be positive.")
        cfg.lora_r = args.r
        cfg.lora_alpha = args.r * 2
    if args.lr is not None:
        if args.lr <= 0:
            raise ValueError("Learning rate must be positive.")
        cfg.learning_rate = args.lr
    if args.epochs is not None:
        if args.epochs < 1:
            raise ValueError("Epochs must be positive.")
        cfg.num_epochs = args.epochs
    if args.max_samples is not None:
        cfg.max_train_samples = args.max_samples
    if args.output:
        cfg.output_dir = args.output
    if args.seed is not None:
        cfg.seed = args.seed
    if args.warmup_ratio is not None:
        if not 0 <= args.warmup_ratio < 1:
            raise ValueError("Warmup ratio must be between 0 and 1.")
        cfg.warmup_ratio = args.warmup_ratio

    output_dir = Path(cfg.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    set_seed(cfg.seed)

    print("=" * 60)
    print("LoRA TEXT-TO-SQL TRAINING")
    print(f"Model          : {cfg.model_name}")
    print(f"LoRA rank      : {cfg.lora_r}")
    print(f"LoRA alpha     : {cfg.lora_alpha}")
    print(f"Learning rate  : {cfg.learning_rate}")
    print(f"Epochs         : {cfg.num_epochs}")
    print(f"Training limit : {cfg.max_train_samples or 'all'}")
    print(f"Max sequence   : {cfg.max_seq_length}")
    print(f"Output         : {output_dir}")
    print("=" * 60)

    # Tokenizer
    tokenizer = AutoTokenizer.from_pretrained(cfg.model_name, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    # Load frozen base model in CPU float32
    print("\nLoading base model on CPU...")
    model = AutoModelForCausalLM.from_pretrained(
        cfg.model_name,
        dtype=torch.float32,
        device_map="cpu",
        low_cpu_mem_usage=True,
        trust_remote_code=True,
    )
    model.config.use_cache = False

    # Attach trainable LoRA adapters
    lora_config = LoraConfig(
        r=cfg.lora_r,
        lora_alpha=cfg.lora_alpha,
        lora_dropout=cfg.lora_dropout,
        target_modules=cfg.target_modules,
        bias="none",
        task_type=TaskType.CAUSAL_LM,
    )
    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()

    # Prepare prompt-completion dataset
    train_ds = load_data(cfg.train_file, cfg.max_train_samples)
    print(f"\nTraining examples: {len(train_ds)}")

    # Include the final partial gradient-accumulation batch.
    effective_batch_size = (
        cfg.per_device_train_batch_size * cfg.gradient_accumulation_steps
    )
    steps_per_epoch = max(1, math.ceil(len(train_ds) / effective_batch_size))
    total_steps = steps_per_epoch * cfg.num_epochs
    warmup_steps = max(1, math.ceil(total_steps * cfg.warmup_ratio))

    print(f"Approx steps/epoch : {steps_per_epoch}")
    print(f"Total steps        : {total_steps}")
    print(f"Warmup steps       : {warmup_steps}")

    # SFTConfig – only arguments that exist in TRL 1.19.0
    training_args = SFTConfig(
        output_dir=str(output_dir),
        num_train_epochs=cfg.num_epochs,
        per_device_train_batch_size=cfg.per_device_train_batch_size,
        gradient_accumulation_steps=cfg.gradient_accumulation_steps,
        learning_rate=cfg.learning_rate,
        weight_decay=cfg.weight_decay,
        warmup_steps=warmup_steps,                 # TRL 1.19 uses this
        logging_steps=cfg.logging_steps,
        logging_first_step=True,
        save_strategy="epoch",
        save_total_limit=2,
        fp16=False,
        bf16=False,
        use_cpu=True,
        optim="adamw_torch",
        lr_scheduler_type="cosine",
        report_to=cfg.report_to,
        seed=cfg.seed,
        data_seed=cfg.seed,
        dataloader_num_workers=0,
        dataloader_pin_memory=False,
        max_grad_norm=1.0,
        max_length=cfg.max_seq_length,
        completion_only_loss=True,
        packing=False,
        gradient_checkpointing=False,
        remove_unused_columns=False,
    )

    trainer = SFTTrainer(
        model=model,
        args=training_args,
        train_dataset=train_ds,
        processing_class=tokenizer,
    )

    print("\nStarting training...")
    result = trainer.train()

    # Save adapter + tokenizer
    trainer.save_model(str(output_dir))
    tokenizer.save_pretrained(str(output_dir))

    # Save experiment metadata
    metadata = {
        "model": cfg.model_name,
        "method": "LoRA",
        "rank": cfg.lora_r,
        "alpha": cfg.lora_alpha,
        "dropout": cfg.lora_dropout,
        "learning_rate": cfg.learning_rate,
        "warmup_ratio": cfg.warmup_ratio,
        "warmup_steps": warmup_steps,
        "epochs": cfg.num_epochs,
        "training_examples": len(train_ds),
        "max_seq_length": cfg.max_seq_length,
        "completion_only_loss": True,
        "seed": cfg.seed,
        "train_loss": float(result.training_loss),
    }
    (output_dir / "training_config.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )

    print("\n" + "=" * 60)
    print("TRAINING COMPLETED")
    print(f"Training loss : {result.training_loss:.4f}")
    print(f"Adapter path  : {output_dir}")
    print("=" * 60)


if __name__ == "__main__":
    main()
