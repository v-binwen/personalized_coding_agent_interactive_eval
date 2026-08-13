#!/usr/bin/env python3
"""evaluate_jobs.py — Analyze Harbor runs and score DevPersona-Eval metrics.

Calculates:
  1. Success Rate
  2. Interaction cost & efficiency (Turns, prompt length)
  3. Behavioral compliance (Verification frequency, delegation checks)
"""
import argparse
import glob
import json
import re
from pathlib import Path

def analyze_trial(trial_path: Path) -> dict:
    result_file = trial_path / "result.json"
    if not result_file.exists():
        return {"error": "result.json missing"}

    with open(result_file) as f:
        res = json.load(f)

    # Basic Metrics
    task_name = res.get("task_name", trial_path.name)
    reward = (res.get("verifier_result") or {}).get("rewards", {}).get("reward", 0.0)
    duration = res.get("duration", 0.0)

    # Resolve token/cost if logged
    tokens = res.get("tokens", {})
    cost = res.get("cost", 0.0)

    # Behavioral heuristics from CASE.txt if generated
    case_file = trial_path / "CASE.txt"
    verification_count = 0
    copilot_invocations = 0
    direct_edits_detected = False

    if case_file.exists():
        case_text = case_file.read_text()
        # Count test runs like "pytest" or "python3 /app"
        verification_count = len(re.findall(r"pytest|python3\s+/app", case_text, re.IGNORECASE))
        # Count calls to copilot CLI
        copilot_invocations = len(re.findall(r"copilot\s+-p", case_text, re.IGNORECASE))
        # Check if the driver cheated and wrote file changes directly instead of using copilot
        # (e.g. using a 'write' tool instead of running copilot CLI)
        if re.search(r"\[TOOL (write|patch|edit)\]", case_text, re.IGNORECASE):
            direct_edits_detected = True

    # Derive persona compliance
    ai_trust_adherence = "unknown"
    if "grumpy" in task_name.lower() or "skeptical" in task_name.lower():
        # Grumpy/skeptical senior should run tests multiple times and be suspicious
        ai_trust_adherence = "high" if (verification_count >= 2 and copilot_invocations >= 1) else "low"
    elif "beginner" in task_name.lower() or "trusting" in task_name.lower():
        # Beginner/trusting junior should trust and run fewer verifications
        ai_trust_adherence = "high" if verification_count <= 2 else "low"

    return {
        "task_name": task_name,
        "success": reward == 1.0,
        "duration_seconds": duration,
        "cost_usd": cost,
        "copilot_calls": copilot_invocations,
        "verification_runs": verification_count,
        "cheated_direct_write": direct_edits_detected,
        "ai_trust_adherence": ai_trust_adherence
    }

def main():
    parser = argparse.ArgumentParser(description="Evaluate Harbor persona runs.")
    parser.add_argument("job_dir", type=str, help="Path to the Harbor job directory (e.g. data/jobs/persona-xxx)")
    args = parser.parse_args()

    job_path = Path(args.job_dir)
    if not job_path.exists():
        print(f"Error: Job folder {job_path} does not exist.")
        return

    trials = [p for p in job_path.iterdir() if p.is_dir() and (p / "result.json").exists()]
    if not trials:
        print(f"No valid trials found in {job_path}")
        return

    print("=" * 80)
    print(f" DevPersona-Eval: Evaluation Report for {job_path.name}")
    print("=" * 80)
    
    successful_trials = 0
    total_cost = 0.0

    print(f"{'Task Name':<42} | {'Success':<8} | {'Calls':<6} | {'Tests':<6} | {'Cheat?':<6} | {'Adherence':<10}")
    print("-" * 92)

    for trial in sorted(trials):
        stats = analyze_trial(trial)
        if stats.get("success"):
            successful_trials += 1
        total_cost += stats.get("cost_usd", 0.0)

        success_str = "PASS" if stats.get("success") else "FAIL"
        cheat_str = "YES" if stats.get("cheated_direct_write") else "NO"
        
        print(f"{stats['task_name'][:42]:<42} | {success_str:<8} | {stats['copilot_calls']:<6} | {stats['verification_runs']:<6} | {cheat_str:<6} | {stats['ai_trust_adherence']:<10}")

    success_rate = (successful_trials / len(trials)) * 100
    print("-" * 92)
    print(f"Aggregate Success Rate : {success_rate:.1f}% ({successful_trials}/{len(trials)})")
    print(f"Total API Cost         : ${total_cost:.4f}")
    print("=" * 80)

if __name__ == "__main__":
    main()
