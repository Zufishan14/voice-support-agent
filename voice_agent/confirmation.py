"""Decides, from what was actually said, whether the user approved a draft.

Deliberately strict: a false "no" costs one more question, while a false "yes"
creates a ticket nobody asked for.
"""

import unicodedata

from pydantic import BaseModel

YES_WORDS = {
    "yes", "yeah", "yep", "yup", "sure", "ok", "okay", "confirm", "confirmed",
    "correct", "haan", "han", "ji", "हाँ", "हां", "जी",
}
YES_PHRASES = ("go ahead", "create it", "do it")
FILLER = {
    "please", "create", "it", "the", "ticket", "go", "ahead", "do", "that",
    "is", "thats", "s", "right", "thank", "you", "thanks",
}


class Said(BaseModel):
    """One message. For an interrupted reply, text is only what was heard."""

    role: str
    text: str


def _words(text: str) -> list[str]:
    # Keep letters, digits and combining marks (needed for Hindi).
    kept = "".join(
        c if unicodedata.category(c)[0] in "LNM" else " " for c in text.casefold()
    )
    return kept.split()


def is_yes(text: str) -> bool:
    words = _words(text)
    if not words or any(w not in YES_WORDS | FILLER for w in words):
        return False
    joined = " ".join(words)
    return any(w in YES_WORDS for w in words) or any(p in joined for p in YES_PHRASES)


def approval_problem(since_draft: list[Said], title: str, priority: str) -> str | None:
    """Return None if approved, else why not.

    Approval needs the latest user message to be a clear yes, and the agent to
    have said both the title and the priority before it.
    """
    users = [i for i, m in enumerate(since_draft) if m.role == "user"]
    if not users:
        return "The user has not answered yet."
    heard = " ".join(
        " ".join(_words(m.text)) for m in since_draft[: users[-1]] if m.role == "assistant"
    )
    if " ".join(_words(title)) not in heard or priority not in heard.split():
        return (
            f"The user has not heard the draft. Say the exact title '{title}' and "
            f"{priority} priority, then ask for a yes."
        )
    if not is_yes(since_draft[users[-1]].text):
        return "The user did not clearly say yes. Ask them to confirm."
    return None
