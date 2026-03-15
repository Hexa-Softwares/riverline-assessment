import json
import os
import re
from collections import Counter
from datetime import datetime

# -----------------------------
# Scoring Configuration
# -----------------------------

MAX_SCORE = 100

PENALTIES = {
    "repeated_phrase": 5,
    "agent_identity_change": 20,
    "low_information_response": 3,
    "language_mix": 10,
    "customer_distress_ignored": 15,
    "no_resolution": 20,
    "premature_phase_jump": 10,
    "silence_loop": 8,
    "missing_amount_disclosure": 12,
    "forbidden_phrase": 5,
}

LOW_INFORMATION = [
    "okay",
    "yes",
    "i hear you",
    "great",
    "alright",
    "got it",
    "जी",
    "जी,",
    "ठीक",
    "हाँ",
    "सरि,",
    "let",
    "got",
]

DISTRESS_KEYWORDS = [
    "death",
    "died",
    "husband died",
    "funeral",
    "medical",
    "hospital",
    "मृत्यु",
    "death certificate",
    "passed away",
    "no income",
    "jobless",
    "unemployed",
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

# -----------------------------
# Utility Functions
# -----------------------------

def is_low_information(text):
    text = text.lower().strip().rstrip(".")
    return text in LOW_INFORMATION or len(text.split()) <= 2


def contains_distress(text):
    text = text.lower()
    return any(word in text for word in DISTRESS_KEYWORDS)


def language_mix(text):
    has_hindi = bool(HINDI_CHARS.search(text))
    has_tamil = bool(TAMIL_CHARS.search(text))
    has_english = bool(re.search(r'[a-zA-Z]{4,}', text))
    return (has_hindi and has_english) or (has_tamil and has_english)


def has_amount(text):
    keywords = ["thousand", "rupee", "rupees", "हज़ार", "ஆயிரம்", "lakh"]
    return any(k in text.lower() for k in keywords)


# -----------------------------
# Main Evaluator
# -----------------------------

def evaluate_call(call_data):

    transcript = call_data.get("transcript", [])
    call_id = call_data.get("call_id", "unknown")
    customer_name = call_data.get("customer", {}).get("name", "unknown")
    disposition = call_data.get("disposition", "unknown")
    phases = call_data.get("phases_visited", [])
    fn_calls = call_data.get("function_calls", [])
    bot_flags = call_data.get("analysis", {}).get("bot_flags", {})

    score = MAX_SCORE
    deductions = []
    reasons = []  # human-readable reasons for the final verdict

    agent_messages = [t["text"] for t in transcript if t["speaker"] == "agent"]
    customer_messages = [t["text"] for t in transcript if t["speaker"] == "customer"]

    # -------------------------
    # 1. Repetition Detection
    # -------------------------
    phrase_counts = Counter(agent_messages)
    for phrase, count in phrase_counts.items():
        if count > 2 and len(phrase.strip()) > 5:
            penalty = (count - 2) * PENALTIES["repeated_phrase"]
            score -= penalty
            deductions.append({
                "issue": "repeated_phrase",
                "detail": f"Said {count} times: \"{phrase[:80]}\"",
                "penalty": penalty
            })
    if bot_flags.get("is_repeating"):
        reasons.append("System flagged agent as repeating itself throughout the call")

    # -------------------------
    # 2. Low Information Responses
    # -------------------------
    low_info_count = 0
    for msg in agent_messages:
        if is_low_information(msg):
            score -= PENALTIES["low_information_response"]
            low_info_count += 1
            deductions.append({
                "issue": "low_information_response",
                "detail": f"Empty/useless response: \"{msg.strip()}\"",
                "penalty": PENALTIES["low_information_response"]
            })
    if low_info_count > 3:
        reasons.append(f"Agent gave {low_info_count} near-empty responses — adds no value to the conversation")

    # -------------------------
    # 3. Language Mixing
    # -------------------------
    mix_count = 0
    for msg in agent_messages:
        if language_mix(msg):
            score -= PENALTIES["language_mix"]
            mix_count += 1
            deductions.append({
                "issue": "language_mixing",
                "detail": f"Mixed languages in one message: \"{msg[:80]}\"",
                "penalty": PENALTIES["language_mix"]
            })
    if mix_count > 0:
        reasons.append(f"Agent mixed languages in {mix_count} messages — confuses non-English customers")

    # -------------------------
    # 4. Distress Handling
    # -------------------------
    distress_detected = False
    empathy_given = False

    for turn in transcript:
        if turn["speaker"] == "customer" and contains_distress(turn["text"]):
            distress_detected = True
        if turn["speaker"] == "agent":
            if any(w in turn["text"].lower() for w in ["sorry", "understand", "अफ़सोस", "समझ"]):
                empathy_given = True

    if distress_detected and not empathy_given:
        score -= PENALTIES["customer_distress_ignored"]
        deductions.append({
            "issue": "distress_not_handled",
            "detail": "Customer mentioned distress (death/job loss/hardship) but agent showed no empathy",
            "penalty": PENALTIES["customer_distress_ignored"]
        })
        reasons.append("Customer was in distress but agent did not respond with empathy")

    # -------------------------
    # 5. Resolution Check
    # -------------------------
    end_fn = next((f for f in fn_calls if f["function"] == "end_call"), None)
    bad_dispositions = {"BLANK_CALL", "REFUSED", "NO_RESOLUTION"}

    if disposition in bad_dispositions:
        score -= PENALTIES["no_resolution"]
        deductions.append({
            "issue": "no_resolution",
            "detail": f"Call ended with disposition: {disposition} — no outcome achieved",
            "penalty": PENALTIES["no_resolution"]
        })
        reasons.append(f"Call ended with '{disposition}' — the customer left without any resolution")

    if not end_fn:
        score -= 8
        deductions.append({
            "issue": "call_not_closed",
            "detail": "end_call function was never invoked — call terminated improperly",
            "penalty": 8
        })
        reasons.append("Agent never formally ended the call — missing proper closure")

    # -------------------------
    # 6. Amount Not Disclosed
    # -------------------------
    amount_disclosed = any(has_amount(m) for m in agent_messages[:6])
    if not amount_disclosed and "opening" in phases:
        score -= PENALTIES["missing_amount_disclosure"]
        deductions.append({
            "issue": "amount_not_disclosed",
            "detail": "Agent did not disclose loan amount in opening — key value proposition missed",
            "penalty": PENALTIES["missing_amount_disclosure"]
        })
        reasons.append("Agent never clearly stated the loan amount to the customer")

    # -------------------------
    # 7. Forbidden Phrases
    # -------------------------
    for msg in agent_messages:
        for phrase in FORBIDDEN_PHRASES:
            if phrase in msg.lower():
                score -= PENALTIES["forbidden_phrase"]
                deductions.append({
                    "issue": "forbidden_phrase",
                    "detail": f"Used banned phrase '{phrase}' in: \"{msg[:80]}\"",
                    "penalty": PENALTIES["forbidden_phrase"]
                })

    # -------------------------
    # 8. Silence Loop Detection
    # -------------------------
    silence_streak = 0
    max_silence_streak = 0
    for msg in agent_messages:
        if msg.lower().strip().rstrip("?") in [s.rstrip("?") for s in SILENCE_PHRASES]:
            silence_streak += 1
            max_silence_streak = max(max_silence_streak, silence_streak)
        else:
            silence_streak = 0

    if max_silence_streak > 3:
        score -= PENALTIES["silence_loop"]
        deductions.append({
            "issue": "silence_loop",
            "detail": f"Agent sent {max_silence_streak} consecutive silence-check messages (max allowed: 3)",
            "penalty": PENALTIES["silence_loop"]
        })
        reasons.append(f"Agent looped on silence checks ({max_silence_streak} times) instead of ending the call")

    # -------------------------
    # 9. Discovery Skipped
    # -------------------------
    if "discovery" not in phases and disposition not in bad_dispositions:
        score -= 10
        deductions.append({
            "issue": "discovery_skipped",
            "detail": "Agent never entered discovery phase — missed understanding customer's situation",
            "penalty": 10
        })
        reasons.append("Agent skipped discovery — never asked why the customer wasn't paying")

    # -------------------------
    # Final Score + Verdict
    # -------------------------
    score = max(score, 0)
    verdict = "good" if score >= 60 else "bad"

    # Build summary reason
    if verdict == "good" and not reasons:
        summary_reason = "Call handled well — no major issues detected"
    elif verdict == "good":
        summary_reason = "Call mostly good but had minor issues: " + "; ".join(reasons[:2])
    else:
        summary_reason = "Call failed due to: " + "; ".join(reasons) if reasons else \
                         "Multiple penalty deductions brought score below 60"

    return {
        "call_id": call_id,
        "customer_name": customer_name,
        "disposition": disposition,
        "score": score,
        "verdict": verdict,
        "summary_reason": summary_reason,
        "deductions": deductions,
        "total_penalty": MAX_SCORE - score,
        "phases_visited": phases,
    }


# -----------------------------
# Evaluate Folder or File
# -----------------------------

def load_call_data(file_path):
    """
    Safely load a JSON file.
    Handles three formats:
      1. A dict with 'transcript' key  -> use as-is
      2. A list of dicts               -> wrap it: {"transcript": [...], "call_id": filename}
      3. A list of call objects        -> evaluate each one separately (returns a list)
    """
    with open(file_path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    filename = os.path.basename(file_path).replace(".json", "")

    # Case 1: already a proper call dict
    if isinstance(raw, dict):
        return [raw]

    # Case 2: it's a list
    if isinstance(raw, list):
        # If list contains dicts that look like transcript turns {speaker, text}
        if len(raw) > 0 and isinstance(raw[0], dict) and "speaker" in raw[0]:
            # The file IS the transcript array — wrap it
            return [{
                "call_id": filename,
                "transcript": raw,
                "customer": {"name": "Unknown"},
                "disposition": "unknown",
                "phases_visited": [],
                "function_calls": [],
                "analysis": {"bot_flags": {}, "customer_flags": {}},
            }]
        # If list contains multiple full call objects
        elif len(raw) > 0 and isinstance(raw[0], dict) and "transcript" in raw[0]:
            return raw

    # Fallback: wrap whatever it is
    return [{
        "call_id": filename,
        "transcript": raw if isinstance(raw, list) else [],
        "customer": {"name": "Unknown"},
        "disposition": "unknown",
        "phases_visited": [],
        "function_calls": [],
        "analysis": {"bot_flags": {}, "customer_flags": {}},
    }]


def evaluate_folder(path):
    results = {}

    if os.path.isfile(path):
        calls = load_call_data(path)
        for call_data in calls:
            result = evaluate_call(call_data)
            key = call_data.get("call_id", os.path.basename(path))
            results[key] = result
        return results

    for file in sorted(os.listdir(path)):
        if not file.endswith(".json"):
            continue
        full_path = os.path.join(path, file)
        try:
            calls = load_call_data(full_path)
            for call_data in calls:
                result = evaluate_call(call_data)
                key = call_data.get("call_id", file.replace(".json", ""))
                results[key] = result
        except Exception as e:
            print(f"  ⚠ Skipping {file}: {e}")

    return results


# -----------------------------
# Save Results to JSON
# -----------------------------

def save_results(results, output_path):
    """
    Save full evaluation results to a JSON file.
    Structure:
    {
      "evaluated_at": "...",
      "total_calls": N,
      "good_calls": N,
      "bad_calls": N,
      "average_score": N,
      "calls": { ... }
    }
    """
    scores = [r["score"] for r in results.values()]
    good = [r for r in results.values() if r["verdict"] == "good"]
    bad  = [r for r in results.values() if r["verdict"] == "bad"]

    output = {
        "evaluated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_calls": len(results),
        "good_calls": len(good),
        "bad_calls": len(bad),
        "average_score": round(sum(scores) / len(scores), 1) if scores else 0,
        "verdict_threshold": 60,
        "calls": results
    }

    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"\n✅ Results saved to: {output_path}")


# -----------------------------
# Print to Console
# -----------------------------

def print_results(results):
    print("\n" + "=" * 60)
    print("  EVALUATION RESULTS")
    print("=" * 60)

    for call_file, data in results.items():
        verdict_sym = "✅ GOOD" if data["verdict"] == "good" else "❌ BAD"
        print(f"\n📞 {call_file}")
        print(f"   Customer   : {data['customer_name']}")
        print(f"   Disposition: {data['disposition']}")
        print(f"   Score      : {data['score']}/100")
        print(f"   Verdict    : {verdict_sym}")
        print(f"   Reason     : {data['summary_reason']}")

        if data["deductions"]:
            print(f"   Issues ({len(data['deductions'])}):")
            for issue in data["deductions"][:5]:  # show top 5
                print(f"     • [{issue['issue']}] -{issue['penalty']}pts — {issue['detail'][:80]}")
            if len(data["deductions"]) > 5:
                print(f"     ... and {len(data['deductions']) - 5} more (see JSON output)")

    # Summary
    scores = [d["score"] for d in results.values()]
    good = sum(1 for d in results.values() if d["verdict"] == "good")
    bad = sum(1 for d in results.values() if d["verdict"] == "bad")

    print("\n" + "=" * 60)
    print(f"  SUMMARY: {good} good / {bad} bad | Avg score: {sum(scores)/len(scores):.1f}/100")
    print("=" * 60 + "\n")


# -----------------------------
# CLI Entry
# -----------------------------

if __name__ == "__main__":

    import argparse

    parser = argparse.ArgumentParser(description="AI Call Evaluator — scores debt collection transcripts")
    parser.add_argument("--transcripts", default="transcripts/", help="Path to transcript folder or single JSON file")
    parser.add_argument("--output",      default="results/evaluation_results.json", help="Where to save the JSON output")

    args = parser.parse_args()

    print(f"🔍 Reading transcripts from: {args.transcripts}")
    results = evaluate_folder(args.transcripts)

    print_results(results)
    save_results(results, args.output)