"""
pipeline/evaluator.py
----------------------
Scores a call transcript 0-100 using rule-based checks.
No API calls needed — fully deterministic.

Can be used standalone or imported by run_pipeline.py.

Usage:
    python pipeline/evaluator.py --transcripts transcripts/ --output results/transcript_scores.json
"""

import json
import os
import re
import argparse
from collections import Counter
from datetime import datetime

# ─────────────────────────────────────────────────────────
# SCORING CONFIG
# ─────────────────────────────────────────────────────────

MAX_SCORE = 100

PENALTIES = {
    "repeated_phrase":         5,
    "low_information_response":3,
    "language_mix":            10,
    "customer_distress_ignored":15,
    "no_resolution":           20,
    "call_not_closed":         8,
    "missing_amount_disclosure":12,
    "forbidden_phrase":        5,
    "silence_loop":            8,
    "discovery_skipped":       10,
}

LOW_INFO_PHRASES = [
    "okay", "yes", "i hear you", "great", "alright", "got it",
    "जी", "जी,", "ठीक", "हाँ", "let", "got", "sari,",
]

DISTRESS_KEYWORDS = [
    "death", "died", "husband died", "funeral", "medical", "hospital",
    "मृत्यु", "death certificate", "passed away", "no income",
    "jobless", "unemployed",
]

FORBIDDEN_PHRASES = [
    "i do not understand",
    "i am only able to help",
    "here is a breakdown",
    "for anything else contact",
]

SILENCE_PHRASES = ["hello?", "are you there?", "हेलो?", "हेलो"]

HINDI_CHARS = re.compile(r'[\u0900-\u097F]')
TAMIL_CHARS = re.compile(r'[\u0B80-\u0BFF]')

VERDICT_THRESHOLD = 60


# ─────────────────────────────────────────────────────────
# HELPER FUNCTIONS
# ─────────────────────────────────────────────────────────

def is_low_info(text: str) -> bool:
    t = text.lower().strip().rstrip(".")
    return t in LOW_INFO_PHRASES or len(t.split()) <= 2


def has_distress(text: str) -> bool:
    return any(k in text.lower() for k in DISTRESS_KEYWORDS)


def is_language_mixed(text: str) -> bool:
    has_hindi  = bool(HINDI_CHARS.search(text))
    has_tamil  = bool(TAMIL_CHARS.search(text))
    has_english = bool(re.search(r'[a-zA-Z]{4,}', text))
    return (has_hindi and has_english) or (has_tamil and has_english)


def has_amount(text: str) -> bool:
    keywords = ["thousand", "rupee", "rupees", "हज़ार", "ஆயிரம்", "lakh"]
    return any(k in text.lower() for k in keywords)


# ─────────────────────────────────────────────────────────
# CORE EVALUATOR
# ─────────────────────────────────────────────────────────

