# Interview notes

Everything here comes from what was built and measured. If a number is not in
the README, do not say it.

## Resume bullets

- Built a real-time English/Hindi voice support agent (LiveKit Agents,
  Deepgram STT, Groq LLM, Sarvam TTS) with tool calling for ticket creation,
  status lookup, FAQ answers and human handoff, on FastAPI, PostgreSQL and a
  Next.js UI with live transcript.
- Made safety a property of the code, not the prompt: tickets are created only
  after the full read-back was heard and a clear "yes", and confirmations are
  spoken by code. Scored 27/27 correct tool calls and 0 unintended tickets on
  20 scripted conversations (typed, my own test set).
- Measured per-turn latency (p50 1.7 s, p95 5.1 s end to end over 39 voice
  turns; the tail came from free-tier rate limits), chose the LLM from a
  benchmark (431 ms vs 4.9 s first token), and fixed failures found in testing
  (an unconfirmed ticket, a false "connecting you" promise in Hindi).

## How I would explain it (about 60 seconds)

"It's a voice support agent for a ticketing system. The browser joins a
LiveKit room, an agent worker listens with VAD, transcribes with Deepgram,
calls an LLM on Groq that can use five tools, and speaks through Sarvam, which
has good Hindi. The interesting part wasn't the happy path. In testing the
model created a ticket nobody confirmed and promised a human transfer that
doesn't exist, so I moved those behaviours into code: the read-back, the
consent check and the ticket number are spoken and enforced by code. I
measured latency per turn, about 1.7 seconds median, and wrote a scripted
evaluation that checks tool calls, reply language and ticket counts. The
evaluation is typed and small, and I found that it passed a bad Hindi reply
until I read the output, so I say plainly what it does and doesn't cover."

## Eight likely questions

**1. Walk me through one turn.**
VAD detects the user stopped speaking, Deepgram finalises the transcript, the
LLM streams a reply or a tool call, the tool runs in my code, and Sarvam turns
the reply into audio. In the log the medians were about 576 ms waiting for the
end of turn, 482 ms for the final transcript, 450 ms for the LLM's first token
and 193 ms for the first audio. A tool call adds a second LLM round trip.

**2. Where does latency come from, and what did you do about it?**
I benchmarked LLMs first: Groq `gpt-oss-120b` had a 431 ms median first token
against 4.9 s for Gemini Flash-Lite, so I switched. I also moved model loading
out of the call after it froze the event loop for 37.8 s. I did not tune the
end-of-turn wait, which is the largest fixed part. The p95 of 5.1 s came from
rate-limit retries on a free tier, not from the models.

**3. How does barge-in work?**
LiveKit uses VAD to detect the user speaking over the agent and stops the
audio. LiveKit's adaptive interruption model returned a 401 against my local
server, so the SDK fell back to VAD only. What I did handle: when a reply is
interrupted, only the words actually heard count, so a "yes" over the middle of
the question cannot approve a ticket. The ticket-number announcement is not
interruptible. I did not tune thresholds, and I only tested it a few times.

**4. How do you stop it creating tickets by mistake?**
In the prompt alone it failed: a ticket was created after a stray "Ok." In code
now, `confirm_ticket` refuses unless the whole read-back question was heard and
the latest user message is a clear yes from a word list. In a real call a
stray "Uh-huh." was refused. The cost is occasional extra questions, which I
accept because a wrong ticket is worse.

**5. How does English and Hindi work?**
Deepgram's multilingual mode handles both in one stream. I pick the reply
language from the script of the user's last message (Devanagari means Hindi)
and set Sarvam's language before speaking. Limits: Hindi typed in Latin letters
counts as English, the greeting is always English, and in one voice test the
model started a reply in Hindi to an English sentence. I added two typed
scenarios for that but had not scored them when I wrote this.

**6. How does the FAQ search work and how do you know it works?**
Each FAQ section is one chunk, embedded locally with a multilingual MiniLM
model, ranked by cosine similarity in memory, with a 0.3 cutoff. On 15 labelled
questions top-1 was right 13 times; at the cutoff 11 were accepted with the
right source, and 4 of 4 unrelated questions were rejected, but one wrong
match still passed. I chose the cutoff on the same questions, so it is
optimistic. At scale I would use pgvector and a reranker.

**7. How did you evaluate it, and what are the limits?**
20 scripted conversations, English and Hindi, run through the real LLM with an
in-memory store, scored in code for tools called, ticket count, language and
required words. Result: 27/27 tool calls. Limits: typed, so no speech errors;
I wrote the cases and tuned the prompt on them; the first run passed a Hindi
reply promising a transfer because my banned phrases were English only. I
found it by reading replies, so I'd add human or model review and cases from
real calls.

**8. What would you change to run this for real users?**
Authentication and per-user ticket access (today anyone can read any ticket),
a rate-limited token endpoint with call timeouts and a spend cap, many agent
workers behind LiveKit dispatch, a paid LLM tier instead of an 8,000
tokens-a-minute free limit, digit-by-digit confirmation of ticket numbers
because speech recognition mishears them, pgvector for the FAQ, and tracing
with per-stage latency dashboards. A real handoff would need a human queue; mine
only records the request.
