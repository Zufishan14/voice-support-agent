Model: openai/gpt-oss-120b
Scenarios run: 20 of 20

| Check | English | Hindi | All |
|---|---|---|---|
| Tool calls correct | 18/18 (100%) | 9/9 (100%) | 27/27 (100%) |
| Reply language correct | 18/18 (100%) | 9/9 (100%) | 27/27 (100%) |
| Reply content correct | 17/18 (94%) | 9/9 (100%) | 26/27 (96%) |
| Turn passed all three | 17/18 (94%) | 9/9 (100%) | 26/27 (96%) |

Scenarios with the wrong number of tickets created: 0
Text turn time (LLM and tools only, NOT voice latency): p50 0.73s, p95 1.29s

Failures:
- en-status-missing [content] said 'Check ticket 9999 for me.'; called ['get_ticket_status']; reply 'I’m sorry, but I couldn’t find a ticket with that number. Could you double‑check the number?'