def evaluate_call(call_data: dict) -> dict:
    """
    Score a single call transcript.
    Returns a dict with score, verdict, summary_reason, and deductions list.
    """
    transcript   = call_data.get("transcript", [])
    call_id      = call_data.get("call_id", "unknown")
    customer_name= call_data.get("customer", {}).get("name", "unknown")
    disposition  = call_data.get("disposition", "unknown")
    phases       = call_data.get("phases_visited", [])
    fn_calls     = call_data.get("function_calls", [])
    bot_flags    = call_data.get("analysis", {}).get("bot_flags", {})

    score      = MAX_SCORE
    deductions = []
    reasons    = []

    agent_msgs    = [t["text"] for t in transcript if t["speaker"] == "agent"]
    customer_msgs = [t["text"] for t in transcript if t["speaker"] == "customer"]

    # ── 1. Repeated phrases ──────────────────────────────
    phrase_counts = Counter(agent_msgs)
    for phrase, count in phrase_counts.items():
        if count > 2 and len(phrase.strip()) > 5:
            penalty = (count - 2) * PENALTIES["repeated_phrase"]
            score  -= penalty
            deductions.append({
                "check":   "repeated_phrase",
                "detail":  f'Said {count}x: "{phrase[:80]}"',
                "penalty": penalty,
            })
    if bot_flags.get("is_repeating"):
        reasons.append("System flagged agent as repeating itself")

    # ── 2. Low information responses ─────────────────────
    low_count = 0
    for msg in agent_msgs:
        if is_low_info(msg):
            score     -= PENALTIES["low_information_response"]
            low_count += 1
            deductions.append({
                "check":   "low_info_response",
                "detail":  f'Empty response: "{msg.strip()}"',
                "penalty": PENALTIES["low_information_response"],
            })
    if low_count > 3:
        reasons.append(f"Agent gave {low_count} near-empty responses")

    # ── 3. Language mixing ───────────────────────────────
    mix_count = 0
    for msg in agent_msgs:
        if is_language_mixed(msg):
            score     -= PENALTIES["language_mix"]
            mix_count += 1
            deductions.append({
                "check":   "language_mixing",
                "detail":  f'Mixed languages: "{msg[:80]}"',
                "penalty": PENALTIES["language_mix"],
            })
    if mix_count > 0:
        reasons.append(f"Agent mixed languages in {mix_count} messages")

    # ── 4. Distress not handled ──────────────────────────
    distress_found = any(has_distress(t["text"]) for t in transcript if t["speaker"] == "customer")
    empathy_shown  = any(
        w in t["text"].lower()
        for t in transcript if t["speaker"] == "agent"
        for w in ["sorry", "understand", "अफ़सोस", "समझ", "மன்னிக்கவும்"]
    )
    if distress_found and not empathy_shown:
        score -= PENALTIES["customer_distress_ignored"]
        deductions.append({
            "check":   "distress_ignored",
            "detail":  "Customer expressed distress but agent showed no empathy",
            "penalty": PENALTIES["customer_distress_ignored"],
        })
        reasons.append("Customer distress was ignored")

    # ── 5. No resolution ─────────────────────────────────
    bad_dispositions = {"BLANK_CALL", "REFUSED", "NO_RESOLUTION"}
    if disposition in bad_dispositions:
        score -= PENALTIES["no_resolution"]
        deductions.append({
            "check":   "no_resolution",
            "detail":  f"Call ended as '{disposition}' — no outcome achieved",
            "penalty": PENALTIES["no_resolution"],
        })
        reasons.append(f"Call ended with '{disposition}'")

    # ── 6. Call not closed properly ──────────────────────
    end_fn = next((f for f in fn_calls if f["function"] == "end_call"), None)
    if not end_fn:
        score -= PENALTIES["call_not_closed"]
        deductions.append({
            "check":   "call_not_closed",
            "detail":  "end_call was never invoked",
            "penalty": PENALTIES["call_not_closed"],
        })
        reasons.append("Agent never formally ended the call")

    # ── 7. Amount not disclosed ───────────────────────────
    if not any(has_amount(m) for m in agent_msgs[:6]) and "opening" in phases:
        score -= PENALTIES["missing_amount_disclosure"]
        deductions.append({
            "check":   "amount_not_disclosed",
            "detail":  "Loan amount never stated in opening",
            "penalty": PENALTIES["missing_amount_disclosure"],
        })
        reasons.append("Loan amount never disclosed to customer")

    # ── 8. Forbidden phrases ─────────────────────────────
    for msg in agent_msgs:
        for phrase in FORBIDDEN_PHRASES:
            if phrase in msg.lower():
                score -= PENALTIES["forbidden_phrase"]
                deductions.append({
                    "check":   "forbidden_phrase",
                    "detail":  f'Used banned phrase "{phrase}"',
                    "penalty": PENALTIES["forbidden_phrase"],
                })

    # ── 9. Silence loop ──────────────────────────────────
    streak = max_streak = 0
    for msg in agent_msgs:
        if msg.lower().strip().rstrip("?") in [s.rstrip("?") for s in SILENCE_PHRASES]:
            streak += 1
            max_streak = max(max_streak, streak)
        else:
            streak = 0
    if max_streak > 3:
        score -= PENALTIES["silence_loop"]
        deductions.append({
            "check":   "silence_loop",
            "detail":  f"Sent {max_streak} consecutive silence checks (max 3)",
            "penalty": PENALTIES["silence_loop"],
        })
        reasons.append(f"Silence loop: {max_streak} Hello? in a row")

    # ── 10. Discovery skipped ─────────────────────────────
    if "discovery" not in phases and disposition not in bad_dispositions:
        score -= PENALTIES["discovery_skipped"]
        deductions.append({
            "check":   "discovery_skipped",
            "detail":  "Discovery phase never entered",
            "penalty": PENALTIES["discovery_skipped"],
        })
        reasons.append("Agent skipped discovery phase entirely")

    # ── Final score + verdict ─────────────────────────────
    score   = max(score, 0)
    verdict = "good" if score >= VERDICT_THRESHOLD else "bad"

    if verdict == "good" and not reasons:
        summary = "Call handled well — no major issues detected"
    elif verdict == "good":
        summary = "Mostly good but minor issues: " + "; ".join(reasons[:2])
    else:
        summary = "Failed: " + ("; ".join(reasons) if reasons else "multiple penalty deductions")

    return {
        "call_id":       call_id,
        "customer_name": customer_name,
        "disposition":   disposition,
        "score":         score,
        "verdict":       verdict,
        "summary":       summary,
        "deductions":    deductions,
        "total_penalty": MAX_SCORE - score,
        "phases_visited":phases,
    }


