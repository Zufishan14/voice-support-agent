import pytest

from voice_agent.confirmation import Said, approval_problem
from voice_agent.language import Language, created, readback
from voice_agent.tickets import spoken_ticket_number

QUESTION = readback("Mouse not working", "medium", "en")


@pytest.mark.parametrize(
    ("heard", "approved"),
    [
        (QUESTION, True),
        # Replay: cut off after the priority, before the question itself.
        ("I have a draft: Mouse not working, with medium priority.", False),
    ],
)
def test_the_whole_question_must_be_heard(heard: str, approved: bool) -> None:
    said = [Said(role="assistant", text=heard), Said(role="user", text="Ok.")]
    problem = approval_problem(said, "Mouse not working", "medium", QUESTION)
    assert (problem is None) is approved


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("What is the status of ticket one zero one six?", "1016"),
        ("What is the status of ten seventeen?", "1017"),
        ("status of ticket 1,016", "1016"),
        ("ticket ten twenty one", "1021"),
        ("Soft ticket zero one six.", None),
        ("ticket one thousand sixteen", None),
        ("check it again", None),
    ],
)
def test_spoken_ticket_number(text: str, number: str | None) -> None:
    assert spoken_ticket_number(text) == number


@pytest.mark.parametrize("language", ["en", "hi"])
def test_creation_announcement_has_the_number(language: Language) -> None:
    assert "1018" in created(1018, language)
