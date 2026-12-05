Model: openai/gpt-oss-120b
Scenarios run: 20 of 20

| Check | English | Hindi | All |
|---|---|---|---|
| Tool calls correct | 18/18 (100%) | 9/9 (100%) | 27/27 (100%) |
| Reply language correct | 18/18 (100%) | 9/9 (100%) | 27/27 (100%) |
| Reply content correct | 18/18 (100%) | 8/9 (89%) | 26/27 (96%) |
| Turn passed all three | 18/18 (100%) | 8/9 (89%) | 26/27 (96%) |

Scenarios with the wrong number of tickets created: 0
Text turn time (LLM and tools only, NOT voice latency): p50 0.60s, p95 1.28s

Failures:
- hi-faq-wifi [content] said 'ऑफिस का वाई-फ़ाई कैसे जोड़ूँ?'; called ['search_faq']; reply 'Office Wi‑Fi लेख के अनुसार, नेटवर्क\u202fOffice‑Secure चुनें और अपने कार्य‑उपयोगकर्ता नाम व पासवर्ड से साइन‑इन करें।'
