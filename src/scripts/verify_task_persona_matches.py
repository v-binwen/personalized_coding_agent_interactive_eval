#!/usr/bin/env python3
from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


REPO_TOP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_TOP))


DEFAULT_RECALL = REPO_TOP / "paper_material/task_persona_pair_recall_top200.json"
DEFAULT_OUT_PREFIX = REPO_TOP / "paper_material/task_persona_pair_verified"
DEFAULT_MODEL = "gpt-5.6-sol"
TRANSIENT_NETWORK_ERRORS = (
    ConnectionError,
    TimeoutError,
    urllib.error.URLError,
    http.client.RemoteDisconnected,
    ssl.SSLError,
)


VERIFY_SYSTEM = """You verify whether simulated software-user personas are realistic matches for software engineering tasks.

Your only goal: decide which candidate personas are people who would plausibly encounter, own, request, or be assigned this task in their real work.

Do not select a persona merely because they would be a strict evaluator, like tests, distrust agents, want explanations, or have generic coding experience. Those are evaluation preferences, not encounter likelihood.

Prefer concrete occupational fit:
- repo/product domain, role family, primary domain, primary ecosystem, seniority, and work context.
- A match should be something this person might naturally file, debug, implement, review, or ask a coding agent to handle at work.
- If the task is a library/framework internals issue, prefer maintainers/users with the relevant engineering domain, not generic product/user personas.
- Do not use coding_expertise or repo_expertise as positive or negative evidence. Low coding/repo expertise does not make a persona less likely to encounter a task at work; high coding/repo expertise does not make a persona more likely.
- Do not use language_expertise, preferred_language, maintenance_orientation, or task_type_preference as positive or negative evidence. They describe how the user may interact, not whether their job would expose them to the task.
- If all candidates are weak, return no matches.

Return STRICT JSON only. No markdown, no prose outside JSON."""


def compact_text(text: str, limit: int) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit].rstrip() + "..."


def read(path: Path, limit: int = 6000) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")[:limit]


def task_detail(task: dict[str, Any]) -> dict[str, Any]:
    raw_path = Path(task.get("raw_path") or "")
    instruction = read(raw_path / "instruction.md", 5000) if raw_path.exists() else ""
    return {
        "task_id": task.get("task_id"),
        "source": task.get("source"),
        "repo": task.get("repo"),
        "language": task.get("language"),
        "category": task.get("category"),
        "task_kind": task.get("task_kind"),
        "tags": task.get("tags") or [],
        "instruction_preview": task.get("instruction_preview"),
        "instruction": compact_text(instruction, 5000),
    }


PERSONA_FIELDS = [
    "persona_id",
    "occupation",
    "role_family",
    "seniority",
    "years_of_experience",
    "primary_domain",
    "primary_ecosystem",
    "work_context",
    "repository_scale_experience",
    "education",
    "region",
]


def candidate_detail(candidate: dict[str, Any], rank: int) -> dict[str, Any]:
    persona = candidate.get("persona") or {}
    rule_reasons = candidate.get("likelihood_reasons") or candidate.get("match_reasons") or []
    rule_reasons = [
        reason
        for reason in rule_reasons
        if not any(
            phrase in reason.lower()
            for phrase in [
                "coding expertise",
                "repo expertise",
                "language matches",
                "language expertise",
                "preferred language",
                "task type preference",
                "maintenance/debugging orientation",
                "feature-development orientation",
                "balanced maintenance orientation",
            ]
        )
    ]
    return {
        "candidate_rank": rank,
        "rule_score": candidate.get("match_score"),
        "rule_likelihood_score": candidate.get("likelihood_score"),
        "rule_reasons": rule_reasons,
        "persona": {field: persona.get(field) for field in PERSONA_FIELDS if field in persona},
    }


