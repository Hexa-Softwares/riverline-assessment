"""
pipeline/run_pipeline.py
-------------------------
Main entry point for the prompt evaluation pipeline.

USAGE:

  Evaluate a single prompt:
    python pipeline/run_pipeline.py --prompt system-prompt.md --transcripts transcripts/

  Compare two prompts (original vs fixed):
    python pipeline/run_pipeline.py \\
      --prompt system-prompt.md \\
      --compare system-prompt-fixed.md \\
      --transcripts transcripts/

  Score original transcripts only (no API needed):
    python pipeline/run_pipeline.py --score-only --transcripts transcripts/

HOW IT WORKS:
  1. simulator.py  — takes customer messages, feeds to Claude with your prompt,
                     collects Claude's responses as the simulated agent
  2. evaluator.py  — scores the simulated conversation 0-100
  3. report_generator.py — produces markdown report of results

OUTPUT:
  results/pipeline_report.md
  results/prompt_comparison.md   (when --compare is used)
  results/transcript_scores.json
"""

import os
import sys
import json
import argparse
from datetime import datetime
from pathlib import Path

# Add pipeline folder to path so imports work regardless of where you run from
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from evaluator        import evaluate_call, evaluate_folder, save_results, load_call
from simulator        import simulate_call, load_prompt
from report_generator import generate_pipeline_report, generate_comparison_report

RESULTS_DIR = Path(__file__).parent.parent / "results"


# ─────────────────────────────────────────────────────────
# PIPELINE RUNNER
# ─────────────────────────────────────────────────────────

def run_evaluation(prompt_path: str, transcripts_path: str, max_turns: int = 12) -> list:
    """
    Full pipeline: simulate every transcript with the given prompt,
    then score each simulated conversation.

    Returns a list of evaluation result dicts.
    """
    transcript_files = sorted([
        os.path.join(transcripts_path, f)
        for f in os.listdir(transcripts_path)
        if f.endswith(".json")
    ])

    if not transcript_files:
        print(f"ERROR: No JSON files found in {transcripts_path}")
        sys.exit(1)

    results = []

    for file_path in transcript_files:
        call_id = os.path.basename(file_path).replace(".json", "")
        print(f"  ▶ {call_id}...", end=" ", flush=True)

        try:
            calls = load_call(file_path)
            for call in calls:
                # Step 1: simulate
                system_prompt = load_prompt(prompt_path, call["customer"])
                simulated     = simulate_call(call, system_prompt, max_turns)

                # Step 2: score the simulation
                result = evaluate_call(simulated)

                # Keep original call_id (without _sim suffix) for readability
                result["call_id"]       = call.get("call_id", call_id)
                result["customer_name"] = call["customer"].get("name", "Unknown")

                results.append(result)
                verdict = "✅" if result["verdict"] == "good" else "❌"
                print(f"{verdict} {result['score']}/100")

        except Exception as e:
            print(f"⚠ error: {e}")

    return results