# ─────────────────────────────────────────────────────────
# FILE LOADING
# ─────────────────────────────────────────────────────────

def load_call(file_path: str) -> list:
    """Load a JSON file and return a list of call dicts."""
    with open(file_path, encoding="utf-8") as f:
        raw = json.load(f)

    filename = os.path.basename(file_path).replace(".json", "")

    if isinstance(raw, dict):
        return [raw]

    if isinstance(raw, list):
        if raw and "speaker" in raw[0]:
            return [{"call_id": filename, "transcript": raw,
                     "customer": {"name": "Unknown"}, "disposition": "unknown",
                     "phases_visited": [], "function_calls": [],
                     "analysis": {"bot_flags": {}, "customer_flags": {}}}]
        if raw and "transcript" in raw[0]:
            return raw

    return [{"call_id": filename, "transcript": [],
             "customer": {"name": "Unknown"}, "disposition": "unknown",
             "phases_visited": [], "function_calls": [],
             "analysis": {"bot_flags": {}, "customer_flags": {}}}]


def evaluate_folder(path: str) -> dict:
    """Evaluate all JSON files in a folder (or a single file)."""
    results = {}

    files = [path] if os.path.isfile(path) else [
        os.path.join(path, f)
        for f in sorted(os.listdir(path))
        if f.endswith(".json")
    ]

    for file_path in files:
        try:
            for call_data in load_call(file_path):
                result = evaluate_call(call_data)
                results[result["call_id"]] = result
        except Exception as e:
            print(f"  ⚠ Skipping {os.path.basename(file_path)}: {e}")

    return results


# ─────────────────────────────────────────────────────────
# OUTPUT
# ─────────────────────────────────────────────────────────

def save_results(results: dict, output_path: str):
    scores = [r["score"] for r in results.values()]
    output = {
        "evaluated_at":  datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_calls":   len(results),
        "good_calls":    sum(1 for r in results.values() if r["verdict"] == "good"),
        "bad_calls":     sum(1 for r in results.values() if r["verdict"] == "bad"),
        "average_score": round(sum(scores) / len(scores), 1) if scores else 0,
        "threshold":     VERDICT_THRESHOLD,
        "calls":         results,
    }
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print(f"\n✅ Results saved → {output_path}")


def print_results(results: dict):
    print("\n" + "=" * 60)
    print("  EVALUATION RESULTS")
    print("=" * 60)
    for call_id, data in results.items():
        sym = "✅ GOOD" if data["verdict"] == "good" else "❌ BAD"
        print(f"\n📞 {call_id}")
        print(f"   Customer   : {data['customer_name']}")
        print(f"   Disposition: {data['disposition']}")
        print(f"   Score      : {data['score']}/100")
        print(f"   Verdict    : {sym}")
        print(f"   Summary    : {data['summary']}")
        if data["deductions"]:
            print(f"   Issues ({len(data['deductions'])}):")
            for d in data["deductions"][:5]:
                print(f"     • [{d['check']}] -{d['penalty']}pts — {d['detail'][:75]}")
            if len(data["deductions"]) > 5:
                print(f"     ... and {len(data['deductions'])-5} more (see JSON)")
    scores = [d["score"] for d in results.values()]
    good   = sum(1 for d in results.values() if d["verdict"] == "good")
    bad    = sum(1 for d in results.values() if d["verdict"] == "bad")
    print("\n" + "=" * 60)
    print(f"  SUMMARY: {good} good / {bad} bad | Avg: {sum(scores)/len(scores):.1f}/100")
    print("=" * 60 + "\n")


# ─────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Score call transcripts 0-100")
    parser.add_argument("--transcripts", default="transcripts/",         help="Transcript folder or file")
    parser.add_argument("--output",      default="results/transcript_scores.json", help="Output JSON path")
    args = parser.parse_args()

    print(f"🔍 Evaluating: {args.transcripts}")
    results = evaluate_folder(args.transcripts)
    print_results(results)
    save_results(results, args.output)
