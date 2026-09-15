from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Env-driven configuration. Prefix every variable with MODEL_API_."""

    model_config = SettingsConfigDict(
        env_prefix="MODEL_API_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Public URL used to build audio download links.
    base_url: str = "http://localhost:8000"
    # Directory where generated audio files are stored and served from /files.
    output_dir: Path = Path("outputs")
    # Which service routers to mount. Comma-separated list.
    services: list[str] = [
        "asr",
        "align",
        "tts",
        "stretch",
        "sep",
        "vad",
        "diar",
        "llm",
    ]

    # Model checkpoints.
    asr_model: str = "Qwen/Qwen3-ASR-1.7B-hf"
    align_model: str = "Qwen/Qwen3-ForcedAligner-0.6B-hf"
    tts_model: str = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
    # Alternative TTS for target languages Qwen3-TTS doesn't cover (~10 langs).
    # VoxCPM2 does ~30 languages (incl. Burmese/Thai) at 48 kHz. Selected per
    # request via the /tts `model` field ("voxcpm2").
    voxcpm_model: str = "openbmb/VoxCPM2"

    # Execution settings.
    device: str = "cuda"
    dtype: str = "float16"  # V100 has no bfloat16.
    max_new_tokens: int = 2048

    # Idle unloading: 0 or negative disables. Seconds without traffic before a
    # model is removed from GPU memory.
    idle_timeout_seconds: float = 300.0

    # Optional LLM proxy.
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_api_key: str = ""

    # Optional shared API key for all local endpoints.
    api_key: str = ""
    # CORS origins, comma-separated.
    cors_origins: str = "*"


settings = Settings()
settings.output_dir.mkdir(parents=True, exist_ok=True)
