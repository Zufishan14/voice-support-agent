"""Phase 1: the minimal voice loop. Run with: uv run agent.py console"""

import os
from pathlib import Path

from dotenv import load_dotenv
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    ConversationItemAddedEvent,
    JobContext,
    cli,
)
from livekit.agents.llm import ChatMessage
from livekit.plugins import silero

from voice_agent.config import load_settings
from voice_agent.latency import LatencyTracker
from voice_agent.providers import build_llm, build_stt, build_tts

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")

INSTRUCTIONS = """\
You are a voice support assistant for a ticketing system.
Your words are spoken aloud: reply in one or two short sentences, with no
markdown, lists or emoji. For now you can only chat. You cannot create or look
up tickets yet, so say that plainly and never make up a ticket ID or status.
Reply in English.
"""

server = AgentServer()


@server.rtc_session()
async def entrypoint(ctx: JobContext) -> None:
    settings = load_settings(os.environ)
    session = AgentSession(
        stt=build_stt(settings),
        llm=build_llm(settings),
        tts=build_tts(settings),
        vad=silero.VAD.load(),
        turn_handling={"turn_detection": "vad"},
    )
    tracker = LatencyTracker(ROOT / "logs" / "latency.jsonl")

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

    async def print_summary() -> None:
        print(tracker.summary())

    ctx.add_shutdown_callback(print_summary)

    await session.start(agent=Agent(instructions=INSTRUCTIONS), room=ctx.room)
    # A fixed greeting costs no LLM request.
    await session.say("Hi, this is support. How can I help?")


if __name__ == "__main__":
    cli.run_app(server)
