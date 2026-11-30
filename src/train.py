#!/usr/bin/env python3
"""
LoRA fine-tuning for text-to-SQL on a small open model.
Designed to run on CPU (ThinkPad X390 Yoga class hardware).

Usage examples:
  python -m src.train
  python -m src.train --r 16 --lr 1e-4 --max-samples 250 --output adapters/r16_lr1e4_n250
"""

import argparse
import json
import os
import sys
from pathlib import Path

import torch
from datasets import Dataset
from peft import LoraConfig, get_peft_model, TaskType
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    TrainingArguments,
    DataCollatorForLanguageModeling,
)
from trl import SFTTrainer

# Local imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.config import TrainConfig
from src.prompts import build_training_example


def load_data(path: str, max_samples: int | None = None):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if max_samples is not None:
        data = data[:max_samples]
    texts = [build_training_example(ex["question"], ex["sql"]) for ex in data]
    return Dataset.from_dict({"text": texts})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=str, default=None)
    parser.add_argument("--r", type=int, default=None, help="LoRA rank")
    parser.add_argument("--lr", type=float, default=None)
    parser.add_argument("--epochs", type=int, default=None)
    parser.add_argument("--max-samples", type=int, default=None)
    parser.add_argument("--output", type=str, default=None)
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args()

    cfg = TrainConfig()
    if args.model:
        cfg.model_name = args.model
    if args.r is not None:
        cfg.lora_r = args.r
        cfg.lora_alpha = args.r * 2
    if args.lr is not None:
        cfg.learning_rate = args.lr
    if args.epochs is not None:
        cfg.num_epochs = args.epochs
    if args.max_samples is not None:
        cfg.max_train_samples = args.max_samples
    if args.output:
        cfg.output_dir = args.output
    if args.seed is not None:
        cfg.seed = args.seed

    print("=" * 60)
    print("LoRA Text-to-SQL Training (CPU-friendly)")
    print(f"Model          : {cfg.model_name}")
    print(f"LoRA rank      : {cfg.lora_r}")
    print(f"Learning rate  : {cfg.learning_rate}")
    print(f"Max samples    : {cfg.max_train_samples or 'all'}")
    print(f"Output         : {cfg.output_dir}")
    print("=" * 60)

    # Tokenizer
    tokenizer = AutoTokenizer.from_pretrained(cfg.model_name, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    # Model – pure CPU, float32 for stability on older CPUs
    print("Loading base model on CPU (this can take a minute)...")
    model = AutoModelForCausalLM.from_pretrained(
        cfg.model_name,
        torch_dtype=torch.float32,
        device_map="cpu",
        trust_remote_code=True,
        low_cpu_mem_usage=True,
    )
    model.config.use_cache = False

    # LoRA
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

    # Data
    train_ds = load_data(cfg.train_file, cfg.max_train_samples)
    print(f"Training examples: {len(train_ds)}")

    # TrainingArguments – conservative for CPU
    training_args = TrainingArguments(
        output_dir=cfg.output_dir,
        num_train_epochs=cfg.num_epochs,
        per_device_train_batch_size=cfg.per_device_train_batch_size,
        gradient_accumulation_steps=cfg.gradient_accumulation_steps,
        learning_rate=cfg.learning_rate,
        weight_decay=cfg.weight_decay,
        warmup_ratio=cfg.warmup_ratio,
        logging_steps=cfg.logging_steps,
        save_steps=cfg.save_steps,
        save_total_limit=2,
        fp16=False,                    # CPU
        bf16=False,
        optim="adamw_torch",
        lr_scheduler_type="cosine",
        report_to=cfg.report_to,
        seed=cfg.seed,
        remove_unused_columns=False,
        dataloader_num_workers=0,      # safer on laptop
        max_grad_norm=1.0,
    )

    # Simple collator – we already formatted full text
    data_collator = DataCollatorForLanguageModeling(tokenizer=tokenizer, mlm=False)

    # TRL API changed across versions; try newer kwarg first.
    trainer_kwargs = dict(
        model=model,
        args=training_args,
        train_dataset=train_ds,
        data_collator=data_collator,
    )
    try:
        trainer = SFTTrainer(**trainer_kwargs, processing_class=tokenizer)
    except TypeError:
        trainer = SFTTrainer(**trainer_kwargs, tokenizer=tokenizer)

    print("Starting training... (expect several hours on CPU)")
    trainer.train()
    trainer.save_model(cfg.output_dir)
    tokenizer.save_pretrained(cfg.output_dir)
    print(f"Adapter saved to {cfg.output_dir}")


if __name__ == "__main__":
    main()