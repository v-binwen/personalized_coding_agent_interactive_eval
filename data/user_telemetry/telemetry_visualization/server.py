#!/usr/bin/env python3

import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse


ROOT = Path(__file__).resolve().parent
EXPORT_DIR = ROOT.parent / "exports"
STATIC_FILES = {"/": "event_viewer.html", "/events": "event_viewer.html", "/overview": "index.html"}
TABLE_PATTERNS = {
    "restricted": "copilot_cli_v0_restricted_telemetry_20k_*.jsonl",
    "main": "copilot_cli_v0_telemetry_20k_*.jsonl",
}
IDENTIFIER_FIELDS = {"id", "session_id", "copilot_tracking_id", "model_call_id"}
SAFE_DYNAMIC_FIELDS = {
    "result_type", "tool_name", "is_mcp_tool", "is_custom_agent", "has_tool_requests",
    "has_attachments", "initiator", "agent_mode", "source", "delivery", "phase",
}
SUMMARY_FIELDS = ("tool_name", "result_type", "model", "initiator", "phase", "source", "delivery")


def event_time(row: dict[str, Any]) -> str:
    return str(row.get("created_at") or row.get("timestamp") or "")


def event_summary(row: dict[str, Any]) -> str:
    properties = row.get("properties")
    if not isinstance(properties, dict):
        return ""
    parts = [f"{field}={properties[field]}" for field in SUMMARY_FIELDS if properties.get(field)]
    content = properties.get("content")
    if isinstance(content, str):
        parts.append(f"content={len(content)} chars")
    arguments = properties.get("arguments")
    if isinstance(arguments, str):
        parts.append(f"arguments={len(arguments)} chars")
    result = properties.get("result")
    if isinstance(result, str):
        parts.append(f"result={len(result)} chars")
    return " · ".join(parts[:4])


def redact_dynamic(value: Any, key: str = "") -> Any:
    if isinstance(value, dict):
        return {child_key: redact_dynamic(child, child_key) for child_key, child in value.items()}
    if isinstance(value, list):
        return [redact_dynamic(child, key) for child in value]
    if isinstance(value, str) and key not in SAFE_DYNAMIC_FIELDS:
        return f"<redacted:{len(value)} chars>"
    return value


def redact_row(row: dict[str, Any]) -> dict[str, Any]:
    redacted: dict[str, Any] = {}
    for field, value in row.items():
        if field in IDENTIFIER_FIELDS or field == "exp_assignment_context":
            redacted[field] = "<redacted>" if value else value
        elif field in {"properties", "features", "client"}:
            redacted[field] = redact_dynamic(value)
        else:
            redacted[field] = value
    return redacted


