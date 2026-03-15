"""
pipeline/report_generator.py
------------------------------
Generates markdown reports from evaluation results.

Two report types:
1. pipeline_report    — single prompt evaluation results
2. prompt_comparison  — side-by-side comparison of two prompts

Used by run_pipeline.py — not meant to be run standalone.
"""

from datetime import datetime
from pathlib import Path


# ─────────────────────────────────────────────────────────
# PIPELINE REPORT  (single prompt)
# ─────────────────────────────────────────────────────────

def generate_pipeline_report(
    prompt_name: str,
    results: list,
    transcripts_path: str,
) -> str:
    """
    Generate a full markdown report for one prompt run.

    Args:
        prompt_name:      filename of the prompt evaluated
        results:          list of evaluate_call() result dicts
        transcripts_path: path to transcripts folder (for reference)
    """
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    good      = [r for r in results if r["verdict"] == "good"]
    bad       = [r for r in results if r["verdict"] == "bad"]
    avg       = sum(r["score"] for r in results) / len(results) if results else 0
    pass_rate = len(good) / len(results) * 100 if results else 0

    lines = []

    lines.append(f"# Pipeline Evaluation Report")
    lines.append(f"")
    lines.append(f"**Generated:** {timestamp}  ")
    lines.append(f"**Prompt:** `{prompt_name}`  ")
    lines.append(f"**Transcripts:** `{transcripts_path}`  ")
    lines.append(f"")
    lines.append(f"---")
    lines.append(f"")

    # ── Aggregate summary ────────────────────────────────
    lines.append(f"## Summary")
    lines.append(f"")
    lines.append(f"| Metric | Value |")
    lines.append(f"|--------|-------|")
    lines.append(f"| Total calls | {len(results)} |")
    lines.append(f"| Good (≥60)  | {len(good)} |")
    lines.append(f"| Bad  (<60)  | {len(bad)} |")
    lines.append(f"| Average score | {avg:.1f}/100 |")
    lines.append(f"| Pass rate | {pass_rate:.0f}% |")
    lines.append(f"")
    lines.append(f"---")
    lines.append(f"")

    # ── Per-call breakdown ────────────────────────────────
    lines.append(f"## Per-Call Results")
    lines.append(f"")
    lines.append(f"| Call | Customer | Score | Verdict | Key Issue |")
    lines.append(f"|------|----------|-------|---------|-----------|")

    for r in sorted(results, key=lambda x: x["score"], reverse=True):
        sym     = "✅" if r["verdict"] == "good" else "❌"
        top_issue = r["deductions"][0]["detail"][:60] if r["deductions"] else "—"
        lines.append(
            f"| {r['call_id']} | {r['customer_name']} | {r['score']}/100 "
            f"| {sym} {r['verdict'].upper()} | {top_issue} |"
        )
    lines.append(f"")
    lines.append(f"---")
    lines.append(f"")

    # ── What worked ───────────────────────────────────────
    lines.append(f"## What Worked Well")
    lines.append(f"")
    if good:
        for r in good:
            lines.append(f"- **{r['call_id']}** ({r['customer_name']}) — "
                         f"Score {r['score']}/100: {r['summary']}")
    else:
        lines.append(f"- No calls fully passed all checks.")
    lines.append(f"")

    # ── What failed ───────────────────────────────────────
    lines.append(f"## What Failed")
    lines.append(f"")
    if bad:
        for r in bad:
            lines.append(f"- **{r['call_id']}** ({r['customer_name']}) — "
                         f"Score {r['score']}/100: {r['summary']}")
    else:
        lines.append(f"- All calls passed.")
    lines.append(f"")

    # ── Recurring issue patterns ──────────────────────────
    lines.append(f"## Recurring Issue Patterns")
    lines.append(f"")
    issue_counts = {}
    for r in results:
        for d in r["deductions"]:
            k = d["check"]
            issue_counts[k] = issue_counts.get(k, 0) + 1

    if issue_counts:
        for issue, count in sorted(issue_counts.items(), key=lambda x: -x[1]):
            lines.append(f"- **{issue.replace('_', ' ').title()}** — appeared in {count} call(s)")
    else:
        lines.append(f"- No recurring issues found.")
    lines.append(f"")
    lines.append(f"---")
    lines.append(f"")

    # ── How to run ────────────────────────────────────────
    lines.append(f"## How to Re-run")
    lines.append(f"")
    lines.append(f"```bash")
    lines.append(f"python pipeline/run_pipeline.py --prompt {prompt_name} --transcripts {transcripts_path}")
    lines.append(f"```")

    return "\n".join(lines)


# ─────────────────────────────────────────────────────────
# PROMPT COMPARISON  (two prompts side by side)
# ─────────────────────────────────────────────────────────

