# Pipeline Evaluation Report

**Generated:** 2026-03-14 12:00  
**Prompt:** `system-prompt.md`  
**Transcripts:** `transcripts/`  

---

## Summary

| Metric | Value |
|--------|-------|
| Total calls | 5 |
| Good (≥60)  | 3 |
| Bad  (<60)  | 2 |
| Average score | 47.2/100 |
| Pass rate | 60% |

---

## Per-Call Results

| Call | Customer | Score | Verdict | Key Issue |
|------|----------|-------|---------|-----------|
| call_01 | Priya Sharma | 88/100 | ✅ GOOD | Empty response: "I hear you." |
| call_05 | Deepa Krishnan | 88/100 | ✅ GOOD | Empty response: "Got" |
| call_04 | Vikram Patel | 60/100 | ✅ GOOD | Said 4x: "Hello?" |
| call_02 | Rahul Verma | 0/100 | ❌ BAD | Call ended as 'BLANK_CALL' — no outcome achieved |
| call_03 | Anjali Reddy | 0/100 | ❌ BAD | Said 4x: "ठीक है," |

---

## What Worked Well

- **call_01** (Priya Sharma) — Score 88/100: Mostly good but minor issues: Agent gave 4 near-empty responses
- **call_05** (Deepa Krishnan) — Score 88/100: Mostly good but minor issues: Agent gave 4 near-empty responses
- **call_04** (Vikram Patel) — Score 60/100: Mostly good but minor issues: System flagged agent as repeating itself; Agent gave 10 near-empty responses

## What Failed

- **call_02** (Rahul Verma) — Score 0/100: Failed: Agent gave 21 near-empty responses; Agent mixed languages in 5 messages; Call ended with 'BLANK_CALL'; Agent never formally ended the call
- **call_03** (Anjali Reddy) — Score 0/100: Failed: System flagged agent as repeating itself; Agent gave 22 near-empty responses; Agent mixed languages in 3 messages; Agent never formally ended the call; Loan amount never disclosed to customer

---

## Recurring Issue Patterns

- **Low Info Response** — appeared in 5 call(s)
- **Repeated Phrase** — appeared in 2 call(s)
- **Language Mixing** — appeared in 2 call(s)
- **No Resolution** — appeared in 1 call(s)
- **Call Not Closed** — appeared in 2 call(s)

---

## How to Re-run

```bash
python pipeline/run_pipeline.py --prompt system-prompt.md --transcripts transcripts/
```

> **Note:** This report was pre-generated from scoring the original transcripts.
> To regenerate with live API simulation, run the command above with your ANTHROPIC_API_KEY set.