def build_user_prompt(pair: dict[str, Any], max_candidates: int) -> str:
    task = task_detail(pair["task"])
    candidates = [
        candidate_detail(candidate, rank)
        for rank, candidate in enumerate((pair.get("top_personas") or [])[:max_candidates], 1)
    ]
    payload = {
        "task": task,
        "candidate_personas": candidates,
        "decision_schema": {
            "task_id": task["task_id"],
            "matches": [
                {
                    "persona_id": "string",
                    "decision": "strong|plausible|weak",
                    "reason": "one concise sentence grounded in work/domain fit",
                    "likely_work_scenario": "one concise sentence",
                }
            ],
            "rejected_count": "integer",
            "no_match_reason": "string; non-empty only when matches is empty",
        },
    }
    return (
        "Choose up to the best matching personas from the candidates. "
        "Return no matches if none would realistically encounter this task at work. "
        "Only use candidate persona_ids from the input. Treat rule_score as recall guidance, not ground truth.\n\n"
        + json.dumps(payload, ensure_ascii=False, indent=2)
    )


def call_capi(model: str, system: str, user: str, max_tokens: int, timeout: int) -> str:
    from src.config import CAPI_BASE_URL, copilot_token

    if model.startswith("copilot:"):
        return call_copilot_cli(model.split(":", 1)[1] or "auto", system, user, timeout)
    if model.startswith("responses:"):
        return call_capi_responses(model.split(":", 1)[1] or "auto", system, user, max_tokens, timeout)
    if model.startswith("capi-responses:"):
        return call_capi_responses(model.split(":", 1)[1] or "auto", system, user, max_tokens, timeout)
    if model.startswith("azure-responses:"):
        return call_azure_responses(model.split(":", 1)[1] or "gpt-5", system, user, max_tokens, timeout)

    url = f"{CAPI_BASE_URL}/v1/messages"
    headers = {
        "Authorization": f"Bearer {copilot_token()}",
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    payload = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        data = post_json_with_retries(req, timeout, "CAPI")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"CAPI HTTP {exc.code}: {body[:1200]}") from exc
    blocks = data.get("content") or []
    return "".join(block.get("text", "") for block in blocks if block.get("type") == "text")


def post_json_with_retries(
    req: urllib.request.Request,
    timeout: int,
    label: str,
    *,
    attempts: int = 4,
) -> dict[str, Any]:
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError:
            raise
        except TRANSIENT_NETWORK_ERRORS as exc:
            if attempt >= attempts:
                raise
            delay = min(30, 2 ** (attempt - 1))
            print(
                f"{label} transient network error on attempt {attempt}/{attempts}: "
                f"{type(exc).__name__}; retrying in {delay}s",
                file=sys.stderr,
            )
            time.sleep(delay)
    raise RuntimeError(f"{label} request failed after {attempts} attempts")


def responses_output_text(data: dict[str, Any]) -> str:
    if isinstance(data.get("output_text"), str) and data["output_text"]:
        return data["output_text"]
    chunks: list[str] = []
    for item in data.get("output") or []:
        if not isinstance(item, dict):
            continue
        for content in item.get("content") or []:
            if not isinstance(content, dict):
                continue
            text = content.get("text")
            if isinstance(text, str):
                chunks.append(text)
    return "".join(chunks)


