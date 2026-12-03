"""Voice agent entrypoint. Run with: uv run agent.py console"""

import asyncio
import logging
import os
import uuid
from pathlib import Path

from dotenv import load_dotenv
from livekit.agents import (
    AgentServer,
    AgentSession,
    ConversationItemAddedEvent,
    JobContext,
    cli,
)
from livekit.agents.llm import ChatMessage
from livekit.plugins import silero

from voice_agent.config import load_settings
from voice_agent.db import PostgresRepository
from voice_agent.latency import LatencyTracker
from voice_agent.providers import build_llm, build_stt, build_tts
from voice_agent.support_agent import SupportAgent
from voice_agent.tickets import TicketService

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")
logger = logging.getLogger("voice_agent")

server = AgentServer()


@server.rtc_session()
async def entrypoint(ctx: JobContext) -> None:
    settings = load_settings(os.environ)
    session_id = uuid.uuid4().hex
    repo = PostgresRepository(settings.database_url)
    session = AgentSession(
        stt=build_stt(settings),
        llm=build_llm(settings),
        tts=build_tts(settings),
        vad=silero.VAD.load(),
        turn_handling={"turn_detection": "vad"},
    )
    tracker = LatencyTracker(ROOT / "logs" / "latency.jsonl")
    saving: set[asyncio.Task[None]] = set()

    async def save(role: str, text: str) -> None:
        try:
            await repo.add_transcript(session_id, role, text)
        except Exception:
            logger.warning("could not save transcript", exc_info=True)

    @session.on("conversation_item_added")
    def on_item(event: ConversationItemAddedEvent) -> None:
        item = event.item
        if not isinstance(item, ChatMessage):
            return
        speaker = "You" if item.role == "user" else "Agent"
        print(f"{speaker}: {item.text_content}")
        turn = tracker.add(item.role, item.metrics, item.interrupted)
        if turn:
            print(turn.line())
        if item.text_content:
            task = asyncio.create_task(save(item.role, item.text_content))
            saving.add(task)
            task.add_done_callback(saving.discard)

    async def shutdown() -> None:
        print(tracker.summary())
        await asyncio.gather(*saving)
        await repo.close()

    ctx.add_shutdown_callback(shutdown)

    await session.start(
        agent=SupportAgent(TicketService(repo, session_id)), room=ctx.room
    )
    # A fixed greeting costs no LLM request.
    await session.say("Hi, this is support. How can I help?")


if __name__ == "__main__":
    cli.run_app(server)
