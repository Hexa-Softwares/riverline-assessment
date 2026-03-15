"""
pipeline/simulator.py
----------------------
Feeds customer messages from a transcript into Claude
using a given system prompt. Returns the simulated conversation.

Used by run_pipeline.py — not meant to be run standalone,
but can be tested with:
    python pipeline/simulator.py --transcript transcripts/call_02.json --prompt system-prompt-fixed.md
"""

import json
import os
import re
import sys
import time
import argparse
from pathlib import Path


# ─────────────────────────────────────────────────────────
# PROMPT LOADER
# ─────────────────────────────────────────────────────────

def load_prompt(prompt_path: str, customer: dict) -> str:
    """
    Load a system prompt file and fill in customer-specific variables.
    Extracts text from inside ``` code blocks (skips JSON function block).
    """
    with open(prompt_path, encoding="utf-8") as f:
        content = f.read()

    # Pull all ``` blocks, skip the JSON one
    blocks = re.findall(r'```(?:json)?\n(.*?)```', content, re.DOTALL)
    text_blocks = [b for b in blocks if not b.strip().startswith('[')]
    full_prompt = "\n\n---\n\n".join(text_blocks)

    # Substitute template variables
    variables = {
        "{{customer_name}}":     customer.get("name", "Borrower"),
        "{{pending_amount}}":    customer.get("pending_amount", ""),
        "{{closure_amount}}":    customer.get("closure_amount", "0"),
        "{{settlement_amount}}": customer.get("settlement_amount", ""),
        "{{dpd}}":               customer.get("dpd", "180"),
        "{{tos}}":               customer.get("pending_amount", ""),
        "{{pos}}":               customer.get("closure_amount", "0"),
        "{{due_date}}":          "overdue",
        "{{today_date}}":        "March 14, 2026",
        "{{today_day}}":         "Saturday",
        "{{loan_id}}":           "DEMO-LOAN-001",
        "{{lender_name}}":       "DemoLender",
        "{{agent_name}}":        "Alex",
    }
    for key, val in variables.items():
        full_prompt = full_prompt.replace(key, str(val))

    return full_prompt


# ─────────────────────────────────────────────────────────
# SIMULATOR
# ─────────────────────────────────────────────────────────

def simulate_call(call: dict, system_prompt: str, max_turns: int = 12) -> dict:
    """
    Replay a call using the given system prompt.

    Takes the customer's messages from the original transcript,
    feeds them to Claude one by one, collects Claude's responses
    as the simulated agent.

    Returns a call-like dict compatible with evaluator.py.
    """
    try:
        import anthropic
    except ImportError:
        print("ERROR: anthropic not installed. Run: pip install anthropic")
        sys.exit(1)

    client = anthropic.Anthropic()

    # Extract customer messages in order (skip empty ones)
    customer_turns = [
        t["text"]
        for t in call.get("transcript", [])
        if t["speaker"] == "customer" and t["text"].strip()
    ][:max_turns]

    messages     = []
    sim_transcript = []

    for customer_text in customer_turns:
        # Customer speaks
        messages.append({"role": "user", "content": customer_text})
        sim_transcript.append({"speaker": "customer", "text": customer_text})

        # Agent responds
        try:
            response = client.messages.create(
                model="claude-sonnet-4-20250514",
                max_tokens=300,
                system=system_prompt,
                messages=messages,
            )
            agent_text = "".join(
                b.text for b in response.content if b.type == "text"
            ).strip() or "[empty response]"
        except Exception as e:
            agent_text = f"[API error: {e}]"
            print(f"    ⚠ API error on turn {len(sim_transcript)}: {e}")

        messages.append({"role": "assistant", "content": agent_text})
        sim_transcript.append({"speaker": "agent", "text": agent_text})

        time.sleep(0.35)  # stay within rate limits

    # Build a call dict that evaluator.py can score
    return _build_call_dict(call, sim_transcript)


def _build_call_dict(original_call: dict, sim_transcript: list) -> dict:
    """
    Wrap a simulated transcript in a call dict that evaluator.py understands.
    Infers phases and function calls from the conversation content.
    """
    all_agent_text = " ".join(
        t["text"].lower() for t in sim_transcript if t["speaker"] == "agent"
    )

    # Infer phases visited
    phases = ["opening"]
    if any(k in all_agent_text for k in ["why", "tell me", "difficulty", "situation"]):
        phases.append("discovery")
    if any(k in all_agent_text for k in ["closure", "pay", "offer", "settlement", "credit"]):
        phases.append("negotiation")
    if any(k in all_agent_text for k in ["confirm", "callback", "good decision", "noc"]):
        phases.append("closing")

    # Infer function calls
    fn_calls = []
    if any(k in all_agent_text for k in ["callback", "call you back", "schedule"]):
        fn_calls.append({
            "turn": len(sim_transcript),
            "function": "schedule_callback",
            "params": {"preferred_time": "TBD", "callback_type": "normal"},
        })
    if any(k in all_agent_text for k in ["good decision", "confirmed", "we are all set",
                                          "thank you", "have a good"]):
        fn_calls.append({
            "turn": len(sim_transcript),
            "function": "end_call",
            "params": {"reason": "resolved_callback_scheduled"},
        })

    # Infer disposition
    if any(k in all_agent_text for k in ["april", "monday", "end of month", "next week"]):
        disposition = "PTP"
    elif "callback" in all_agent_text:
        disposition = "CALLBACK"
    else:
        disposition = original_call.get("disposition", "unknown")

    return {
        "call_id":        original_call.get("call_id", "simulated") + "_sim",
        "customer":       original_call.get("customer", {}),
        "disposition":    disposition,
        "phases_visited": phases,
        "transcript":     sim_transcript,
        "function_calls": fn_calls,
        "analysis": {
            "bot_flags": {
                "is_repeating": _has_repetition(sim_transcript),
            },
            "customer_flags": {},
        },
    }


def _has_repetition(transcript: list) -> bool:
    seen = set()
    for t in transcript:
        if t["speaker"] == "agent" and len(t["text"]) > 20:
            if t["text"] in seen:
                return True
            seen.add(t["text"])
    return False


# ─────────────────────────────────────────────────────────
# CLI (for standalone testing)
# ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Simulate a single call with a given prompt")
    parser.add_argument("--transcript", required=True, help="Path to transcript JSON")
    parser.add_argument("--prompt",     required=True, help="Path to system prompt")
    parser.add_argument("--max-turns",  type=int, default=12)
    args = parser.parse_args()

    with open(args.transcript, encoding="utf-8") as f:
        call = json.load(f)

    system_prompt = load_prompt(args.prompt, call["customer"])
    result = simulate_call(call, system_prompt, args.max_turns)

    print(f"\nSimulated {len(result['transcript'])} turns\n")
    for turn in result["transcript"]:
        speaker = "🤖 Agent" if turn["speaker"] == "agent" else "👤 Customer"
        print(f"{speaker}: {turn['text']}\n")
