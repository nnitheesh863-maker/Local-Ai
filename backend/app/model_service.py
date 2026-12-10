from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from threading import Lock, Thread
import time
from typing import Any

# Disable optional hub kernels that are unsupported on Windows / restricted environments
os.environ["USE_HUB_KERNELS"] = "NO"

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

from .config import settings

logger = logging.getLogger(__name__)


class QuantizedModelService:
    """Manages loading and inference for the quantized Qwen2.5 Instruct model."""

    def __init__(self) -> None:
        self._load_lock = Lock()
        self._infer_lock = Lock()
        self.tokenizer = None
        self.model = None
        self.status: str = "uninitialized"  # uninitialized | loading | ready | error
        self.error_message: str | None = None
        self.model_source: str = settings.model_id
        self.quantization_mode: str = "pending"
        self.device: str = "cuda" if torch.cuda.is_available() else "cpu"

    def start_background_load(self) -> None:
        if self.status in {"loading", "ready"}:
            return
        thread = Thread(target=self.load_model, daemon=True)
        thread.start()

    def _resolve_model_source(self, has_cuda: bool) -> tuple[str, bool]:
        """Return (model_path_or_id, is_prequantized_bnb)."""
        quant_dir = Path(settings.quantized_model_dir)
        quant_cfg = quant_dir / "config.json"
        if quant_cfg.exists():
            try:
                cfg_data = json.loads(quant_cfg.read_text(encoding="utf-8"))
                has_bnb = "quantization_config" in cfg_data
            except OSError:
                has_bnb = False
            if not has_bnb or has_cuda:
                return str(quant_dir), has_bnb
            logger.warning(
                "Skipping CUDA-quantized folder '%s' on CPU host; falling back to base/CPU quantization.",
                quant_dir,
            )

        dl_dir = Path(settings.downloaded_model_dir)
        if (dl_dir / "config.json").exists():
            return str(dl_dir), False

        return settings.model_id, False

    def load_model(self) -> None:
        with self._load_lock:
            if self.status == "ready" and self.model is not None and self.tokenizer is not None:
                return

            self.status = "loading"
            self.error_message = None
            has_cuda = torch.cuda.is_available()
            self.device = "cuda" if has_cuda else "cpu"
            source, is_prequantized_bnb = self._resolve_model_source(has_cuda)
            self.model_source = source

            try:
                logger.info("Loading tokenizer from '%s'...", source)
                tokenizer = AutoTokenizer.from_pretrained(source)
                if tokenizer.pad_token_id is None and tokenizer.eos_token_id is not None:
                    tokenizer.pad_token_id = tokenizer.eos_token_id

                if has_cuda and is_prequantized_bnb:
                    logger.info("Loading pre-quantized 4-bit model from '%s' on CUDA...", source)
                    model = AutoModelForCausalLM.from_pretrained(source, device_map="auto")
                    self.quantization_mode = "4-bit NF4 (pre-quantized bitsandbytes)"
                elif has_cuda and settings.use_4bit_quantization:
                    logger.info("Loading and 4-bit quantizing '%s' on CUDA...", source)
                    bnb_config = BitsAndBytesConfig(
                        load_in_4bit=True,
                        bnb_4bit_compute_dtype=torch.float16,
                        bnb_4bit_quant_type="nf4",
                        bnb_4bit_use_double_quant=True,
                    )
                    model = AutoModelForCausalLM.from_pretrained(
                        source,
                        quantization_config=bnb_config,
                        device_map="auto",
                    )
                    self.quantization_mode = "4-bit NF4 (bitsandbytes CUDA)"
                else:
                    logger.info("Loading '%s' on CPU...", source)
                    model = AutoModelForCausalLM.from_pretrained(
                        source,
                        torch_dtype=torch.float32,
                        low_cpu_mem_usage=True,
                    )
                    if settings.enable_cpu_int8_quantization:
                        try:
                            logger.info("Applying dynamic INT8 quantization on CPU Linear layers...")
                            model = torch.ao.quantization.quantize_dynamic(
                                model,
                                {torch.nn.Linear},
                                dtype=torch.qint8,
                            )
                            self.quantization_mode = "INT8 Dynamic (CPU)"
                        except Exception as quant_exc:
                            logger.warning(
                                "CPU INT8 quantization unavailable (%s); using FP32 CPU.", quant_exc
                            )
                            self.quantization_mode = "FP32 (CPU fallback)"
                    else:
                        self.quantization_mode = "FP32 (CPU)"

                model.eval()
                self.tokenizer = tokenizer
                self.model = model
                self.status = "ready"
                logger.info(
                    "Model ready (%s | %s | device=%s).",
                    source,
                    self.quantization_mode,
                    self.device,
                )
            except Exception as exc:
                self.status = "error"
                self.error_message = str(exc)
                logger.exception("Failed to load quantized model: %s", exc)

    def ensure_ready(self) -> None:
        if self.status != "ready" or self.model is None or self.tokenizer is None:
            self.load_model()
        if self.status != "ready" or self.model is None or self.tokenizer is None:
            raise RuntimeError(self.error_message or "Model failed to initialize.")

    def generate_reply(
        self,
        history_messages: list[dict[str, str]],
        user_message: str,
        system_prompt: str,
        max_new_tokens: int = 256,
        temperature: float = 0.7,
    ) -> tuple[str, dict[str, Any]]:
        self.ensure_ready()

        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for item in history_messages:
            if item.get("role") in {"user", "assistant"} and item.get("content"):
                messages.append({"role": item["role"], "content": item["content"]})
        messages.append({"role": "user", "content": user_message})

        start = time.perf_counter()
        with self._infer_lock:
            assert self.tokenizer is not None and self.model is not None
            prompt_text = self.tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
            )
            inputs = self.tokenizer(prompt_text, return_tensors="pt")
            target_device = next(self.model.parameters()).device
            inputs = {key: val.to(target_device) for key, val in inputs.items()}

            gen_kwargs: dict[str, Any] = {
                "max_new_tokens": max_new_tokens,
                "pad_token_id": self.tokenizer.pad_token_id,
                "eos_token_id": self.tokenizer.eos_token_id,
            }
            if temperature <= 0.05:
                gen_kwargs["do_sample"] = False
            else:
                gen_kwargs["do_sample"] = True
                gen_kwargs["temperature"] = temperature
                gen_kwargs["top_p"] = 0.9

            with torch.inference_mode():
                output_ids = self.model.generate(**inputs, **gen_kwargs)

            prompt_len = inputs["input_ids"].shape[-1]
            generated_ids = output_ids[0][prompt_len:]
            reply = self.tokenizer.decode(generated_ids, skip_special_tokens=True).strip()

        latency_ms = int((time.perf_counter() - start) * 1000)
        meta = {
            "quantization": self.quantization_mode,
            "latency_ms": latency_ms,
            "tokens_generated": int(generated_ids.shape[-1]),
        }
        return reply, meta


model_service = QuantizedModelService()
