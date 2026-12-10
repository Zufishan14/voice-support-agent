"""Which language to reply in, decided from the script of what the user said."""

from typing import Literal

Language = Literal["en", "hi"]

SPEECH_CODES: dict[Language, str] = {"en": "en-IN", "hi": "hi-IN"}

# Short words people use in either language. They don't switch the language.
NEUTRAL = {"yes", "no", "ok", "okay", "thanks", "thank", "you", "hello", "hi"}

READBACK: dict[Language, str] = {
    "en": "I have a draft: {title}, with {priority} priority. Should I create this ticket?",
    # Title and priority stay as drafted, so the approval check can match them.
    "hi": "ड्राफ्ट तैयार है: {title}, priority {priority}। क्या मैं यह टिकट बना दूँ?",
}


# Spoken by code after a ticket is saved, so success never depends on the model.
CREATED: dict[Language, str] = {
    "en": "Your ticket is created. The ticket number is {number}.",
    "hi": "आपका टिकट बन गया है। टिकट नंबर {number} है।",
}

# Spoken by code when a lookup finds nothing, so the number the agent heard is
# always said back. Speech recognition mishears digits; the user cannot correct
# a number they never hear.
NOT_FOUND: dict[Language, str] = {
    "en": "I could not find ticket number {number}. Please check the number.",
    "hi": "मुझे टिकट नंबर {number} नहीं मिला। कृपया नंबर जाँच लीजिए।",
}


# Spoken when the language model fails, so the caller is not left in silence.
BUSY: dict[Language, str] = {
    "en": "Sorry, I am busy right now. Please wait ten seconds and say that again.",
    "hi": "माफ़ कीजिए, अभी मैं व्यस्त हूँ। कृपया दस सेकंड बाद दोबारा बोलिए।",
}


# Spoken by code, so the model cannot promise a connection that will not happen.
HANDOFF: dict[Language, str] = {
    "en": "Your request for a human agent is logged. Nobody is being connected right now.",
    "hi": "इंसान से बात करने का आपका अनुरोध दर्ज हो गया है। अभी आपको किसी से जोड़ा नहीं जा रहा है।",
}


def reply_language(user_texts: list[str]) -> Language:
    """Language of the latest user message that is clearly one or the other."""
    for text in reversed(user_texts):
        if any("ऀ" <= c <= "ॿ" and c.isalpha() for c in text):
            return "hi"
        words = {w.strip(".,!?").casefold() for w in text.split()}
        if any(w.isalpha() for w in words - NEUTRAL):
            return "en"
    return "en"


# Added to every turn by code: the model copies the language of the history
# otherwise, so one Hindi turn would keep every later reply in Hindi.
DIRECTIVE: dict[Language, str] = {
    "en": "Reply to the user's latest message in English only, even if earlier turns were Hindi.",
    "hi": "Reply to the user's latest message in Hindi, written in Devanagari.",
}


def created(number: int, language: Language) -> str:
    return CREATED[language].format(number=number)


def not_found(number: int, language: Language) -> str:
    return NOT_FOUND[language].format(number=number)


def readback(title: str, priority: str, language: Language) -> str:
    return READBACK[language].format(title=title, priority=priority)
