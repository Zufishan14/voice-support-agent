"""FAQ retrieval: chunk by heading, embed, rank by cosine similarity.

A dozen small files fit in memory, so there is no vector database.
"""

import math
from collections.abc import Callable, Sequence
from pathlib import Path

from pydantic import BaseModel

from voice_agent.language import Language

Embed = Callable[[Sequence[str]], list[list[float]]]

# A model that handles Hindi questions against English text.
MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


class Chunk(BaseModel):
    source: str
    heading: str
    text: str

    def embedding_text(self) -> str:
        return f"{self.source}. {self.heading}. {self.text}"


class Hit(BaseModel):
    chunk: Chunk
    score: float


def load_chunks(folder: Path) -> list[Chunk]:
    """One chunk per '## ' section; the '# ' title becomes the source name."""
    chunks: list[Chunk] = []
    for path in sorted(folder.glob("*.md")):
        title, *sections = path.read_text(encoding="utf-8").split("\n## ")
        source = title.lstrip("# ").strip()
        for section in sections:
            heading, _, body = section.partition("\n")
            if body.strip():
                chunks.append(
                    Chunk(source=source, heading=heading.strip(), text=" ".join(body.split()))
                )
    return chunks


def _unit(vector: Sequence[float]) -> list[float]:
    length = math.sqrt(sum(x * x for x in vector)) or 1.0
    return [x / length for x in vector]


class KnowledgeBase:
    def __init__(self, chunks: list[Chunk], embed: Embed) -> None:
        if not chunks:
            raise ValueError("no FAQ chunks found")
        self._chunks = chunks
        self._embed = embed
        self._vectors = [_unit(v) for v in embed([c.embedding_text() for c in chunks])]

    def search(self, query: str, top_k: int = 2) -> list[Hit]:
        q = _unit(self._embed([query])[0])
        hits = [
            Hit(chunk=chunk, score=sum(a * b for a, b in zip(q, vector)))
            for chunk, vector in zip(self._chunks, self._vectors)
        ]
        return sorted(hits, key=lambda h: h.score, reverse=True)[:top_k]


ANSWER_IN: dict[Language, str] = {
    "en": "Answer in English.",
    "hi": "Answer entirely in Hindi, in Devanagari, translating the passages.",
}


# How to name the article aloud. {source} is the title of the best match.
CITE: dict[Language, str] = {
    "en": "According to the {source} article,",
    "hi": "{source} लेख के अनुसार,",
}


def answer_context(hits: list[Hit], min_score: float, language: Language = "en") -> str:
    """The text handed to the LLM. Weak matches are dropped, not guessed from."""
    good = [h for h in hits if h.score >= min_score]
    if not good:
        return (
            f"{ANSWER_IN[language]} No FAQ covers this. Say you don't have that "
            "information and offer to open a ticket. Do not answer from your own "
            "knowledge."
        )
    # No bracketed labels: the model copies them into speech.
    passages = " ".join(f"The {h.chunk.source} article says: {h.chunk.text}" for h in good)
    cite = CITE[language].format(source=good[0].chunk.source)
    return (
        f"{ANSWER_IN[language]} Use one or two sentences and only the passages below "
        f"that fit the question. The first passage is the best match: do not mix "
        "in steps from another unless it also answers the question. "
        f"Begin your answer with the words '{cite}', changing "
        "the article name only if you used a different one. No brackets. If none "
        "fits, say you don't know. " + passages
    )


def local_embedder(cache_dir: Path) -> Embed:
    """Runs on this machine: free, and no network after the first download."""
    from fastembed import TextEmbedding

    model = TextEmbedding(MODEL, cache_dir=str(cache_dir))
    return lambda texts: [vector.tolist() for vector in model.embed(list(texts))]


def load_knowledge_base(root: Path) -> KnowledgeBase:
    return KnowledgeBase(load_chunks(root / "faqs"), local_embedder(root / ".models"))
