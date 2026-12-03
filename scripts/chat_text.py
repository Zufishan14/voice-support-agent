"""Type to the agent and see its tool calls. Uses no speech credits.

Run: uv run python -m scripts.chat_text
"""

import asyncio
import os
import uuid
from pathlib import Path

from dotenv import load_dotenv
from livekit.agents import AgentSession

from voice_agent.config import load_settings
from voice_agent.db import PostgresRepository
from voice_agent.knowledge import load_knowledge_base
from voice_agent.providers import build_llm
from voice_agent.support_agent import SupportAgent
from voice_agent.tickets import TicketService

load_dotenv(Path(__file__).parent.parent / ".env")


async def main() -> None:
    settings = load_settings(os.environ)
    repo = PostgresRepository(settings.database_url)
    async with AgentSession(llm=build_llm(settings)) as session:
        kb = load_knowledge_base(Path(__file__).parent.parent)
        tickets = TicketService(repo, f"text-{uuid.uuid4().hex}")
        await session.start(SupportAgent(tickets, kb, settings.faq_min_score))
        print("Type a message. Empty line to quit.")
        while text := (await asyncio.to_thread(input, "You: ")).strip():
            result = await session.run(user_input=text)
            for event in result.events:
                if event.type == "function_call":
                    print(f"  [tool] {event.item.name} {event.item.arguments}")
                elif event.type == "function_call_output":
                    print(f"  [result] {event.item.output}")
                elif event.type == "message":
                    print(f"Agent: {event.item.text_content}")
    await repo.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print()
