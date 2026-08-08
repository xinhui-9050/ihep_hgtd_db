from __future__ import annotations

import os
from dataclasses import dataclass

from ollama import Client


DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL = "qwen3:4b-instruct"
DEFAULT_NUM_CTX = 4096
DEFAULT_NUM_PREDICT = 256
DEFAULT_KEEP_ALIVE = "5m"
DEFAULT_TIMEOUT_SECONDS = 120.0


@dataclass(frozen=True)
class OllamaConfig:
    host: str = DEFAULT_OLLAMA_HOST
    model: str = DEFAULT_OLLAMA_MODEL
    num_ctx: int = DEFAULT_NUM_CTX
    num_predict: int = DEFAULT_NUM_PREDICT
    keep_alive: str = DEFAULT_KEEP_ALIVE
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS


def _positive_integer_from_environment(name: str, default: int) -> int:
    raw_value = os.getenv(name)

    if raw_value is None:
        return default

    try:
        value = int(raw_value)
    except ValueError as error:
        raise ValueError(f"{name} must be an integer") from error

    if value < 1:
        raise ValueError(f"{name} must be greater than zero")

    return value


def load_ollama_config() -> OllamaConfig:
    return OllamaConfig(
        host=os.getenv("OLLAMA_HOST", DEFAULT_OLLAMA_HOST),
        model=os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL),
        num_ctx=_positive_integer_from_environment(
            "OLLAMA_NUM_CTX",
            DEFAULT_NUM_CTX,
        ),
        num_predict=_positive_integer_from_environment(
            "OLLAMA_NUM_PREDICT",
            DEFAULT_NUM_PREDICT,
        ),
        keep_alive=os.getenv(
            "OLLAMA_KEEP_ALIVE",
            DEFAULT_KEEP_ALIVE,
        ),
    )


def create_ollama_client(config: OllamaConfig | None = None) -> Client:
    resolved_config = config or load_ollama_config()
    return Client(
        host=resolved_config.host,
        trust_env=False,
        timeout=resolved_config.timeout_seconds,
    )
