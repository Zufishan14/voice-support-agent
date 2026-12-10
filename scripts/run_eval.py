"""Run the typed test conversations against the real LLM and score them.

Uses no speech credits and does not touch your database. Paced for the Groq free
tier, so a full run is slow.

Run: uv run python -m scripts.run_eval
     uv run python -m scripts.run_eval --only en-create
     uv run python -m scripts.run_eval --repeat 3    # same scripts, three times

The model is free to vary, so one passing run proves little. --repeat runs the
whole set again and reports which scenarios passed every time.
"""

import argparse
import asyncio
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from livekit.agents import AgentSession

from voice_agent.config import Settings, load_settings
from voice_agent.evaluation import (
    Scenario,
    ScenarioOutcome,
    TurnOutcome,
    load_scenarios,
    report,
    stability_report,
)
from voice_agent.knowledge import KnowledgeBase, load_knowledge_base
from voice_agent.providers import build_llm
from voice_agent.support_agent import SupportAgent
from voice_agent.tickets import NewTicket, Ticket, TicketService

ROOT = Path(__file__).parent.parent
load_dotenv(ROOT / ".env")


class MemoryRepository:
    """A fresh store per conversation, seeded with ticket 1001."""

    def __init__(self) -> None:
        seed = NewTicket(title="Monitor flickering", description="The monitor flickers.")
        self.tickets = {1001: self._stored(1001, seed)}
        self.created = 0

    @staticmethod
    def _stored(number: int, ticket: NewTicket) -> Ticket:
        now = datetime.now(timezone.utc)
        return Ticket(id=number, status="open", created_at=now, **ticket.model_dump())

    async def create_ticket(self, ticket: NewTicket) -> Ticket:
        number = max(self.tickets) + 1
        self.tickets[number] = self._stored(number, ticket)
        self.created += 1
        return self.tickets[number]

    async def get_ticket(self, ticket_id: int) -> Ticket | None:
        return self.tickets.get(ticket_id)

    async def add_handoff(self, session_id: str, reason: str) -> None:
        pass


async def run_once(
    scenario: Scenario, settings: Settings, kb: KnowledgeBase, pace: float
) -> ScenarioOutcome:
    repo = MemoryRepository()
    outcome = ScenarioOutcome(name=scenario.name)
    errors: list[str] = []
    async with AgentSession(llm=build_llm(settings)) as session:
        session.on("error", lambda event: errors.append(str(event.error)))
        agent = SupportAgent(TicketService(repo, scenario.name), kb, settings.faq_min_score)
        await session.start(agent)
        for turn in scenario.turns:
            before = {item.id for item in session.history.items}
            started = time.perf_counter()
            result = await session.run(user_input=turn.user)
            seconds = time.perf_counter() - started
            tools = [e.item.name for e in result.events if e.type == "function_call"]
            # History also holds replies that code spoke with session.say.
            reply = " ".join(
                item.text_content or ""
                for item in session.history.items
                if item.id not in before and item.type == "message" and item.role == "assistant"
            )
            outcome.turns.append(TurnOutcome(tools=tools, reply=reply, seconds=seconds))
            print(f"  {turn.user}\n    tools={tools} reply={reply!r}", flush=True)
            await asyncio.sleep(pace * (1 + len(tools)))
            if errors:
                raise RuntimeError(errors[0])
    outcome.tickets_created = repo.created
    return outcome


async def run_scenario(
    scenario: Scenario, settings: Settings, kb: KnowledgeBase, pace: float
) -> ScenarioOutcome:
    """Retry provider failures from the start; report them if they persist."""
    for attempt in range(1, 4):
        try:
            return await run_once(scenario, settings, kb, pace)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"[:200]
            print(f"  attempt {attempt} failed: {error}", flush=True)
            if attempt < 3:
                await asyncio.sleep(60)
    return ScenarioOutcome(name=scenario.name, error=error)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", help="run scenarios whose name contains this")
    parser.add_argument("--pace", type=float, default=15.0, help="seconds per LLM call")
    parser.add_argument(
        "--repeat", type=int, default=1, help="run the whole set this many times"
    )
    args = parser.parse_args()
    if args.repeat < 1:
        raise SystemExit("--repeat must be at least 1.")

    settings = load_settings(os.environ)
    scenarios = load_scenarios(ROOT / "eval" / "scenarios.json")
    if args.only:
        scenarios = [s for s in scenarios if args.only in s.name]
    if not scenarios:
        raise SystemExit("No scenario matches.")
    kb = load_knowledge_base(ROOT)

    # Whole set, then repeat. Running one scenario three times in a row would
    # measure one moment; spreading the repeats samples three.
    outcomes: list[ScenarioOutcome] = []
    for run in range(1, args.repeat + 1):
        if args.repeat > 1:
            print(f"===== run {run} of {args.repeat} =====", flush=True)
        for number, scenario in enumerate(scenarios, 1):
            print(f"[{number}/{len(scenarios)}] {scenario.name}", flush=True)
            outcomes.append(await run_scenario(scenario, settings, kb, args.pace))

    parts = [f"Model: {settings.llm_model}"]
    if args.repeat > 1:
        parts.append(stability_report(scenarios, outcomes))
    parts.append(report(scenarios, outcomes))
    summary = "\n\n".join(parts) + "\n"
    if args.only:
        name = "partial.md"
    else:
        name = "results-repeat.md" if args.repeat > 1 else "results.md"
    (ROOT / "eval" / name).write_text(summary, encoding="utf-8")
    print(f"\n{summary}\nSaved to eval/{name}")


if __name__ == "__main__":
    asyncio.run(main())
