from __future__ import annotations

import gc
import json
import logging
import os
from pathlib import Path
import sys
from threading import Lock, Thread
import time
from typing import Any

# Matches quantize.py: turn off optional hub kernels unsupported on Windows / restricted hosts
os.environ["USE_HUB_KERNELS"] = "NO"
# Prevent Windows access violation in transformers ThreadPoolExecutor materialization on Python 3.15
os.environ.setdefault("HF_DEACTIVATE_ASYNC_LOAD", "1")

import torch
from huggingface_hub import snapshot_download
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, pipeline

from .config import settings

logger = logging.getLogger(__name__)


class QuantizedModelService:
    """
    Model pipeline aligned directly with the root scripts:
      1. model.py     -> snapshot_download(repo_id=..., local_dir=downloaded_model)
      2. quantize.py  -> BitsAndBytesConfig(load_in_4bit=True) saved to quantized_model (on CUDA)
                         with CPU INT8 dynamic quantization fallback for Render CPU hosts
      3. run_model.py -> transformers.pipeline("text-generation", ...) chat inference
    """

    def __init__(self) -> None:
        self._load_lock = Lock()
        self._infer_lock = Lock()
        self.chat_pipeline = None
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

    @staticmethod
    def _has_model_files(folder: Path) -> bool:
        return (folder / "config.json").exists()

    @staticmethod
    def _is_bnb_quantized_dir(folder: Path) -> bool:
        cfg_path = folder / "config.json"
        if not cfg_path.exists():
            return False
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            return "quantization_config" in cfg
        except OSError:
            return False

    def _ensure_downloaded_model(self) -> Path | None:
        """Mirror model.py: download Qwen2.5-0.5B-Instruct into downloaded_model/ if missing."""
        dl_dir = Path(settings.downloaded_model_dir)
        if self._has_model_files(dl_dir):
            return dl_dir

        if not settings.auto_download_model:
            return None

        logger.info("Downloading %s into %s (model.py flow)...", settings.model_id, dl_dir)
        dl_dir.mkdir(parents=True, exist_ok=True)
        snapshot_download(repo_id=settings.model_id, local_dir=str(dl_dir))
        logger.info("Done. Model saved in: %s", dl_dir)
        return dl_dir

    def _ensure_cuda_4bit_quantized_dir(self, base_source: str) -> Path:
        """Mirror quantize.py: quantize to 4-bit and save to quantized_model/."""
        quant_dir = Path(settings.quantized_model_dir)
        if self._has_model_files(quant_dir) and self._is_bnb_quantized_dir(quant_dir):
            return quant_dir

        logger.info("Loading and quantizing model to 4-bit from '%s' (quantize.py flow)...", base_source)
        bnb_config = BitsAndBytesConfig(load_in_4bit=True)
        tokenizer = AutoTokenizer.from_pretrained(base_source)
        model = AutoModelForCausalLM.from_pretrained(
            base_source,
            quantization_config=bnb_config,
            device_map="auto",
        )
        quant_dir.mkdir(parents=True, exist_ok=True)
        logger.info("Saving quantized model to %s...", quant_dir)
        model.save_pretrained(str(quant_dir))
        tokenizer.save_pretrained(str(quant_dir))
        return quant_dir

    @staticmethod
    def _get_linux_memory_limit_mb() -> int | None:
        """Detect Linux container cgroup or host RAM in MB (returns None on non-Linux)."""
        if not sys.platform.startswith("linux"):
            return None

        candidates: list[int] = []
        for cgroup_path in (
            "/sys/fs/cgroup/memory.max",
            "/sys/fs/cgroup/memory/memory.limit_in_bytes",
        ):
            try:
                raw = Path(cgroup_path).read_text(encoding="utf-8").strip()
                if raw.isdigit():
                    val_mb = int(raw) // (1024 * 1024)
                    if 0 < val_mb < 1_000_000:
                        candidates.append(val_mb)
            except OSError:
                pass

        try:
            for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    candidates.append(kb // 1024)
                    break
        except (OSError, ValueError, IndexError):
            pass

        return min(candidates) if candidates else None

    def load_model(self) -> None:
        with self._load_lock:
            if self.status == "ready" and self.chat_pipeline is not None:
                return

            self.status = "loading"
            self.error_message = None
            has_cuda = torch.cuda.is_available()
            self.device = "cuda" if has_cuda else "cpu"

            # Prevent Render 512 MB Free/Starter OOM crash (502 Bad Gateway)
            if not has_cuda:
                mem_mb = self._get_linux_memory_limit_mb()
                if mem_mb is not None and mem_mb < 1200:
                    self.status = "low_memory"
                    self.quantization_mode = "disabled (low RAM)"
                    self.error_message = (
                        f"Container RAM ({mem_mb} MB) is too low to load {settings.model_id} in PyTorch "
                        "(requires >= 1500 MB). Upgrade Render to Standard (2 GB+ RAM) or run locally."
                    )
                    logger.warning(self.error_message)
                    return

            try:
                quant_dir = Path(settings.quantized_model_dir)

                # Step 1: On CUDA, follow quantize.py (4-bit BitsAndBytes saved to quantized_model/)
                if has_cuda and settings.use_4bit_quantization:
                    if not (self._has_model_files(quant_dir) and self._is_bnb_quantized_dir(quant_dir)):
                        dl_dir = self._ensure_downloaded_model()
                        base_source = str(dl_dir) if dl_dir is not None else settings.model_id
                        quant_dir = self._ensure_cuda_4bit_quantized_dir(base_source)

                    self.model_source = str(quant_dir)
                    logger.info("Loading 4-bit quantized pipeline from '%s'...", quant_dir)
                    self.chat_pipeline = pipeline("text-generation", model=str(quant_dir))
                    self.tokenizer = self.chat_pipeline.tokenizer
                    self.model = self.chat_pipeline.model
                    self.quantization_mode = "4-bit (bitsandbytes)"
                else:
                    # Step 2: On CPU (e.g., Render), follow model.py + run_model.py with dynamic INT8 quantization
                    dl_dir = self._ensure_downloaded_model()
                    if dl_dir is not None:
                        source = str(dl_dir)
                    elif self._has_model_files(quant_dir) and not self._is_bnb_quantized_dir(quant_dir):
                        source = str(quant_dir)
                    else:
                        source = settings.model_id

                    self.model_source = source
                    logger.info("Loading model from '%s' on CPU...", source)
                    tokenizer = AutoTokenizer.from_pretrained(source)
                    if tokenizer.pad_token_id is None and tokenizer.eos_token_id is not None:
                        tokenizer.pad_token_id = tokenizer.eos_token_id

                    model = AutoModelForCausalLM.from_pretrained(
                        source,
                        dtype=torch.float32,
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
                            gc.collect()
                            self.quantization_mode = "INT8 Dynamic (CPU)"
                        except Exception as quant_exc:
                            logger.warning(
                                "CPU INT8 quantization unavailable (%s); using FP32 CPU.", quant_exc
                            )
                            self.quantization_mode = "FP32 (CPU)"
                    else:
                        self.quantization_mode = "FP32 (CPU)"

                    model.eval()
                    self.tokenizer = tokenizer
                    self.model = model
                    self.chat_pipeline = pipeline(
                        "text-generation",
                        model=model,
                        tokenizer=tokenizer,
                    )

                self.status = "ready"
                logger.info(
                    "Pipeline ready (%s | %s | device=%s).",
                    self.model_source,
                    self.quantization_mode,
                    self.device,
                )
            except Exception as exc:
                self.status = "error"
                self.error_message = str(exc)
                logger.exception("Failed to initialize model pipeline: %s", exc)

    def ensure_ready(self) -> None:
        if self.status != "ready" or self.chat_pipeline is None:
            self.load_model()
        if self.status != "ready" or self.chat_pipeline is None:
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

        # Matches run_model.py / quantize.py chat message schema, extended with MongoDB history
        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for item in history_messages:
            if item.get("role") in {"user", "assistant"} and item.get("content"):
                messages.append({"role": item["role"], "content": item["content"]})
        messages.append({"role": "user", "content": user_message})

        start = time.perf_counter()
        with self._infer_lock:
            assert self.chat_pipeline is not None and self.tokenizer is not None
            gen_kwargs: dict[str, Any] = {
                "max_new_tokens": max_new_tokens,
            }
            if temperature <= 0.05:
                gen_kwargs["do_sample"] = False
            else:
                gen_kwargs["do_sample"] = True
                gen_kwargs["temperature"] = temperature
                gen_kwargs["top_p"] = 0.9

            with torch.inference_mode():
                result = self.chat_pipeline(messages, **gen_kwargs)

            generated = result[0]["generated_text"]
            if isinstance(generated, list) and generated:
                reply = str(generated[-1].get("content", "")).strip()
            else:
                reply = str(generated).strip()

            tokens_generated = len(self.tokenizer.encode(reply, add_special_tokens=False))

        latency_ms = int((time.perf_counter() - start) * 1000)
        meta = {
            "quantization": self.quantization_mode,
            "latency_ms": latency_ms,
            "tokens_generated": tokens_generated,
        }
        return reply, meta


model_service = QuantizedModelService()
