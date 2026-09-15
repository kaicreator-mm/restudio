"""Application settings (env-driven). Local-first defaults — data stays on device."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RESTUDIO_", env_file=".env", extra="ignore")

    # Where projects, intermediate artifacts and the SQLite db live.
    data_dir: Path = Path("data")

    # OpenAI-compatible LLM endpoint (DeepSeek / Qwen / OpenAI / local Ollama).
    # Used by the LLM T2T node and the blog T2X output.
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_api_key: str = ""

    # CORS origin for the local UI during dev.
    ui_origin: str = "http://localhost:5173"

    # Local CosyVoice2 model directory (downloaded checkpoint). Required for the
    # local TTS backend; leave empty when using edge/remote backends.
    cosyvoice_model_dir: str = ""

    # Remote heavy-dependency adapters (when local models are not installed).
    # Each accepts an OpenAI-compatible or custom HTTP endpoint. Keys are only
    # read when a provider's params["backend"] == "remote".
    asr_api_url: str = ""
    asr_api_key: str = ""
    tts_api_url: str = ""
    tts_api_key: str = ""
    sep_api_url: str = ""
    sep_api_key: str = ""
    vad_api_url: str = ""
    vad_api_key: str = ""
    align_api_url: str = ""
    align_api_key: str = ""
    diar_api_url: str = ""
    diar_api_key: str = ""

    @property
    def db_path(self) -> Path:
        return self.data_dir / "restudio.db"

    @property
    def projects_dir(self) -> Path:
        return self.data_dir / "projects"


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
settings.projects_dir.mkdir(parents=True, exist_ok=True)