# ─────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Evaluate a system prompt against call transcripts",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--prompt",      help="System prompt file to evaluate")
    parser.add_argument("--compare",     help="Second prompt to compare against")
    parser.add_argument("--transcripts", default="transcripts/", help="Transcripts folder")
    parser.add_argument("--score-only",  action="store_true",
                        help="Score original transcripts only (no API/simulation needed)")
    parser.add_argument("--max-turns",   type=int, default=12,
                        help="Max customer turns to simulate per call (default: 12)")
    args = parser.parse_args()

    if not args.prompt and not args.score_only:
        parser.error("Specify --prompt or use --score-only to score original transcripts")

    RESULTS_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # ── MODE 1: Score original transcripts only (no API) ─
    if args.score_only:
        print(f"\n📊 Scoring original transcripts (no simulation)...")
        results = evaluate_folder(args.transcripts)

        scores_path = RESULTS_DIR / "transcript_scores.json"
        save_results(results, str(scores_path))

        good = sum(1 for r in results.values() if r["verdict"] == "good")
        avg  = sum(r["score"] for r in results.values()) / len(results)
        print(f"\n✅ Done: {good}/{len(results)} good | avg {avg:.1f}/100")
        print(f"   Scores → {scores_path}")
        return

    # ── MODE 2: Compare two prompts ───────────────────────
    if args.compare:
        print(f"\n🔬 COMPARING PROMPTS")
        print(f"   A (original) : {args.prompt}")
        print(f"   B (fixed)    : {args.compare}")
        print(f"   Transcripts  : {args.transcripts}")

        print(f"\n── Evaluating Prompt A ──")
        results_a = run_evaluation(args.prompt, args.transcripts, args.max_turns)

        print(f"\n── Evaluating Prompt B ──")
        results_b = run_evaluation(args.compare, args.transcripts, args.max_turns)

        # Save scores
        scores_path = RESULTS_DIR / "transcript_scores.json"
        save_results(
            {r["call_id"]: r for r in results_a},
            str(scores_path)
        )

        # Generate comparison report
        report = generate_comparison_report(
            prompt_a_name=Path(args.prompt).name,
            results_a=results_a,
            prompt_b_name=Path(args.compare).name,
            results_b=results_b,
        )
        report_path = RESULTS_DIR / "prompt_comparison.md"
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(report)

        # Also generate individual pipeline report for prompt A
        pipeline_report = generate_pipeline_report(
            prompt_name=Path(args.prompt).name,
            results=results_a,
            transcripts_path=args.transcripts,
        )
        pipeline_path = RESULTS_DIR / "pipeline_report.md"
        with open(pipeline_path, "w", encoding="utf-8") as f:
            f.write(pipeline_report)

        # Print summary
        avg_a  = sum(r["score"] for r in results_a) / len(results_a)
        avg_b  = sum(r["score"] for r in results_b) / len(results_b)
        delta  = avg_b - avg_a
        good_a = sum(1 for r in results_a if r["verdict"] == "good")
        good_b = sum(1 for r in results_b if r["verdict"] == "good")

        print(f"\n{'='*55}")
        print(f"  COMPARISON RESULTS")
        print(f"{'─'*55}")
        print(f"  {Path(args.prompt).name:<30} avg {avg_a:.1f}/100  ({good_a}/{len(results_a)} good)")
        print(f"  {Path(args.compare).name:<30} avg {avg_b:.1f}/100  ({good_b}/{len(results_b)} good)")
        print(f"  Delta: {'+' if delta > 0 else ''}{delta:.1f} points  "
              f"({'IMPROVED ✅' if delta > 0 else 'WORSE ❌' if delta < 0 else 'NO CHANGE'})")
        print(f"{'='*55}")
        print(f"\n  Reports saved:")
        print(f"  → {report_path}")
        print(f"  → {pipeline_path}")
        print(f"  → {scores_path}")

    # ── MODE 3: Single prompt evaluation ──────────────────
    else:
        print(f"\n🔬 EVALUATING PROMPT: {Path(args.prompt).name}")
        print(f"   Transcripts: {args.transcripts}")
        print(f"   Max turns per call: {args.max_turns}")
        print()

        results = run_evaluation(args.prompt, args.transcripts, args.max_turns)

        # Save scores
        scores_path = RESULTS_DIR / "transcript_scores.json"
        save_results(
            {r["call_id"]: r for r in results},
            str(scores_path)
        )

        # Generate report
        report = generate_pipeline_report(
            prompt_name=Path(args.prompt).name,
            results=results,
            transcripts_path=args.transcripts,
        )
        report_path = RESULTS_DIR / "pipeline_report.md"
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(report)

        # Print summary
        good = sum(1 for r in results if r["verdict"] == "good")
        avg  = sum(r["score"] for r in results) / len(results)

        print(f"\n{'='*55}")
        print(f"  RESULTS: {good}/{len(results)} good | avg {avg:.1f}/100")
        print(f"{'='*55}")
        print(f"\n  Reports saved:")
        print(f"  → {report_path}")
        print(f"  → {scores_path}")


if __name__ == "__main__":
    main()