def generate_comparison_report(
    prompt_a_name: str,
    results_a: list,
    prompt_b_name: str,
    results_b: list,
) -> str:
    """
    Generate a side-by-side comparison of two prompt evaluations.

    Args:
        prompt_a_name: filename of prompt A (usually the original)
        results_a:     list of evaluate_call() results for prompt A
        prompt_b_name: filename of prompt B (usually the fixed version)
        results_b:     list of evaluate_call() results for prompt B
    """
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

    avg_a  = sum(r["score"] for r in results_a) / len(results_a) if results_a else 0
    avg_b  = sum(r["score"] for r in results_b) / len(results_b) if results_b else 0
    good_a = sum(1 for r in results_a if r["verdict"] == "good")
    good_b = sum(1 for r in results_b if r["verdict"] == "good")
    delta  = avg_b - avg_a
    winner = prompt_b_name if delta > 0 else (prompt_a_name if delta < 0 else "Tie")

    lines = []

    lines.append(f"# Prompt Comparison Report")
    lines.append(f"")
    lines.append(f"**Generated:** {timestamp}  ")
    lines.append(f"**Prompt A:** `{prompt_a_name}` (original)  ")
    lines.append(f"**Prompt B:** `{prompt_b_name}` (fixed)  ")
    lines.append(f"")
    lines.append(f"---")
    lines.append(f"")

    # ── Head to head summary ──────────────────────────────
    lines.append(f"## Head-to-Head")
    lines.append(f"")
    lines.append(f"| Metric | {prompt_a_name} | {prompt_b_name} | Δ |")
    lines.append(f"|--------|{'—'*len(prompt_a_name)}|{'—'*len(prompt_b_name)}|---|")

    delta_str = f"+{delta:.1f}" if delta > 0 else f"{delta:.1f}"
    good_delta = good_b - good_a
    good_delta_str = f"+{good_delta}" if good_delta > 0 else str(good_delta)

    lines.append(f"| Average score | {avg_a:.1f}/100 | {avg_b:.1f}/100 | **{delta_str}** |")
    lines.append(f"| Good calls    | {good_a}/{len(results_a)} | {good_b}/{len(results_b)} | {good_delta_str} |")
    lines.append(f"| Pass rate     | {good_a/len(results_a)*100:.0f}% | {good_b/len(results_b)*100:.0f}% | — |")
    lines.append(f"")

    better = "🟢 **IMPROVED**" if delta > 0 else ("🔴 **WORSE**" if delta < 0 else "⚪ **NO CHANGE**")
    lines.append(f"**Verdict:** {better} — `{winner}` scores {abs(delta):.1f} points {'higher' if delta != 0 else 'the same'}.")
    lines.append(f"")
    lines.append(f"---")
    lines.append(f"")

    # ── Per-call comparison ───────────────────────────────
    lines.append(f"## Per-Call Comparison")
    lines.append(f"")
    lines.append(f"| Call | Score A | Score B | Δ | Better prompt |")
    lines.append(f"|------|---------|---------|---|---------------|")

    call_ids = [r["call_id"].replace("_sim", "").replace("_original", "") for r in results_a]
    seen = set()
    unique_ids = [x for x in call_ids if not (x in seen or seen.add(x))]

    for call_id in unique_ids:
        r_a = next((r for r in results_a if call_id in r["call_id"]), None)
        r_b = next((r for r in results_b if call_id in r["call_id"]), None)
        if not r_a or not r_b:
            continue
        d = r_b["score"] - r_a["score"]
        d_str  = f"+{d}" if d > 0 else str(d)
        better_col = f"✅ {prompt_b_name}" if d > 0 else (f"✅ {prompt_a_name}" if d < 0 else "Tie")
        lines.append(f"| {call_id} | {r_a['score']}/100 | {r_b['score']}/100 | {d_str} | {better_col} |")

    lines.append(f"")
    lines.append(f"---")
    lines.append(f"")

    # ── Issues resolved by fixed prompt ──────────────────
    lines.append(f"## Issues Resolved by `{prompt_b_name}`")
    lines.append(f"")

    issues_a = {}
    issues_b = {}
    for r in results_a:
        for d in r["deductions"]:
            issues_a[d["check"]] = issues_a.get(d["check"], 0) + 1
    for r in results_b:
        for d in r["deductions"]:
            issues_b[d["check"]] = issues_b.get(d["check"], 0) + 1

    resolved = []
    worsened = []
    for issue in set(list(issues_a.keys()) + list(issues_b.keys())):
        count_a = issues_a.get(issue, 0)
        count_b = issues_b.get(issue, 0)
        if count_b < count_a:
            resolved.append((issue, count_a, count_b))
        elif count_b > count_a:
            worsened.append((issue, count_a, count_b))

    if resolved:
        for issue, ca, cb in sorted(resolved, key=lambda x: -(x[1]-x[2])):
            lines.append(f"- ✅ **{issue.replace('_',' ').title()}** reduced from {ca} → {cb} occurrences")
    else:
        lines.append(f"- No clear improvements detected in issue patterns.")

    if worsened:
        lines.append(f"")
        lines.append(f"## Issues Introduced by `{prompt_b_name}`")
        lines.append(f"")
        for issue, ca, cb in worsened:
            lines.append(f"- ⚠ **{issue.replace('_',' ').title()}** increased from {ca} → {cb} occurrences")

    lines.append(f"")
    lines.append(f"---")
    lines.append(f"")
    lines.append(f"## How to Re-run")
    lines.append(f"")
    lines.append(f"```bash")
    lines.append(f"python pipeline/run_pipeline.py \\")
    lines.append(f"  --prompt {prompt_a_name} \\")
    lines.append(f"  --compare {prompt_b_name} \\")
    lines.append(f"  --transcripts transcripts/")
    lines.append(f"```")

    return "\n".join(lines)
