import pytest

from voice_agent.confirmation import Said, approval_problem, is_yes
from voice_agent.language import Language, readback, reply_language


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        (["My printer is broken."], "en"),
        (["मेरा प्रिंटर काम नहीं कर रहा"], "hi"),
        (["मेरा printer खराब है"], "hi"),
        (["मेरा प्रिंटर खराब है", "OK."], "hi"),
        (["मेरा प्रिंटर खराब है", "What is my ticket status?"], "en"),
        ([], "en"),
    ],
)
def test_reply_language(texts: list[str], expected: str) -> None:
    assert reply_language(texts) == expected


@pytest.mark.parametrize("language", ["en", "hi"])
def test_spoken_readback_satisfies_the_approval_check(language: Language) -> None:
    said = [
        Said(role="assistant", text=readback("Speaker not working", "medium", language)),
        Said(role="user", text="हाँ" if language == "hi" else "Yes."),
    ]
    assert approval_problem(said, "Speaker not working", "medium") is None


@pytest.mark.parametrize("text", ["हाँ, बना दीजिए।", "जी हां, टिकट बना दो", "yes, create it"])
def test_clear_yes(text: str) -> None:
    assert is_yes(text)


@pytest.mark.parametrize("text", ["नहीं", "मत बनाओ", "हाँ नहीं", "बना दो क्या", "ठीक है"])
def test_not_a_clear_yes(text: str) -> None:
    assert not is_yes(text)


def test_every_language_has_a_directive() -> None:
    from voice_agent.language import DIRECTIVE

    assert DIRECTIVE["en"].startswith("Reply") and "English" in DIRECTIVE["en"]
    assert "Devanagari" in DIRECTIVE["hi"]
