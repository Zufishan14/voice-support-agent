"""Measure retrieval alone, with no LLM or audio.

Run: uv run python -m scripts.check_retrieval
"""

from pathlib import Path

from voice_agent.knowledge import load_knowledge_base

# (question, expected source, or None when no FAQ should match)
CASES: list[tuple[str, str | None]] = [
    ("I forgot my password", "Password reset"),
    ("my account got locked", "Password reset"),
    ("the VPN keeps dropping", "VPN connection"),
    ("how do visitors get internet", "Office Wi-Fi"),
    ("nothing comes out of the printer", "Printers"),
    ("my inbox is not updating", "Email"),
    ("I got a new phone and can't get my login code", "Two-factor authentication"),
    ("how do I get an app installed", "Software installation"),
    ("I spilled water on my laptop", "Hardware requests"),
    ("someone sent me a weird link", "Suspicious emails"),
    ("people can't hear me in meetings", "Video calls"),
    ("when can I talk to a person", "Support hours and ticket priority"),
    ("मैं अपना पासवर्ड भूल गया हूँ", "Password reset"),
    ("प्रिंटर काम नहीं कर रहा है", "Printers"),
    ("वीपीएन बार बार कट जाता है", "VPN connection"),
    ("what is an orange", None),
    ("book me a flight to Delhi", None),
    ("who won the cricket match", None),
    ("आज मौसम कैसा है", None),
]


def main() -> None:
    kb = load_knowledge_base(Path(__file__).parent.parent)
    right: list[float] = []
    unrelated: list[float] = []
    correct = 0
    for question, expected in CASES:
        best = kb.search(question, top_k=1)[0]
        if expected is None:
            unrelated.append(best.score)
            mark = "-- "
        else:
            ok = best.chunk.source == expected
            correct += ok
            mark = "ok " if ok else "BAD"
            if ok:
                right.append(best.score)
        print(f"{mark} {best.score:.2f}  {question}  ->  {best.chunk.source}")
    total = sum(expected is not None for _, expected in CASES)
    print(f"\nTop-1 accuracy: {correct}/{total}")
    if right:
        print(f"Lowest score of a correct match: {min(right):.2f}")
    print(f"Highest score of an unrelated question: {max(unrelated):.2f}")


if __name__ == "__main__":
    main()
