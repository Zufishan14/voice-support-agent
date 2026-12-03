"""The LiveKit agent: instructions plus thin wrappers around tickets and FAQs."""

import asyncio

from livekit.agents import Agent, RunContext, function_tool

from voice_agent.confirmation import Said
from voice_agent.knowledge import KnowledgeBase, answer_context
from voice_agent.tickets import TicketService

INSTRUCTIONS = """\
You are a voice support assistant for a ticketing system.
Your words are spoken aloud: reply in one or two short sentences, with no
markdown, lists or emoji. Reply in English.

How-to questions:
- For any IT question, such as passwords, VPN, Wi-Fi, printers or email, call
  search_faq first and answer only from what it returns, naming the source.

Tickets:
- To open a ticket, call draft_ticket, read the draft back, and ask the user to
  confirm. Only after they say yes, call confirm_ticket. If they want changes,
  call draft_ticket again.
- For a status, you need the ticket number. Ask if you don't have it. Call
  get_ticket_status every time, even if you looked it up earlier.
- Only state ticket numbers and statuses that a tool returned. Never guess one.
- Call handoff_to_human only when the user clearly asks for a person, or has a
  support problem you cannot handle. If speech is unclear, garbled or seems meant
  for someone else, do not call any tool: ask them to repeat.
  It only records a request. Never say you are transferring or connecting the
  user, and never ask them to hold. Say nothing about it before the tool returns.
Anything about tickets or IT support is in scope, including follow-up questions about one you
just looked up, such as its title or priority. You cannot list or count tickets:
say so and offer to check one by number. Politely decline only topics that have
nothing to do with support.
"""


def _said(context: RunContext) -> list[Said]:
    return [
        Said(role=item.role, text=item.text_content or "")
        for item in context.session.history.items
        if item.type == "message"
    ]


class SupportAgent(Agent):
    def __init__(self, tickets: TicketService, kb: KnowledgeBase, min_score: float) -> None:
        super().__init__(instructions=INSTRUCTIONS)
        self._tickets = tickets
        self._kb = kb
        self._min_score = min_score

    @function_tool
    async def search_faq(self, context: RunContext, query: str) -> str:
        """Search the IT help articles.

        Args:
            query: The user's question.
        """
        # Embedding is CPU work; keep it off the audio event loop.
        hits = await asyncio.to_thread(self._kb.search, query)
        return answer_context(hits, self._min_score)

    @function_tool
    async def draft_ticket(
        self, context: RunContext, title: str, description: str, priority: str
    ) -> str:
        """Prepare a ticket for the user to confirm. This does not create it.

        Args:
            title: Short summary of the problem, in English.
            description: What the user said is wrong, in English.
            priority: One of low, medium or high. Use medium if unsure.
        """
        return self._tickets.draft(_said(context), title, description, priority).message

    @function_tool
    async def confirm_ticket(self, context: RunContext) -> str:
        """Create the drafted ticket. Call only after the user has said yes."""
        return (await self._tickets.confirm(_said(context))).message

    @function_tool
    async def get_ticket_status(self, context: RunContext, ticket_id: str) -> str:
        """Look up an existing ticket.

        Args:
            ticket_id: The ticket number the user gave, digits only.
        """
        return (await self._tickets.status(ticket_id)).message

    @function_tool
    async def handoff_to_human(self, context: RunContext, reason: str) -> str:
        """Record that a human needs to take over.

        Args:
            reason: Why the handoff is needed, in English.
        """
        return (await self._tickets.handoff(reason)).message
