"""Time the LLM's first token alone, without audio.

Run: uv run python -m scripts.bench_llm [provider:model ...]
Each target uses 5 requests of that provider's free daily quota.
"""

import asyncio
import os
import statistics
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from livekit.agents.llm import ChatContext

from voice_agent.config import load_settings
from voice_agent.providers import build_llm

load_dotenv(Path(__file__).parent.parent / ".env")

DEFAULT_TARGETS = ["groq:openai/gpt-oss-120b", "groq:openai/gpt-oss-20b"]
RUNS = 5


async def first_token_seconds(target: str) -> float:
    provider, model = target.split(":", 1)
    env = {**os.environ, "LLM_PROVIDER": provider, "LLM_MODEL": model}
    settings = load_settings(env)
    chat = ChatContext.empty()
    chat.add_message(role="system", content="Reply in one short sentence.")
    chat.add_message(role="user", content="What is your name?")
    start = time.perf_counter()
    first: float | None = None
    async with build_llm(settings).chat(chat_ctx=chat) as stream:
        async for chunk in stream:
            if first is None and chunk.delta and chunk.delta.content:
                first = time.perf_counter() - start
    if first is None:
        raise RuntimeError("the model returned no text")
    return first


async def main() -> None:
    for model in sys.argv[1:] or DEFAULT_TARGETS:
        times: list[float] = []
        for run in range(1, RUNS + 1):
            try:
                times.append(await first_token_seconds(model))
                print(f"{model} run {run}: {times[-1] * 1000:.0f}ms")
            except Exception as exc:  # report and continue: this is a diagnostic
                print(f"{model} run {run}: FAILED {exc}")
            await asyncio.sleep(5)  # stay under the per-minute limit
        if times:
            print(
                f"{model}: median {statistics.median(times) * 1000:.0f}ms, "
                f"worst {max(times) * 1000:.0f}ms over {len(times)} runs\n"
            )


if __name__ == "__main__":
    asyncio.run(main())
