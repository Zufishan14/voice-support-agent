import pytest

from voice_agent.config import ConfigError, load_settings

KEYS = {"DEEPGRAM_API_KEY": "a", "GROQ_API_KEY": "b", "SARVAM_API_KEY": "c"}


def test_defaults_and_override() -> None:
    settings = load_settings({**KEYS, "TTS_SPEAKER": "shubh", "LLM_MODEL": ""})
    assert settings.tts_speaker == "shubh"
    assert settings.llm_model == "openai/gpt-oss-120b"


def test_missing_keys_are_named() -> None:
    with pytest.raises(ConfigError, match="GROQ_API_KEY, SARVAM_API_KEY"):
        load_settings({"DEEPGRAM_API_KEY": "a"})


def test_unknown_provider_is_rejected() -> None:
    with pytest.raises(ConfigError, match="Invalid setting"):
        load_settings({**KEYS, "STT_PROVIDER": "nope"})


def test_gemini_gets_its_own_default_model_and_key() -> None:
    env = {**KEYS, "LLM_PROVIDER": "gemini"}
    with pytest.raises(ConfigError, match="GOOGLE_API_KEY"):
        load_settings(env)
    settings = load_settings({**env, "GOOGLE_API_KEY": "d"})
    assert settings.llm_model == "gemini-3.5-flash-lite"
