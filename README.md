# Voice support agent

Status: Phase 1 runs locally. Phase 2 (ticket tools) works in typed chat and a quiet voice test.

    microphone -> VAD -> Deepgram STT -> Groq -> Sarvam TTS -> speaker

## FAQ search

`faqs/*.md` is made-up sample content. Each `##` section is one chunk, embedded
locally and ranked by cosine similarity in memory. Check retrieval with
`uv run python -m scripts.check_retrieval`.

Measured on 15 labelled questions (12 English, 3 Hindi) and 4 unrelated ones:

- Top-1 source correct: 13/15.
- Lowest correct score 0.26, highest unrelated score 0.25, so no threshold
  separates them with a useful margin.
- At the chosen threshold of 0.3: 11/15 get the right source, 4/4 unrelated
  are rejected, and one wrong source (two-factor matched to password reset)
  still passes.

The threshold was picked on these same questions, so treat the numbers as
optimistic. The LLM is a second filter: it is told to say it doesn't know when
the passages don't answer the question.

## Hindi and English

The reply language follows the script of the user's latest message. The ticket
confirmation question is fixed text spoken by code, so the model cannot reword
it. Limits: Hindi typed in Latin letters is treated as English, the greeting is
always English, and the yes/no check uses a hand-written word list.

## Guards in code

- The confirmation question and the new ticket number are fixed sentences spoken
  by code. A ticket needs a clear yes after the whole question was heard.
- Spoken ticket numbers are read from the user's words, because the model has
  dropped digits.
- If the language model fails (for example a rate limit), the agent says it is
  busy.

## Known gaps

- Not yet tested by voice: refusing a "yes" that interrupts the question, the
  spoken ticket number announcement, the busy message, and background noise.
- Groq's free limit of 8,000 tokens per minute was hit during a voice test.
- Replies have occasionally been repeated within one message; cause unknown.
- Speech recognition has misheard ticket numbers.
- The latency tracker does not time the sentences spoken by code.

## Run

    cp .env.example .env    # then add Deepgram, Groq and Sarvam keys
    uv sync
    docker compose up -d db
    uv run pytest
    uv run python -m scripts.chat_text    # typed chat, shows tool calls
    uv run agent.py console

Use headphones, or the agent may hear itself. Press Ctrl+C to stop.
Per-turn latency is printed and appended to `logs/latency.jsonl`.

## Phase 1 measurements (3 Dec 2026, console mode)

### First run: Gemini 3.5 Flash-Lite

| Turn | Language | End-to-end | End-of-turn | LLM first token | TTS first audio |
|---|---|---|---|---|---|
| 1 | English | 2037 ms | 577 ms | 1295 ms | 194 ms |
| 2 | Hindi | 5449 ms | 2398 ms | 2714 ms | 200 ms |
| 3 | English | 6513 ms | 577 ms | 4573 ms | 1340 ms |
| 4 | English | 4250 ms | 577 ms | 3503 ms | 203 ms |

p50 4250 ms, p95 6513 ms (nearest rank). Four turns is too few to be a
benchmark. LLM first token was the largest part of every turn except that
turn 2 also lost 2.4 s waiting for the transcript. Causes not yet known.

### Isolating the LLM (time to first token, 5 runs each, tiny prompt)

| Model | Median | Worst |
|---|---|---|
| Gemini 3.5 Flash-Lite | 4943 ms | 8276 ms |
| Groq gpt-oss-120b | 431 ms | 539 ms |
| Groq gpt-oss-20b | 406 ms | 524 ms |

### Second run: Groq gpt-oss-120b

| Turn | End-to-end | End-of-turn | LLM first token | TTS first audio |
|---|---|---|---|---|
| 1 | 961 ms | 577 ms | 270 ms | 196 ms |
| 2 | 1383 ms | 577 ms | 463 ms | 193 ms |
| 3 (interrupted) | 1258 ms | 576 ms | 467 ms | 195 ms |
| 4 | 1192 ms | 577 ms | 466 ms | 204 ms |
| 5 | 1272 ms | 577 ms | 473 ms | 195 ms |
| 6 | 1575 ms | 790 ms | 481 ms | 195 ms |

p50 1258 ms, p95 1575 ms. Six English turns; not the same questions as the
first run, so treat the comparison as indicative.

## Known issues

- A pause mid-sentence can end the user's turn too early.
- Off-topic refusal is only a prompt instruction, not yet tested.
- No authentication: anyone can look up any ticket number.
- A handoff is only recorded; no human is connected.
- Seen in testing: the model told the user it was transferring them (prompt
  changed, needs re-test), and answered a repeat status question from memory
  (same).
- Seen once: the model called a non-existent tool `hand-off`. Groq rejected it
  and the automatic retry succeeded, at the cost of extra delay.
- Replies are English only.
- Voice test: a ticket was created without consent. A pause split one
  sentence and the second half counted as the confirmation. The code now
  requires the agent to have said the title and priority, then a clear yes.
- Typed test: the model wrote the user's "yes" itself, claimed a refused
  ticket was created, and once produced garbled output. Not yet re-tested.
- Voice tool session: 4 turns, p50 2314 ms, p95 5129 ms. Transcript delay was
  1.3-3.8 s against about 0.4 s earlier; cause unknown.

## Phase 2 voice re-test (3 Dec 2026)

A ticket was drafted, read back, confirmed by voice and created. 5 turns,
end-to-end p50 1203 ms, p95 3079 ms (the slowest turn created the ticket).

A second run picked up background speech: the agent treated it as the user,
interrupted itself repeatedly and recorded handoffs nobody asked for. It did
not create a ticket. Open items: noise handling and turn detection (Phase 4).
The handoff prompt was tightened afterwards and has not been re-tested.
