# Voice support agent

A real-time voice agent for an IT helpdesk. You talk to it in the browser, in
English or Hindi, and it opens a ticket, looks up a ticket's status, answers
questions from a small FAQ, or logs a request for a human — with a live
transcript and a dashboard over every ticket it has created.

**Stack:** LiveKit Agents · Deepgram · Groq · Sarvam · FastAPI · PostgreSQL ·
Next.js · Docker Compose

Everything below was run and measured on one laptop. Where something has not
been run, or is a guess, it says so.

## Architecture

```mermaid
flowchart LR
    B["Browser<br/>Next.js + LiveKit components"] -- "POST /api/token, GET /api/tickets" --> A["FastAPI"]
    B <-- "WebRTC audio + transcript" --> L["LiveKit server"]
    L <--> W2
    subgraph W2 ["Agent worker"]
        direction LR
        V["Silero VAD"] --> S["Deepgram nova-3<br/>STT, en + hi"] --> M["Groq gpt-oss-120b<br/>LLM + tools"] --> T["Sarvam bulbul:v3<br/>TTS"]
        M <--> K["FAQ search<br/>local embeddings"]
    end
    W2 --> P[("Postgres<br/>tickets, handoffs,<br/>transcripts")]
    A --> P
```

One call = one LiveKit room = one agent session. The browser never sees a
provider key: the API signs a short-lived room token, and the agent worker holds
the keys.

## What it does

| Tool | Behaviour |
|---|---|
| `draft_ticket` | Saves a draft, then **code** reads it back and asks for confirmation |
| `confirm_ticket` | Creates the ticket only if the user clearly said yes after hearing the whole question; **code** then announces the number |
| `get_ticket_status` | Looks up a ticket by number; when there is none, **code** says the number back |
| `search_faq` | Searches 12 sample FAQ articles and answers from them, naming the article |
| `handoff_to_human` | Logs the request and the reason. **Code** says nobody is being connected, because nothing is |

All tool inputs and outputs are Pydantic models. Every failure returns a
sentence that is safe to say aloud.

### Web UI

- **Talk** — one microphone button that reacts to the audio level while you and
  the agent speak, the live transcript underneath, and the newest tickets
  appearing as they are created.
- **Tickets** — totals, open and high-priority counts, calls and handoffs;
  tickets per day and a priority breakdown; a searchable, sortable table with a
  detail panel. It polls the API every few seconds, so a ticket created by
  voice shows up without a reload.

## Run it

Needs API keys for Deepgram, Groq and Sarvam. Copy `.env.example` to `.env` and
fill them in; `.env` is never committed.

**One command (Linux):**

    cp .env.example .env      # add your keys
    docker compose up -d --build

Five services come up: Postgres, a LiveKit dev server, the agent worker, the API
and the web UI. The agent takes about 15 seconds to load its models; wait for
`registered worker` in `docker compose logs agent`. Then open
http://localhost:3000.

`docker compose ps` reports the API as healthy only once `GET /api/health`
returns, and that endpoint runs a real query against Postgres.

The agent and API use the host network, because the LiveKit dev server
announces `127.0.0.1` as its media address and a container on its own network
cannot reach that. Host networking is a Linux feature, so this path is
Linux-only.

**Separate processes (any OS):**

    uv sync
    docker compose up -d db livekit
    uv run pytest
    uv run python agent.py dev                                          # terminal 1
    uv run uvicorn voice_agent.api:create_app --factory --port 8000     # terminal 2
    cd web && npm install && npm run dev                                # terminal 3

Use headphones, or the agent hears itself.

Without a microphone: `uv run python -m scripts.chat_text` — a typed chat that
prints each tool call and spends no speech credits.

## Provider choices

Each provider sits behind a small builder in `voice_agent/providers.py`, so
swapping one means writing one function.

| Stage | Chosen | Why | Cost / limit | Not evaluated |
|---|---|---|---|---|
| STT | Deepgram nova-3, `language="multi"` | One stream handles English and Hindi | Free credit | Other STT models |
| LLM | Groq `gpt-oss-120b` | Time to first token 431 ms median vs 4,943 ms for Gemini 3.5 Flash-Lite (5 runs each, tiny prompt) | Free tier: 8,000 tokens/minute, hit during testing | Other Groq models beyond `gpt-oss-20b` (406 ms) |
| TTS | Sarvam `bulbul:v3`, voice "priya" | Supports `hi-IN` and `en-IN`; language can change mid-call | Paid credits: about Rs 3 per 1,000 characters when I checked | Voice naturalness, never rated by listeners |
| VAD / turns | Silero VAD, turn detection "vad" | Local and free | none | LiveKit's semantic turn detector |

Sarvam is the one component that is not free after its starting credit.

## Design decisions