def post_responses(
    url: str,
    headers: dict[str, str],
    model: str,
    system: str,
    user: str,
    max_tokens: int,
    timeout: int,
) -> str:
    payload = {
        "model": model,
        "instructions": system,
        "input": user,
        "max_output_tokens": max_tokens,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        data = post_json_with_retries(req, timeout, "Responses API")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Responses HTTP {exc.code}: {body[:1200]}") from exc
    text = responses_output_text(data)
    if not text:
        raise RuntimeError(f"Responses API returned no output text: {json.dumps(data)[:1200]}")
    return text


def call_capi_responses(model: str, system: str, user: str, max_tokens: int, timeout: int) -> str:
    from src.config import CAPI_BASE_URL, copilot_token

    url = f"{CAPI_BASE_URL.rstrip('/')}/v1/responses"
    headers = {
        "Authorization": f"Bearer {copilot_token()}",
        "content-type": "application/json",
    }
    return post_responses(url, headers, model, system, user, max_tokens, timeout)


def call_azure_responses(model: str, system: str, user: str, max_tokens: int, timeout: int) -> str:
    from src.config import AZURE_BASE_URL, azure_api_key

    url = f"{AZURE_BASE_URL.rstrip('/')}/responses"
    key = azure_api_key()
    headers = {
        "Authorization": f"Bearer {key}",
        "content-type": "application/json",
    }
    try:
        return post_responses(url, headers, model, system, user, max_tokens, timeout)
    except RuntimeError as exc:
        if "HTTP 401" not in str(exc) and "HTTP 403" not in str(exc):
            raise
    headers = {
        "api-key": key,
        "content-type": "application/json",
    }
    return post_responses(url, headers, model, system, user, max_tokens, timeout)


def call_copilot_cli(model: str, system: str, user: str, timeout: int) -> str:
    from src.config import copilot_token

    token = copilot_token()
    env = os.environ.copy()
    env.setdefault("COPILOT_AUTO_UPDATE", "false")
    env["COPILOT_GITHUB_TOKEN"] = token
    env["GH_TOKEN"] = token
    env["GITHUB_TOKEN"] = token
    prompt = (
        "SYSTEM INSTRUCTION:\n"
        f"{system}\n\n"
        "USER PROMPT:\n"
        f"{user}\n\n"
        "Return only the strict JSON object requested above."
    )
    cmd = [
        "copilot",
        "-p",
        prompt,
        "--model",
        model,
        "--output-format",
        "json",
        "--silent",
        "--no-custom-instructions",
        "--no-ask-user",
    ]
    proc = subprocess.run(cmd, text=True, capture_output=True, env=env, timeout=timeout)
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"copilot verifier failed ({proc.returncode}): {msg[:1200]}")
    content = ""
    for raw in proc.stdout.splitlines():
        raw = raw.strip()
        if not raw.startswith("{"):
            continue
        try:
            event = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "assistant.message":
            content = event.get("data", {}).get("content", "") or content
    return content or proc.stdout.strip()


