"""Typed settings read from environment variables."""

from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, ValidationError

REQUIRED_KEYS: dict[str, str] = {
    "deepgram": "DEEPGRAM_API_KEY",
    "gemini": "GOOGLE_API_KEY",
    "groq": "GROQ_API_KEY",
    "sarvam": "SARVAM_API_KEY",
}


DEFAULT_LLM_MODELS: dict[str, str] = {
    "gemini": "gemini-3.5-flash-lite",
    "groq": "openai/gpt-oss-120b",
}


class ConfigError(RuntimeError):
    """Raised when the environment is missing or has invalid settings."""


class Settings(BaseModel):
    stt_provider: Literal["deepgram"] = "deepgram"
    llm_provider: Literal["gemini", "groq"] = "groq"
    tts_provider: Literal["sarvam"] = "sarvam"
    stt_model: str = "nova-3"
    llm_model: str = "openai/gpt-oss-120b"
    tts_model: str = "bulbul:v3"
    tts_speaker: str = "priya"
    # Cosine similarity below this counts as "no FAQ". Tune with check_retrieval.
    faq_min_score: float = 0.3
    tts_language: str = "en-IN"
    database_url: str = "postgresql://support:support@localhost:5433/support"


def load_settings(env: Mapping[str, str]) -> Settings:
    """Build Settings and check that the chosen providers have API keys."""
    values = {
        name: env[name.upper()].strip()
        for name in Settings.model_fields
        if env.get(name.upper(), "").strip()
    }
    try:
        settings = Settings(**values)
    except ValidationError as exc:
        raise ConfigError(f"Invalid setting: {exc}") from exc

    if "llm_model" not in values:
        settings.llm_model = DEFAULT_LLM_MODELS[settings.llm_provider]

    chosen = (settings.stt_provider, settings.llm_provider, settings.tts_provider)
    missing = sorted(
        {REQUIRED_KEYS[p] for p in chosen if not env.get(REQUIRED_KEYS[p], "").strip()}
    )
    if missing:
        raise ConfigError(f"Missing in .env: {', '.join(missing)}")
    return settings
