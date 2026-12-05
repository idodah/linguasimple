"""Configuration: secrets from the environment / .env, everything else from configs/app.yaml."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


def find_project_root(start: Path | None = None) -> Path:
    """Nearest ancestor containing configs/app.yaml (or LINGUASIMPLE_ROOT if set)."""
    if env_root := os.environ.get("LINGUASIMPLE_ROOT"):
        return Path(env_root)
    here = (start or Path.cwd()).resolve()
    for candidate in [here, *here.parents]:
        if (candidate / "configs" / "app.yaml").is_file():
            return candidate
    # Fall back to the source checkout layout: <root>/src/linguasimple/core/settings.py
    return Path(__file__).resolve().parents[3]


class Secrets(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    openai_api_key: SecretStr | None = None
    elevenlabs_api_key: SecretStr | None = None


class ModelSpec(BaseModel):
    id: str
    params: dict[str, Any] = Field(default_factory=dict)


class ModelPrice(BaseModel):
    input: float  # USD per 1M input tokens
    output: float  # USD per 1M output tokens


class LLMConfig(BaseModel):
    models: dict[str, ModelSpec]
    timeout_s: float = 120
    max_retries: int = 3
    cache_enabled: bool = True
    pricing: dict[str, ModelPrice] = Field(default_factory=dict)

    def model(self, role: str) -> ModelSpec:
        return self.models[role]


class CLTSConfig(BaseModel):
    default_strategy: str = "direct"
    max_refinements: int = 2


class ElevenLabsConfig(BaseModel):
    model_id: str
    output_format: str = "mp3_44100_128"
    voice_id: str  # one multilingual voice for Hebrew and English


class OpenAITTSConfig(BaseModel):
    model: str
    voice: str  # one voice for Hebrew and English


class TTSConfig(BaseModel):
    preferred_provider: str = "elevenlabs"
    elevenlabs: ElevenLabsConfig
    openai: OpenAITTSConfig


class PathsConfig(BaseModel):
    cache_dir: str = ".cache"
    prompts_dir: str = "configs/prompts"
    glossary: str = "configs/glossary.json"


class LocalASRModel(BaseModel):
    repo: str
    revision: str


class ASRConfig(BaseModel):
    model: str = "gpt-transcribe"
    hebrew: str = "api"  # ivrit | api
    hebrew_local: str = "ivrit"  # key in `local` used for Hebrew
    device: str = "auto"
    compute_type: str = "auto"
    beam_size: int = 1
    local: dict[str, LocalASRModel] = Field(default_factory=dict)


class NLUConfig(BaseModel):
    model_role: str = "mini"


class HebrewConfig(BaseModel):
    morphology: str = "dictabert"  # dictabert | off
    dictabert_revision: str = "7b1256fc0846e22d1af431eae299e2dcecee2778"


class AppConfig(BaseModel):
    llm: LLMConfig
    clts: CLTSConfig = Field(default_factory=CLTSConfig)
    asr: ASRConfig = Field(default_factory=ASRConfig)
    nlu: NLUConfig = Field(default_factory=NLUConfig)
    hebrew: HebrewConfig = Field(default_factory=HebrewConfig)
    tts: TTSConfig
    paths: PathsConfig = Field(default_factory=PathsConfig)
    root: Path = Field(default_factory=Path.cwd, exclude=True)

    def path(self, relative: str) -> Path:
        return (self.root / relative).resolve()


def load_config(path: Path | None = None) -> AppConfig:
    root = find_project_root()
    config_path = path or Path(os.environ.get("LINGUASIMPLE_CONFIG", root / "configs" / "app.yaml"))
    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    return AppConfig.model_validate({**data, "root": root})


@lru_cache(maxsize=1)
def load_secrets() -> Secrets:
    return Secrets(_env_file=find_project_root() / ".env")  # type: ignore[call-arg]