class TelemetryIndex:
    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []
        self.session_events: dict[str, list[int]] = defaultdict(list)
        self.kind_counts: Counter[str] = Counter()
        self.table_counts: Counter[str] = Counter()
        self.prompt_capture: Counter[str] = Counter()
        self.paths: dict[str, Path] = {}
        self._build()

    def _build(self) -> None:
        for table, pattern in TABLE_PATTERNS.items():
            matches = sorted(EXPORT_DIR.glob(pattern))
            if not matches:
                raise FileNotFoundError(f"No export matched {pattern}")
            path = matches[-1]
            self.paths[table] = path
            with path.open("rb") as stream:
                while True:
                    offset = stream.tell()
                    line = stream.readline()
                    if not line:
                        break
                    row = json.loads(line)
                    record_index = len(self.records)
                    session_id = str(row.get("session_id") or "")
                    record = {
                        "index": record_index,
                        "table": table,
                        "offset": offset,
                        "time": event_time(row),
                        "kind": str(row.get("kind") or "unknown"),
                        "sessionId": session_id,
                        "modelCallId": str(row.get("model_call_id") or ""),
                        "summary": event_summary(row),
                    }
                    self.records.append(record)
                    if session_id:
                        self.session_events[session_id].append(record_index)
                    self.kind_counts[record["kind"]] += 1
                    self.table_counts[table] += 1
                    properties = row.get("properties") if isinstance(row.get("properties"), dict) else {}
                    if record["kind"] == "user_message":
                        self.prompt_capture["userEvents"] += 1
                        if properties.get("content"):
                            self.prompt_capture["userContent"] += 1
                    elif record["kind"] == "assistant_message":
                        self.prompt_capture["assistantEvents"] += 1
                        if properties.get("content"):
                            self.prompt_capture["assistantContent"] += 1
                    elif record["kind"] == "tool_call_executed":
                        self.prompt_capture["toolEvents"] += 1
                        if properties.get("arguments"):
                            self.prompt_capture["toolArguments"] += 1
                        if properties.get("result"):
                            self.prompt_capture["toolResults"] += 1

        self.records.sort(key=lambda record: (record["time"], record["index"]))
        for record_index, record in enumerate(self.records):
            record["index"] = record_index
        self.session_events.clear()
        for record in self.records:
            if record["sessionId"]:
                self.session_events[record["sessionId"]].append(record["index"])

    def read_row(self, record: dict[str, Any]) -> dict[str, Any]:
        with self.paths[record["table"]].open("rb") as stream:
            stream.seek(record["offset"])
            return json.loads(stream.readline())

    def status(self) -> dict[str, Any]:
        return {
            "events": len(self.records),
            "sessions": len(self.session_events),
            "tables": dict(self.table_counts),
            "kinds": self.kind_counts.most_common(),
            "sources": {table: path.name for table, path in self.paths.items()},
            "promptCapture": {
                **self.prompt_capture,
                "explicitSystemPrompt": 0,
                "note": "No system_prompt or system_message field exists in either local export.",
            },
        }

    def sessions(self, query: str, page: int, page_size: int) -> dict[str, Any]:
        normalized_query = query.casefold()
        rows = []
        for session_id, event_indexes in self.session_events.items():
            if normalized_query and normalized_query not in session_id.casefold():
                continue
            events = [self.records[index] for index in event_indexes]
            rows.append({
                "sessionId": session_id,
                "events": len(events),
                "firstTime": events[0]["time"],
                "lastTime": events[-1]["time"],
                "tables": sorted({event["table"] for event in events}),
                "kinds": Counter(event["kind"] for event in events).most_common(5),
            })
        rows.sort(key=lambda row: (row["lastTime"], row["events"]), reverse=True)
        start = (page - 1) * page_size
        return {"total": len(rows), "page": page, "pageSize": page_size, "items": rows[start:start + page_size]}

    def events(self, table: str, kind: str, session_id: str, page: int, page_size: int) -> dict[str, Any]:
        if session_id:
            candidates = [self.records[index] for index in self.session_events.get(session_id, [])]
        else:
            candidates = self.records
        filtered = [
            record for record in candidates
            if (not table or record["table"] == table) and (not kind or record["kind"] == kind)
        ]
        start = (page - 1) * page_size
        return {"total": len(filtered), "page": page, "pageSize": page_size, "items": filtered[start:start + page_size]}

    def event(self, index: int, reveal_raw: bool) -> dict[str, Any]:
        if index < 0 or index >= len(self.records):
            raise IndexError(index)
        record = self.records[index]
        row = self.read_row(record)
        return {"summary": record, "raw": reveal_raw, "data": row if reveal_raw else redact_row(row)}


class TelemetryHandler(BaseHTTPRequestHandler):
    index: TelemetryIndex

    def log_message(self, format_string: str, *args: object) -> None:
        print(f"{self.address_string()} - {format_string % args}")

    def send_json(self, payload: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_static(self, filename: str) -> None:
        path = ROOT / filename
        if not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        body = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    @staticmethod
    def positive_int(params: dict[str, list[str]], name: str, default: int, maximum: int) -> int:
        try:
            return min(max(int(params.get(name, [str(default)])[0]), 1), maximum)
        except ValueError:
            return default

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        try:
            if parsed.path in STATIC_FILES:
                self.send_static(STATIC_FILES[parsed.path])
            elif parsed.path == "/api/status":
                self.send_json(self.index.status())
            elif parsed.path == "/api/sessions":
                self.send_json(self.index.sessions(
                    params.get("q", [""])[0],
                    self.positive_int(params, "page", 1, 100_000),
                    self.positive_int(params, "pageSize", 50, 200),
                ))
            elif parsed.path == "/api/events":
                self.send_json(self.index.events(
                    params.get("table", [""])[0],
                    params.get("kind", [""])[0],
                    params.get("session", [""])[0],
                    self.positive_int(params, "page", 1, 100_000),
                    self.positive_int(params, "pageSize", 100, 500),
                ))
            elif parsed.path == "/api/event":
                event_index = int(params.get("index", ["-1"])[0])
                reveal_raw = params.get("raw", ["0"])[0] == "1"
                self.send_json(self.index.event(event_index, reveal_raw))
            else:
                self.send_error(HTTPStatus.NOT_FOUND)
        except (IndexError, ValueError):
            self.send_json({"error": "Invalid request"}, HTTPStatus.BAD_REQUEST)


def main() -> None:
    parser = argparse.ArgumentParser(description="Browse local Copilot CLI telemetry")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    print("Indexing local telemetry exports...")
    TelemetryHandler.index = TelemetryIndex()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), TelemetryHandler)
    print(f"Telemetry viewer: http://127.0.0.1:{args.port}/")
    print("Raw restricted values are available only through the explicit viewer toggle.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()