def parse_json_object(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start >= 0 and end > start:
            return json.loads(stripped[start : end + 1])
        raise


def validate_result(result: dict[str, Any], pair: dict[str, Any]) -> dict[str, Any]:
    task_id = pair["task"]["task_id"]
    allowed = {
        ((candidate.get("persona") or {}).get("persona_id"))
        for candidate in pair.get("top_personas") or []
    }
    allowed.discard(None)
    matches = result.get("matches") or []
    if not isinstance(matches, list):
        matches = []
    clean_matches = []
    seen: set[str] = set()
    for match in matches:
        if not isinstance(match, dict):
            continue
        pid = match.get("persona_id")
        if pid not in allowed or pid in seen:
            continue
        seen.add(pid)
        decision = match.get("decision")
        if decision not in {"strong", "plausible", "weak"}:
            decision = "plausible"
        clean_matches.append(
            {
                "persona_id": pid,
                "decision": decision,
                "reason": compact_text(str(match.get("reason") or ""), 300),
                "likely_work_scenario": compact_text(str(match.get("likely_work_scenario") or ""), 300),
            }
        )
    return {
        "task_id": task_id,
        "matches": clean_matches,
        "rejected_count": int(result.get("rejected_count") or max(0, len(allowed) - len(clean_matches))),
        "no_match_reason": compact_text(str(result.get("no_match_reason") or ""), 400) if not clean_matches else "",
    }


def load_existing(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    out: dict[str, dict[str, Any]] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        task_id = row.get("task_id")
        if task_id:
            out[task_id] = row
    return out


def write_summary(results: list[dict[str, Any]], out_prefix: Path, metadata: dict[str, Any]) -> None:
    out_json = out_prefix.with_suffix(".json")
    out_md = out_prefix.with_suffix(".md")
    payload = {**metadata, "results": results}
    out_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    matched = [row for row in results if row.get("matches")]
    empty = [row for row in results if not row.get("matches")]
    lines = [
        "# CAPI-Verified Task-Persona Matches",
        "",
        f"- Tasks verified: `{len(results)}`",
        f"- Tasks with at least one match: `{len(matched)}`",
        f"- Tasks with no acceptable persona: `{len(empty)}`",
        f"- Model: `{metadata['model']}`",
        f"- Recall file: `{metadata['recall_path']}`",
        "",
        "## Sample Results",
        "",
        "| Task | Match count | Top verified personas |",
        "|---|---:|---|",
    ]
    for row in results[:50]:
        top = "; ".join(
            f"`{m['persona_id']}` ({m['decision']}): {m['reason']}" for m in row.get("matches", [])[:3]
        )
        if not top:
            top = f"No match: {row.get('no_match_reason', '')}"
        lines.append(f"| `{row['task_id']}` | {len(row.get('matches') or [])} | {top} |")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_args(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--recall", type=Path, default=DEFAULT_RECALL)
    ap.add_argument("--out-prefix", type=Path, default=DEFAULT_OUT_PREFIX)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--max-candidates", type=int, default=200)
    ap.add_argument("--max-tasks", type=int, default=0, help="0 means all tasks")
    ap.add_argument("--task-id", action="append", default=[], help="Verify only this task id; can repeat")
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--sleep", type=float, default=0.0)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="Build prompts and write preview metadata; do not call CAPI")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    recall_path = args.recall if args.recall.is_absolute() else REPO_TOP / args.recall
    out_prefix = args.out_prefix if args.out_prefix.is_absolute() else REPO_TOP / args.out_prefix
    out_prefix.parent.mkdir(parents=True, exist_ok=True)
    out_jsonl = out_prefix.with_suffix(".jsonl")

    data = json.loads(recall_path.read_text(encoding="utf-8"))
    pairs = data.get("pairs") or []
    if args.task_id:
        wanted = set(args.task_id)
        pairs = [pair for pair in pairs if pair.get("task", {}).get("task_id") in wanted]
    if args.max_tasks:
        pairs = pairs[: args.max_tasks]

    existing = load_existing(out_jsonl) if args.resume else {}
    results: list[dict[str, Any]] = []
    if existing:
        results.extend(existing.values())

    metadata = {
        "model": args.model,
        "recall_path": str(recall_path.relative_to(REPO_TOP) if recall_path.is_relative_to(REPO_TOP) else recall_path),
        "max_candidates": args.max_candidates,
        "dry_run": args.dry_run,
        "system_prompt": VERIFY_SYSTEM,
    }

    for index, pair in enumerate(pairs, 1):
        task_id = pair["task"]["task_id"]
        if task_id in existing:
            print(f"skip existing {task_id}")
            continue
        prompt = build_user_prompt(pair, args.max_candidates)
        if args.dry_run:
            row = {
                "task_id": task_id,
                "matches": [],
                "rejected_count": min(args.max_candidates, len(pair.get("top_personas") or [])),
                "no_match_reason": "dry-run: CAPI not called",
                "prompt_preview": prompt[:2000],
            }
        else:
            print(f"verify {index}/{len(pairs)} {task_id}", flush=True)
            text = call_capi(args.model, VERIFY_SYSTEM, prompt, args.max_tokens, args.timeout)
            parsed = parse_json_object(text)
            row = validate_result(parsed, pair)
            row["raw_model_text"] = text
        with out_jsonl.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        results.append(row)
        if args.sleep and not args.dry_run:
            time.sleep(args.sleep)

    results_by_task = {row["task_id"]: row for row in results}
    ordered = [results_by_task[pair["task"]["task_id"]] for pair in pairs if pair["task"]["task_id"] in results_by_task]
    write_summary(ordered, out_prefix, metadata)
    print(f"wrote {out_jsonl.relative_to(REPO_TOP)}")
    print(f"wrote {out_prefix.with_suffix('.json').relative_to(REPO_TOP)}")
    print(f"wrote {out_prefix.with_suffix('.md').relative_to(REPO_TOP)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
