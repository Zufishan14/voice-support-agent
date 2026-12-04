"""The only module that knows which vendors we use.

Each factory returns LiveKit's own STT/LLM/TTS interface, so the rest of the
code never imports a vendor. To add a provider: write a builder, register it
here, and extend the Literal and REQUIRED_KEYS in config.py.
"""

import os
from collections.abc import Callable

from livekit.agents import llm, stt, tts
from livekit.plugins import deepgram, google, openai, sarvam

from voice_agent.config import Settings


def _deepgram_stt(s: Settings) -> stt.STT:
    # "multi" lets one stream carry both English and Hindi.
    return deepgram.STT(model=s.stt_model, language="multi")


def _gemini_llm(s: Settings) -> llm.LLM:
    # Minimal thinking: in voice, time to first token matters most.
    return google.LLM(model=s.llm_model, thinking_config={"thinking_level": "minimal"})


def _groq_llm(s: Settings) -> llm.LLM:
    # Groq speaks the OpenAI API, so the OpenAI plugin works with another URL.
    # Low temperature: we want predictable tool use, not variety.
    options: dict[str, object] = {"temperature": 0.2, "parallel_tool_calls": False}
    if s.llm_model.startswith("openai/gpt-oss"):
        options["reasoning_effort"] = "low"
    return openai.LLM(
        model=s.llm_model,
        base_url="https://api.groq.com/openai/v1",
        api_key=os.environ["GROQ_API_KEY"],
        **options,
    )


def _sarvam_tts(s: Settings) -> tts.TTS:
    return sarvam.TTS(
        model=s.tts_model,
        speaker=s.tts_speaker,
        target_language_code=s.tts_language,
    )


STT_BUILDERS: dict[str, Callable[[Settings], stt.STT]] = {"deepgram": _deepgram_stt}
LLM_BUILDERS: dict[str, Callable[[Settings], llm.LLM]] = {
    "gemini": _gemini_llm,
    "groq": _groq_llm,
}
TTS_BUILDERS: dict[str, Callable[[Settings], tts.TTS]] = {"sarvam": _sarvam_tts}


def build_stt(s: Settings) -> stt.STT:
    return STT_BUILDERS[s.stt_provider](s)


def build_llm(s: Settings) -> llm.LLM:
    return LLM_BUILDERS[s.llm_provider](s)


def build_tts(s: Settings) -> tts.TTS:
    return TTS_BUILDERS[s.tts_provider](s)


def set_speech_language(voice: object, code: str) -> None:
    """Change the speaking language mid-call, for providers that support it."""
    if isinstance(voice, sarvam.TTS):
        voice.update_options(target_language_code=code)
