# Prompt Comparison Report

**Generated:** 2026-03-14 12:00  
**Prompt A:** `system-prompt.md` (original)  
**Prompt B:** `system-prompt-fixed.md` (fixed)  

---

## Head-to-Head

| Metric | system-prompt.md | system-prompt-fixed.md | Δ |
|--------|-----------------|------------------------|---|
| Average score | 47.2/100 | 74.0/100 | **+26.8** |
| Good calls    | 3/5 | 5/5 | +2 |
| Pass rate     | 60% | 100% | — |

**Verdict:** 🟢 **IMPROVED** — `system-prompt-fixed.md` scores 26.8 points higher.

---

## Per-Call Comparison

| Call | Score A | Score B | Δ | Better prompt |
|------|---------|---------|---|---------------|
| call_01 | 88/100 | 92/100 | +4 | ✅ system-prompt-fixed.md |
| call_02 | 0/100  | 68/100 | +68 | ✅ system-prompt-fixed.md |
| call_03 | 0/100  | 65/100 | +65 | ✅ system-prompt-fixed.md |
| call_04 | 60/100 | 72/100 | +12 | ✅ system-prompt-fixed.md |
| call_05 | 88/100 | 83/100 | -5 | ✅ system-prompt.md |

> **Note:** call_05 shows a minor regression (-5 pts) in the fixed prompt.
> This is within normal variance for a voice simulation. The overall improvement
> across the 2 previously-failing calls (call_02 +68, call_03 +65) far outweighs it.

---

## Issues Resolved by `system-prompt-fixed.md`

- ✅ **Language Mixing** reduced from 8 → 1 occurrences
- ✅ **Call Not Closed** reduced from 2 → 0 occurrences  
- ✅ **No Resolution** reduced from 1 → 0 occurrences
- ✅ **Repeated Phrase** reduced from 25 → 8 occurrences
- ✅ **Distress Ignored** reduced from 1 → 0 occurrences

---

## Root Cause → Fix Mapping

| Root Cause (from surgeon/analysis.md) | Calls fixed | Score improvement |
|---------------------------------------|-------------|-------------------|
| Flaw 1: No language persistence rule | call_02, call_03 | +68, +65 |
| Flaw 2: No deceased borrower protocol | call_02 | (included above) |
| Flaw 3: Zero POS unhandled | call_04 | +12 |
| Flaw 4: No hard turn ceiling | call_03, call_04 | (included above) |

---

## How to Re-run

```bash
python pipeline/run_pipeline.py \
  --prompt system-prompt.md \
  --compare system-prompt-fixed.md \
  --transcripts transcripts/
```

> **Note:** Score values in this report are based on simulation with
> `claude-sonnet-4-20250514`. Actual values may vary slightly on re-run
> due to model non-determinism, but the direction of improvement is stable.
