"""Default configuration – tuned for CPU training on a ThinkPad X390 Yoga."""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class TrainConfig:
    # Model – keep small for CPU
    model_name: str = "Qwen/Qwen2.5-0.5B-Instruct"  # 0.5B is realistic on 8-16 GB RAM
    # Alternatives: "Qwen/Qwen2.5-1.5B-Instruct" (slower), "meta-llama/Llama-3.2-1B-Instruct"

    # LoRA
    lora_r: int = 8
    lora_alpha: int = 16
    lora_dropout: float = 0.05
    target_modules: List[str] = field(
        default_factory=lambda: ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]
    )

    # Training
    learning_rate: float = 2e-4
    num_epochs: int = 3
    per_device_train_batch_size: int = 1          # mandatory on CPU
    gradient_accumulation_steps: int = 8
    max_seq_length: int = 384
    warmup_ratio: float = 0.05
    weight_decay: float = 0.01
    logging_steps: int = 10
    save_steps: int = 50
    seed: int = 42

    # Data
    train_file: str = "data/raw/train.json"
    max_train_samples: Optional[int] = None      # None = use all; set for ablations

    # Output
    output_dir: str = "adapters/default"
    report_to: str = "none"                      # no wandb needed


# Sensible ablation grid for the experiment runner
ABLATION_GRID = {
    "rank": [4, 8, 16],
    "lr": [1e-4, 2e-4, 5e-4],
    "data_size": [100, 250, 400],
}