- **Consent is enforced in code.** An early voice test created a ticket nobody
  confirmed, and the model once claimed a refused ticket was created. Now a
  ticket needs (1) the read-back question fully heard, and (2) the latest user
  message to be a clear yes. A false "no" costs one more question; a false
  "yes" creates a ticket nobody asked for.
- **Important sentences are spoken by code**, not written by the model: the
  read-back, the new ticket number, the handoff notice, and "I could not find
  ticket 9999". The model cannot reword or skip them, and the evaluation caught
  it dropping the ticket number from the last of those on every run. The ticket
  number is also not interruptible.
- **Spoken ticket numbers are read from the user's words.** The model sent
  "106" for "one zero one six".
- **Reply language is decided from the script of the user's latest message.**
  The voice's language is switched before the reply is spoken, and the same
  decision is given to the model as an instruction on every turn — without it,
  the model copied the language of the conversation so far and stayed in Hindi
  after one Hindi turn.
- **Models load before any call** (`prewarm`). Loading inside a call once froze
  the event loop for 37.8 s.
- **FAQ search is in memory** (12 articles, local multilingual embeddings,
  cosine similarity). Simple and fast: about 15-25 ms per search.
- **Tool choice is decided by the latest message**, and the prompt says so.
  Without that line the model carried the previous turn's tool forward: the same
  sentence drafted a ticket at the start of a call and searched the FAQ after a
  FAQ question.
- **Failures have a defined end.** A provider call that keeps failing stops
  instead of looping: the evaluation retries a scenario three times and then
  records it as not scored, the database pool gives up after 3 s, and when the
  LLM fails mid-call the agent speaks a fixed "I am busy" line rather than
  leaving silence. Nothing retries forever, and nothing fails quietly.
- **The UI reads the same API a human agent would.** Tickets created by voice
  and tickets read by the dashboard go through one FastAPI service over one
  Postgres schema, not a second path for the demo.

## Measured results

### Voice latency

39 voice turns from 9 quiet sessions with the final LLM (Groq), logged to
`logs/latency.jsonl` (local only — call logs are not committed). Time is from
the user stopping to the agent's first audio. Percentiles use nearest rank.

| Set | Turns | p50 | p95 |
|---|---|---|---|
| All 39 turns | 39 | 1,720 ms | 5,129 ms |
| Without interrupted turns | 27 | 1,629 ms | 3,079 ms |

Median of each stage: end-of-turn wait 576 ms, final transcript 482 ms, LLM
first token 450 ms, TTS first audio 193 ms.

Read these carefully:
- The tail (up to 5.7 s) came from Groq rate-limit retries, not from the models.
- **Sentences spoken by code (read-back, ticket number, handoff) are not in
  this table.** The timer only measured replies the LLM wrote. A derived
  measurement for them is in `voice_agent/latency.py` but has not yet been
  checked against a real call.
- Two earlier sessions were left out: a 4-turn Gemini run (p50 4,249 ms,
  p95 6,513 ms) and a 17-turn run where background speech kept interrupting the
  agent (13 interrupted turns), which is not a fair sample.
- Small samples, one speaker, one machine, one network.
- Turns that call a tool need two LLM round trips; that is probably why they are
  slower, but I have not split the log by turn type.

### Typed evaluation, run three times

`scripts/run_eval.py` runs scripted conversations through the real LLM with an
in-memory ticket store, then scores each turn in code. Typed input skips speech
recognition, so these numbers do **not** cover mishearing.

    uv run python -m scripts.run_eval --repeat 3

22 scenarios (13 English, 7 Hindi, 2 that switch language mid-call), 31 turns,
run three times: 66 scenario runs, 93 turns scored, no provider errors.

| | Result |
|---|---|
| Scenarios that passed all three runs | 22 of 22 |
| Flaky (passed some runs, failed others) | 0 |
| Failed all three runs | 0 |

| Check | English | Hindi | All |
|---|---|---|---|
| Tool calls correct, in order | 60/60 | 33/33 | 93/93 (100%) |
| Reply language correct (by script) | 60/60 | 33/33 | 93/93 (100%) |
| Required content present, no false claims | 60/60 | 33/33 | 93/93 (100%) |
| Turn passed all three checks | 60/60 | 33/33 | 93/93 (100%) |

Scenarios that created the wrong number of tickets: 0 of 66. Time per text turn
(LLM and tools only, **not** voice latency): p50 0.71 s, p95 1.57 s.

**That clean sheet is the second pass, not the first.** The first three-run pass
scored 87/93 turns, with 20 of 22 scenarios passing every run, 0 flaky and 2
failing every run. Nothing being flaky is what made the two worth chasing: they
were defects, not variance.

1. `en-status-missing` — asked to check ticket 9999, the agent called the right
   tool and answered "I couldn't find a ticket with that number", never saying
   9999. The tool result contains the number; the model dropped it when
   rewriting. That matters because speech recognition mishears digits, and a
   user cannot correct a number they never hear. Fixed the way this project
   fixes that class of problem: code speaks the sentence, in both languages,
   with the number in it.
