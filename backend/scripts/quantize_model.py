import os
from pathlib import Path

os.environ["USE_HUB_KERNELS"] = "NO"

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig


PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODEL_FOLDER = PROJECT_ROOT / "downloaded_model"
QUANTIZED_FOLDER = PROJECT_ROOT / "quantized_model"


def main() -> None:
    source = str(MODEL_FOLDER) if (MODEL_FOLDER / "config.json").exists() else "Qwen/Qwen2.5-0.5B-Instruct"
    tokenizer = AutoTokenizer.from_pretrained(source)

    if torch.cuda.is_available():
        print(f"Quantizing '{source}' to 4-bit NF4 on CUDA...")
        config = BitsAndBytesConfig(load_in_4bit=True)
        model = AutoModelForCausalLM.from_pretrained(source, quantization_config=config, device_map="auto")
        QUANTIZED_FOLDER.mkdir(parents=True, exist_ok=True)
        model.save_pretrained(str(QUANTIZED_FOLDER))
        tokenizer.save_pretrained(str(QUANTIZED_FOLDER))
        print(f"Saved 4-bit quantized model to {QUANTIZED_FOLDER}")
    else:
        print("CUDA not detected. Saving base weights and applying CPU INT8 dynamic quantization at runtime.")
        model = AutoModelForCausalLM.from_pretrained(source, torch_dtype=torch.float32)
        QUANTIZED_FOLDER.mkdir(parents=True, exist_ok=True)
        model.save_pretrained(str(QUANTIZED_FOLDER))
        tokenizer.save_pretrained(str(QUANTIZED_FOLDER))
        print(f"Saved model bundle to {QUANTIZED_FOLDER} (runtime applies dynamic INT8 on CPU).")


if __name__ == "__main__":
    main()
