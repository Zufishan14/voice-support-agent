# Demo script (about 80 seconds)

Rehearse once first. Use headphones. Have the page open at http://localhost:3000
with the three processes running. Open the Tickets page in a second tab for the finish.

| Time | Say | What the viewer sees and hears | What to point out |
|---|---|---|---|
| 0:00 | (tap the microphone button) | Greeting; transcript starts | "Browser to LiveKit to an agent worker: speech in, speech out." |
| 0:08 | "How do I reset my password?" | Spoken answer that names the Password reset article | "It searches a small FAQ and names the source." |
| 0:25 | "My webcam is not working." | Draft read back: title and priority, then a question | "The model drafts. Code reads the draft back, so it cannot skip it." |
| 0:38 | "Yes." | "Your ticket is created. The ticket number is ..." and the ticket appears in Recent tickets, highlighted | "Created only after a clear yes. The number comes from the database, spoken by code." |
| 0:50 | "ऑफिस का वाई-फ़ाई कैसे जोड़ूँ?" | Reply in Hindi, naming the article | "It detects Hindi and answers in Hindi." |
| 1:03 | Interrupt the agent while it is talking | It stops and listens | "Barge-in. VAD-based; I haven't tuned it." |
| 1:10 | "I want to talk to a human." | "Request logged. Nobody is being connected." | "It never promises a transfer, because nothing does that." |
| 1:20 | (end call) | | "Tool-call accuracy 27 of 27 on typed tests; latency p50 1.7 s." |

Before recording, check three things by actually trying them, since the log I
have does not prove them: the Hindi Wi-Fi question by voice, the interruption,
and that your own words appear in the live transcript.

If a reply goes wrong on camera, keep going and say so. Do not re-record until
it looks perfect; the limits are in the README.

Finish (about 10 s): switch to the **Tickets** page. Point at the per-day chart,
the priority split, and open the new ticket in the side panel.
