"""The LiveKit agent: instructions plus thin wrappers around tickets and FAQs."""

import asyncio
from collections.abc import Callable

from livekit.agents import Agent, RunContext, function_tool, llm

from voice_agent.confirmation import Said
from voice_agent.knowledge import KnowledgeBase, answer_context
from voice_agent.language import DIRECTIVE, HANDOFF, not_found, SPEECH_CODES, created, readback, reply_language
from voice_agent.tickets import TicketService, spoken_ticket_number

INSTRUCTIONS = """\
You are a voice support assistant for a ticketing system.
Your words are spoken aloud: reply in one or two short sentences, with no
markdown, lists or emoji.

Language:
- Reply in the language of the user's latest message: English, or Hindi written
  in Devanagari. This includes anything you say after a tool result, which is in
  English: translate it. In Hindi, always use feminine forms for yourself
  (बनाऊँगी, सकती हूँ), and never write both forms with a slash.
- Always write tool arguments in English.
- Speak only your own side. Never write what the user says or might say.

Choosing a tool:
- Choose from the user's latest message alone. Which tool you called on an
  earlier turn means nothing for this one.
- If they ask what to do or how to do something ("how do I...", "what should I
  try?"), call search_faq first, even if asked before, and answer only from what
  it returns, naming the source. Give steps as instructions to the user ("check
  that..."), not as facts about their device. In Hindi, write each check as "जाँचें कि ...".
- If they only report that something is broken, and ask nothing, call
  draft_ticket.

Tickets:
- To open a ticket, call draft_ticket straight away, choosing the title and
  priority yourself from what the user said. It reads the draft aloud and asks
  for confirmation itself. Only after they say yes, call confirm_ticket. If they
  want changes, call draft_ticket again. If they say no, never call
  confirm_ticket: say you won't create the ticket, and if they asked nothing
  else, ask if they need anything else.
- For a status, you need the ticket number. Ask if you don't have it. Call
  get_ticket_status every time, even if you looked it up earlier.
- Only state ticket numbers and statuses that a tool returned. Never guess one.
- When reporting a lookup, found or not, repeat the ticket number.
- Never say what happens after a ticket is created, such as who will look at it
  or when: you don't know.
- A broken or faulty device or app is a normal ticket: use draft_ticket, not
  handoff.
- Call handoff_to_human only when the user clearly asks for a person, or has a
  support problem that a ticket cannot cover. If speech is unclear, garbled or seems meant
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


def _user_texts(items: list[llm.ChatItem]) -> list[str]:
    return [i.text_content or "" for i in items if i.type == "message" and i.role == "user"]


class SupportAgent(Agent):
    def __init__(
        self,
        tickets: TicketService,
        kb: KnowledgeBase,
        min_score: float,
        set_speech_language: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(instructions=INSTRUCTIONS)
        self._tickets = tickets
        self._kb = kb
        self._min_score = min_score
        self._set_speech_language = set_speech_language

    async def on_user_turn_completed(
        self, turn_ctx: llm.ChatContext, new_message: llm.ChatMessage
    ) -> None:
        """Fix the reply language for this turn, in the voice and in the model."""
        texts = _user_texts(turn_ctx.items) + [new_message.text_content or ""]
        language = reply_language(texts)
        if self._set_speech_language:
            self._set_speech_language(SPEECH_CODES[language])
        turn_ctx.add_message(role="system", content=DIRECTIVE[language])

    @function_tool
    async def search_faq(self, context: RunContext, query: str) -> str:
        """Search the IT help articles.

        Args:
            query: The user's question.
        """
        # Embedding is CPU work; keep it off the audio event loop.
        hits = await asyncio.to_thread(self._kb.search, query)
        language = reply_language(_user_texts(context.session.history.items))
        return answer_context(hits, self._min_score, language)

    @function_tool
    async def draft_ticket(
        self, context: RunContext, title: str, description: str, priority: str
    ) -> str | None:
        """Prepare a ticket and ask the user to confirm it. This does not create it.

        Args:
            title: Short summary of the problem, in English.
            description: What the user said is wrong, in English.
            priority: One of low, medium or high. Use medium if unsure.
        """
        result = self._tickets.draft(_said(context), title, description, priority)
        draft = self._tickets.pending
        if not result.ok or draft is None:
            return result.message
        # Code asks for consent, so the model cannot reword or skip the details.
        # Returning None stops the model adding a reply of its own.
        language = reply_language(_user_texts(context.session.history.items))
        question = readback(draft.title, draft.priority, language)
        self._tickets.asked(question)
        context.session.say(question)
        return None

    @function_tool
    async def confirm_ticket(self, context: RunContext) -> str | None:
        """Create the drafted ticket. Call only after the user has said yes."""
        result = await self._tickets.confirm(_said(context))
        if not result.ok or result.ticket is None:
            return result.message
        language = reply_language(_user_texts(context.session.history.items))
        # Not interruptible: the user must hear that something was created.
        context.session.say(created(result.ticket.id, language), allow_interruptions=False)
        return None

    @function_tool
    async def get_ticket_status(self, context: RunContext, ticket_id: str) -> str | None:
        """Look up an existing ticket.

        Args:
            ticket_id: The ticket number the user gave, digits only.
        """
        said = _user_texts(context.session.history.items)
        heard = spoken_ticket_number(said[-1]) if said else None
        result = await self._tickets.status(heard or ticket_id)
        if result.missing_id is None:
            return result.message
        # Code says the number back. The model dropped it from every run of the
        # en-status-missing scenario, which hides a misheard digit.
        context.session.say(not_found(result.missing_id, reply_language(said)))
        return None

    @function_tool
    async def handoff_to_human(self, context: RunContext, reason: str) -> str | None:
        """Record that a human needs to take over.

        Args:
            reason: Why the handoff is needed, in English.
        """
        result = await self._tickets.handoff(reason)
        if not result.ok:
            return result.message
        language = reply_language(_user_texts(context.session.history.items))
        context.session.say(HANDOFF[language], allow_interruptions=False)
        return None
