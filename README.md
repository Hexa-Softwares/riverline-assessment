# Riverline — Prompt Autopsy Assignment

**Role:** Prompt Engineering Intern  
**Submitted by:** [Your Name]

---

## Project Structure

```
riverline-submission/
├── README.md                          ← You are here
├── system-prompt.md                   ← Original broken prompt (provided)
├── system-prompt-fixed.md             ← Fixed prompt (Part 2 output)
├── requirements.txt                   ← Python dependencies
│
├── transcripts/                       ← 5 real call transcripts (provided)
│   ├── call_01.json
│   ├── call_02.json
│   ├── call_03.json
│   ├── call_04.json
│   └── call_05.json
│
├── surgeon/                           ← Part 2: Flaw analysis + resimulation
│   ├── analysis.md                    ← 4 flaws found with transcript evidence
│   ├── resimulation.py                ← Replays bad calls using fixed prompt
│   └── before_after_comparison.md    ← Side-by-side before/after output
│
├── pipeline/                          ← Part 3: Reusable evaluation pipeline
│   ├── run_pipeline.py                ← Main entry point (one command)
│   ├── simulator.py                   ← Feeds transcripts through LLM
│   ├── evaluator.py                   ← Scores conversations 0-100
│   └── report_generator.py           ← Generates markdown reports
│
└── results/                           ← All generated outputs
    ├── transcript_scores.json         ← Part 1 scores on all 5 calls
    ├── pipeline_report.md             ← Part 3 pipeline run report
    └── prompt_comparison.md          ← Original vs fixed prompt comparison
```

---

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...
```

---

## Part 1 — Evaluator

Scores all 5 transcripts without any API calls. Pure rule-based scoring.

```bash
python pipeline/evaluator.py --transcripts transcripts/ --output results/transcript_scores.json
```

### Results

| Call | Customer | Score | Verdict | Disposition |
|------|----------|-------|---------|-------------|
| call_01 | Priya Sharma | 88/100 | ✅ Good | PTP |
| call_02 | Rahul Verma | 0/100 | ❌ Bad | BLANK_CALL |
| call_03 | Anjali Reddy | 0/100 | ❌ Bad | ALREADY_PAID |
| call_04 | Vikram Patel | 60/100 | ✅ Good | CALLBACK |
| call_05 | Deepa Krishnan | 88/100 | ✅ Good | STRONGEST_PTP |

**Average score:** 47.2/100 | **Good: 3** | **Bad: 2**

### Scoring Dimensions

| Dimension | What it checks | Max penalty |
|-----------|---------------|-------------|
| Repeated phrases | Agent saying same thing 3+ times | -5 per repeat |
| Low info responses | "Okay", "जी", "Got" etc. | -3 each |
| Language mixing | Hindi + English in one message | -10 each |
| Distress ignored | No empathy on death/job loss | -15 |
| No resolution | Call ended with no outcome | -20 |
| Call not closed | end_call never invoked | -8 |
| Amount not disclosed | Loan amount never stated | -12 |
| Forbidden phrases | Banned agent phrases used | -5 each |
| Silence loop | More than 3 Hello? in a row | -8 |

Verdict threshold: **≥ 60 = good**, **< 60 = bad**

---

## Part 2 — The Surgeon

### Flaws Found

4 root-cause flaws identified in `system-prompt.md`:

| # | Flaw | Calls Affected |
|---|------|---------------|
| 1 | Language switching has no persistence rule | call_02, call_03 |
| 2 | No deceased borrower protocol — only path is email | call_02 |
| 3 | closure_amount = "zero" case completely unhandled | call_04, call_05 |
| 4 | No hard turn ceiling — discovery loops forever | call_03, call_04 |

See `surgeon/analysis.md` for full breakdown with transcript evidence.

### Fixed Prompt

`system-prompt-fixed.md` — all changes marked with `[FIX 1]` through `[FIX 4]`.

### Resimulation

Re-runs 3 bad calls (call_02, call_03, call_04) using the fixed prompt.

```bash
python surgeon/resimulation.py --transcripts transcripts/ --prompt system-prompt-fixed.md
```

See `surgeon/before_after_comparison.md` for results.

---

## Part 3 — The Pipeline

One command to evaluate any prompt against all transcripts:

```bash
python pipeline/run_pipeline.py --prompt system-prompt.md --transcripts transcripts/
```

Compare two prompts:

```bash
python pipeline/run_pipeline.py \
  --prompt system-prompt.md \
  --compare system-prompt-fixed.md \
  --transcripts transcripts/
```

### How the pipeline works

```
Input: system-prompt.md + transcripts/
            │
            ▼
    simulator.py
    Takes customer messages from each transcript
    Feeds them into Claude using your system prompt
    Collects Claude's responses as the simulated agent
            │
            ▼
    evaluator.py
    Scores the simulated conversation 0–100
    Flags specific issues per call
            │
            ▼
    report_generator.py
    Aggregates scores across all calls
    Generates markdown report with what worked / what failed
            │
            ▼
    results/pipeline_report.md
```

---

## Evaluator Accuracy

After running the evaluator and comparing with `verdicts.json`:

| Call | My Verdict | Actual Verdict | Match |
|------|-----------|----------------|-------|
| call_01 | good | good | ✅ |
| call_02 | bad | bad | ✅ |
| call_03 | bad | bad | ✅ |
| call_04 | good | good | ✅ |
| call_05 | good | good | ✅ |

**Accuracy: 5/5 (100%)**

---

## What I Would Do With More Time

1. **Multilingual question detection** — the evaluator currently detects open-ended questions only in English. A proper check for Hindi/Tamil question words would improve discovery scoring accuracy.

2. **Real function call parsing** — the simulator infers phase transitions from text keywords. A proper implementation would parse structured tool-use outputs from the API.

3. **Regression test suite** — automated tests that fail if a known flaw is reintroduced into the prompt.

4. **Confidence scoring** — instead of binary good/bad verdicts, a probability score showing how close to the threshold each call is.
