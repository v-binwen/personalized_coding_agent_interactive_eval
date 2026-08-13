#!/usr/bin/env python3

import argparse
import json
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from azure.kusto.data import KustoClient, KustoConnectionStringBuilder
from azure.kusto.data.exceptions import KustoApiError


CLUSTER = "https://gh-analytics.eastus.kusto.windows.net"
DATABASE = "hydro"
ROOT = Path(__file__).resolve().parent
EXPORTS = ROOT / "exports"


def execute(client: KustoClient, query: str) -> list[dict[str, Any]]:
    response = client.execute(DATABASE, query)
    table = response.primary_results[0]
    columns = [column.column_name for column in table.columns]
    return [dict(zip(columns, row)) for row in table]


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as output:
        for row in rows:
            output.write(json.dumps(row, default=str, ensure_ascii=False) + "\n")


def parse_body(body: Any) -> Any:
    if not isinstance(body, str):
        return body
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return body


def chunks(values: list[str], size: int) -> list[list[str]]:
    return [values[index:index + size] for index in range(0, len(values), size)]


def has_system_content(body: Any) -> bool:
    parsed = parse_body(body)
    if not isinstance(parsed, dict):
        return False
    if parsed.get("system") or parsed.get("instructions"):
        return True
    for field in ("messages", "input"):
        items = parsed.get(field)
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict) and item.get("role") in {"system", "developer"}:
                    return True
    return False


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download complete recent Copilot CLI sessions and their CAPI LLM bodies."
    )
    parser.add_argument("--sessions", type=int, default=100)
    parser.add_argument("--hours", type=int, default=36)
    parser.add_argument(
        "--auth",
        choices=("device", "azure-cli"),
        default="device",
        help="Authentication method (default: device).",
    )
    parser.add_argument(
        "--replace-old",
        action="store_true",
        help="Delete older export files only after the new download passes validation.",
    )
    args = parser.parse_args()
    if args.sessions < 1 or args.sessions > 500:
        raise ValueError("--sessions must be between 1 and 500")
    if args.hours < 1 or args.hours > 47:
        raise ValueError("--hours must be between 1 and 47 because CAPI body retention is about 2 days")

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    staging = EXPORTS / f".staging_complete_{run_id}"
    final_dir = EXPORTS / f"complete_sessions_{run_id}"
    staging.mkdir(parents=True, exist_ok=False)

    if args.auth == "azure-cli":
        kcsb = KustoConnectionStringBuilder.with_az_cli_authentication(CLUSTER)
    else:
        kcsb = KustoConnectionStringBuilder.with_aad_device_authentication(CLUSTER)
    client = KustoClient(kcsb)

    try:
        print("Checking restricted table access...")
        access = execute(
            client,
            f'''let start_time=ago({args.hours}h);
            union
              (copilot_cli_v0_restricted_telemetry
                | where timestamp >= start_time
                | summarize rows=count()
                | extend table="copilot_cli_v0_restricted_telemetry"),
              (copilot_api_v0_restricted_llm_body
                | where timestamp >= start_time
                | where integration_id == "copilot-developer-cli"
                | summarize rows=count()
                | extend table="copilot_api_v0_restricted_llm_body")
            | project table, rows''',
        )
        access_counts = {str(row["table"]): int(row["rows"]) for row in access}
        if any(count == 0 for count in access_counts.values()) or len(access_counts) != 2:
            raise RuntimeError(f"Required recent data is unavailable: {access_counts}")
        print("Access confirmed:", access_counts)

        print("Selecting completed sessions with joinable request bodies...")
        selected = execute(
            client,
            f'''let start_time=ago({args.hours}h);
            let body_ids = copilot_api_v0_restricted_llm_body
              | where timestamp >= start_time
              | where integration_id == "copilot-developer-cli" and type == "CAPI_REQUEST_BODY"
              | distinct github_request_id;
            let joins = copilot_cli_v0_restricted_telemetry
              | where timestamp >= start_time and ['kind'] == "assistant_message"
              | extend github_request_id=tostring(properties.request_id)
              | where isnotempty(github_request_id)
              | join kind=inner body_ids on github_request_id
              | summarize joined_requests=dcount(github_request_id) by session_id;
            copilot_cli_v0_restricted_telemetry
              | where timestamp >= start_time and isnotempty(session_id)
              | summarize
                  first_event=min(timestamp), last_event=max(timestamp), events=count(),
                  starts=countif(['kind'] == "session_start"),
                  shutdowns=countif(['kind'] == "session_shutdown"),
                  user_messages=countif(['kind'] == "user_message"),
                  assistant_messages=countif(['kind'] == "assistant_message"),
                  tool_calls=countif(['kind'] == "tool_call_executed"),
                  request_ids=dcountif(tostring(properties.request_id), ['kind'] == "assistant_message" and isnotempty(tostring(properties.request_id)))
                by session_id
              | where starts > 0 and shutdowns > 0 and user_messages > 0 and assistant_messages > 0 and tool_calls > 0 and request_ids > 0
              | join kind=inner joins on session_id
              | where joined_requests > 0
              | top {args.sessions} by last_event desc
              | project session_id, first_event, last_event, events, user_messages, assistant_messages, tool_calls, request_ids, joined_requests''',
        )
        if not selected:
            raise RuntimeError("No completed sessions with joinable CAPI request bodies were found")
        session_ids = [str(row["session_id"]) for row in selected]
        session_literal = ", ".join(json.dumps(session_id) for session_id in session_ids)
        print(f"Selected {len(session_ids)} complete sessions")

        print("Downloading every restricted CLI event for selected sessions...")
        restricted_rows = execute(
            client,
            f'''copilot_cli_v0_restricted_telemetry
              | where timestamp >= ago({args.hours}h)
              | where session_id in ({session_literal})
              | order by session_id asc, timestamp asc''',
        )

        print("Downloading matching non-restricted CLI projections...")
        main_rows = execute(
            client,
            f'''copilot_cli_v0_telemetry
              | where timestamp >= ago({args.hours}h)
              | where session_id in ({session_literal})
              | order by session_id asc, timestamp asc''',
        )

        print("Downloading matching CAPI request and response bodies in bounded chunks...")
        request_sessions: dict[str, set[str]] = {}
        for row in restricted_rows:
            if row.get("kind") != "assistant_message":
                continue
            properties = row.get("properties")
            if not isinstance(properties, dict):
                continue
            request_id = str(properties.get("request_id") or "")
            session_id = str(row.get("session_id") or "")
            if request_id and session_id:
                request_sessions.setdefault(request_id, set()).add(session_id)

        request_ids = sorted(request_sessions)
        if not request_ids:
            raise RuntimeError("Selected session events contain no assistant request IDs")

        llm_rows: list[dict[str, Any]] = []
        request_chunks = chunks(request_ids, 25)
        for chunk_index, request_chunk in enumerate(request_chunks, start=1):
            request_literal = ", ".join(json.dumps(request_id) for request_id in request_chunk)
            print(f"  CAPI chunk {chunk_index}/{len(request_chunks)} ({len(request_chunk)} request IDs)")
            body_rows = execute(
                client,
                f'''copilot_api_v0_restricted_llm_body
                  | where timestamp >= ago({args.hours}h)
                  | where integration_id == "copilot-developer-cli" and type startswith "CAPI_"
                  | where github_request_id in ({request_literal})
                  | project timestamp, github_request_id, type, body, endpoint, integration_id
                  | order by timestamp asc''',
            )
            for body_row in body_rows:
                request_id = str(body_row.get("github_request_id") or "")
                for session_id in sorted(request_sessions.get(request_id, ())):
                    llm_rows.append({"session_id": session_id, **body_row})
        llm_rows.sort(key=lambda row: (str(row.get("session_id")), str(row.get("timestamp"))))

        restricted_sessions = {str(row.get("session_id")) for row in restricted_rows}
        llm_sessions = {str(row.get("session_id")) for row in llm_rows}
        restricted_kinds = Counter(str(row.get("kind")) for row in restricted_rows)
        request_bodies = [row for row in llm_rows if row.get("type") == "CAPI_REQUEST_BODY"]
        response_bodies = [row for row in llm_rows if row.get("type") == "CAPI_RESPONSE_BODY"]
        system_bodies = sum(has_system_content(row.get("body")) for row in request_bodies)

        required_kinds = {"session_start", "session_shutdown", "user_message", "assistant_message", "tool_call_executed"}
        missing_kinds = sorted(required_kinds - set(restricted_kinds))
        if restricted_sessions != set(session_ids):
            raise RuntimeError("Restricted event download did not include every selected session")
        if llm_sessions != set(session_ids):
            missing = sorted(set(session_ids) - llm_sessions)
            raise RuntimeError(f"LLM body download missed {len(missing)} selected sessions")
        if missing_kinds:
            raise RuntimeError(f"Required event kinds are missing: {missing_kinds}")
        if not request_bodies or not response_bodies:
            raise RuntimeError("CAPI request or response body download is empty")
        if system_bodies == 0:
            raise RuntimeError("No downloaded request body contains a system/developer prompt signal")

        summary = {
            "run_id": run_id,
            "hours": args.hours,
            "selected_sessions": len(session_ids),
            "restricted_events": len(restricted_rows),
            "main_events": len(main_rows),
            "llm_body_rows": len(llm_rows),
            "request_bodies": len(request_bodies),
            "response_bodies": len(response_bodies),
            "request_bodies_with_system_or_developer_content": system_bodies,
            "event_kinds": dict(restricted_kinds),
            "source_recent_counts": access_counts,
        }

        write_jsonl(staging / "copilot_cli_v0_restricted_telemetry.jsonl", restricted_rows)
        write_jsonl(staging / "copilot_cli_v0_telemetry.jsonl", main_rows)
        write_jsonl(staging / "copilot_api_v0_restricted_llm_body.jsonl", llm_rows)
        write_jsonl(staging / "selected_sessions.jsonl", selected)
        (staging / "download_summary.json").write_text(
            json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        staging.rename(final_dir)

        if args.replace_old:
            for child in EXPORTS.iterdir():
                if child == final_dir:
                    continue
                if child.is_dir() and child.name.startswith("complete_sessions_"):
                    shutil.rmtree(child)
                elif child.is_file() and (
                    child.name.startswith("copilot_cli_v0_")
                    or child.name.startswith("download_summary_")
                ):
                    child.unlink()

        print(json.dumps(summary, indent=2))
        print(f"Validated download: {final_dir}")
    except KustoApiError as error:
        shutil.rmtree(staging, ignore_errors=True)
        if "gh.io/bulkhead" in str(error) or "Access to the Table" in str(error):
            raise SystemExit(
                "Restricted telemetry access is not active for this token. Verify that "
                "'Azure - Prod - Copilot - Hydro - Restricted Telemetry' shows ACTIVE "
                "in JIT (not merely selected/submitted), wait 15-30 minutes for propagation, "
                "then authenticate as xiaominli1998@githubazure.com with a new device code. "
                "Existing exports were not changed."
            ) from None
        raise
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


if __name__ == "__main__":
    main()