2. `mix-hi-then-en` — "My laptop screen is flickering" drafted a ticket when it
   was the first thing said, but searched the FAQ when it followed a Hindi FAQ
   question. Same sentence, different tool, decided by the previous turn.
   `mix-en-then-hi` passing with the identical sentence is what showed it was
   carry-over rather than a bad expectation. Fixed in the prompt: choose the
   tool from the latest message alone, and "asks what to do" is separated from
   "reports something broken".

Both fixes were confirmed by a second three-run pass, which is the table above.
Repeats are whole passes over the set rather than three attempts at one
scenario, so a bad minute on the provider cannot land entirely on one test.

Limits of this evaluation:
- I wrote the scenarios and then tuned the prompt against them, so this is not
  an independent test.
- An earlier run (`eval/results-baseline.md`) scored 26/27, but reading the
  replies showed a Hindi sentence promising "we will connect you to a human",
  which nothing does. My banned-phrase list was English only, so it passed.
  Fixes: the handoff sentence is now spoken by code in both languages, and the
  scorer checks Hindi phrases. A passing score only means the checks passed.
- Replies are checked for tools, language and a few required words, not for
  being fully correct. That gap hid a real bug: the Hindi printer answer told
  users their printer "has paper and shows no error" instead of telling them to
  check, in 11 of 12 runs, while the eval scored it 100%. The check now requires
  the word for "check" (जाँच, or सुनिश्चित, "make sure"), which caught it. The
  cause was the article: "Check the printer has paper and shows no error" reads
  as a statement once translated. Rewritten as separate "Check that..." steps,
  the answer passed 5 of 5 runs.

### FAQ retrieval

15 labelled questions (12 English, 3 Hindi) and 4 unrelated ones
(`scripts/check_retrieval.py`):
- Top-1 source correct: 13/15.
- At the chosen score threshold of 0.3: 11/15 get the right source, 4/4
  unrelated questions are rejected, and one wrong match still passes
  (two-factor question matched to password reset, score 0.53).
- No threshold separates all of them (lowest correct 0.26, highest unrelated 0.25).

The threshold was chosen on the same questions, so treat this as optimistic.

### Tested by voice

Verified in real calls through the web page: an FAQ answer naming its source;
draft, read-back, "yes", spoken ticket number; a Hindi conversation; switching
to Hindi mid-call; an "Uh-huh." after the read-back did **not** create a ticket;
leaving mid read-back created nothing.

## Limitations

- No login. The token endpoint is open and the ticket list shows every ticket,
  so run it locally only. Dev LiveKit keys are public values.
- A handoff is recorded, not connected. The reason is stored and shown on the
  dashboard; wiring it to a real agent queue is the next feature.
- Groq's free limit of 8,000 tokens a minute is easy to hit; the agent then says
  it is busy.
- Speech recognition mishears ticket numbers. Hindi typed in Latin letters is
  treated as English. The greeting is always English.
- Asked for a status without a number, the model sometimes supplies one from
  earlier in the conversation instead of asking. It should ask every time.
  (`en-status-no-number` passes in the typed evaluation; this showed up by voice.)
- Barge-in uses VAD only: LiveKit's adaptive interruption model returned a 401
  against my local server and the SDK fell back. I did not tune interruption
  timing, so a pause mid-sentence can end a turn early.
- Occasionally a reply is doubled or missing a space; cause not found.
- The one-command Docker path needs host networking, so Linux only.
- Test sets are small and written by me. No listening test of voice quality.

## What I would do at scale

- Run many agent workers behind LiveKit's dispatch, with per-call timeouts and a
  spend cap; put the LLM on a paid tier or behind a queue to avoid rate limits.
- Add authentication, per-user ticket scoping and a rate-limited token endpoint.
- Move FAQ vectors to pgvector, and add reranking once there are hundreds of
  articles.
- Read ticket numbers back digit by digit for confirmation, since ASR errors
  there are costly.
- Build the evaluation from real call recordings, run each case several times
  (the model varies), and add human or model review of replies.
- Add tracing and per-stage latency dashboards, with alerting on the busy path.

## Project layout

    agent.py                  agent entrypoint (LiveKit worker)
    voice_agent/              support_agent, tickets, confirmation, language,
                              knowledge, latency, evaluation, providers, db, api
    web/                      Next.js UI (Talk and Tickets pages)
    faqs/                     12 sample articles
    eval/scenarios.json       scripted conversations; results*.md are outputs
    scripts/                  chat_text, run_eval, check_retrieval, bench_llm
    tests/                    pytest: tools, consent guards, language, retrieval,
                              latency maths, API and the eval scorer
