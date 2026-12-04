from collections.abc import Sequence
from pathlib import Path

from voice_agent.knowledge import KnowledgeBase, answer_context, load_chunks

FAQS = Path(__file__).parent.parent / "faqs"
WORDS = ["password", "printer", "vpn"]


def fake_embed(texts: Sequence[str]) -> list[list[float]]:
    """Counts keywords, so ranking logic is tested without a model."""
    return [[float(t.lower().count(w)) for w in WORDS] for t in texts]


def test_faq_files_are_chunked_with_sources() -> None:
    chunks = load_chunks(FAQS)
    assert len({c.source for c in chunks}) == 12
    assert all(c.heading and c.text and not c.source.startswith("#") for c in chunks)


def test_search_ranks_the_right_source() -> None:
    kb = KnowledgeBase(load_chunks(FAQS), fake_embed)
    assert kb.search("printer")[0].chunk.source == "Printers"


def test_weak_matches_are_refused() -> None:
    kb = KnowledgeBase(load_chunks(FAQS), fake_embed)
    assert "No FAQ covers this" in answer_context(kb.search("orange"), 0.4)
    text = answer_context(kb.search("printer"), 0.4)
    assert "According to the Printers article," in text and "[" not in text
    assert "Printers लेख के अनुसार," in answer_context(kb.search("printer"), 0.4, "hi")


def test_answer_language_is_stated() -> None:
    kb = KnowledgeBase(load_chunks(FAQS), fake_embed)
    assert answer_context(kb.search("printer"), 0.4, "hi").startswith("Answer entirely in Hindi")
    assert answer_context(kb.search("orange"), 0.4, "hi").startswith("Answer entirely in Hindi")
