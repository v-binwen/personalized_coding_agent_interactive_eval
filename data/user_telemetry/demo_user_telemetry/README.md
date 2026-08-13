# Copilot CLI User Telemetry Demo

This folder contains small, sanitized examples of the Copilot CLI telemetry tables that were visible during the verified Hydro query on 2026-07-11 UTC.

## Contents

| File | Source table | Rows | Size |
|---|---|---:|---:|
| `copilot_cli_v0_telemetry.sample.jsonl` | `copilot_cli_v0_telemetry` | 20 | ~117 KB |
| `copilot_cli_v0_restricted_telemetry.sample.jsonl` | `copilot_cli_v0_restricted_telemetry` | 20 | ~111 KB |
| `generate_demo.py` | Reproducible sampler and sanitizer | - | - |

Each line in a `.jsonl` file is one JSON telemetry event.

## Table Details

### `copilot_cli_v0_telemetry`

The primary Copilot CLI telemetry table. It contains event-level operational and usage telemetry such as session lifecycle events, assistant turns, tool execution events, permission prompts, usage summaries, and experiment/configuration context.

The 20-row random demo contains these event kinds:

| Event kind | Demo rows |
|---|---:|
| `tool_call_executed` | 5 |
| `permission_prompt` | 3 |
| `session_usage_info` | 3 |
| `assistant_turn_end` | 2 |
| `assistant_message` | 1 |
| `assistant_turn_start` | 1 |
| `exp_context_fetch` | 1 |
| `first_launch` | 1 |
| `memory_tool` | 1 |
| `memory_usage` | 1 |
| `model_resolution_info` | 1 |

### `copilot_cli_v0_restricted_telemetry`

The restricted companion table. Its top-level schema matches the primary table, but its event-specific dynamic fields may contain more sensitive or restricted detail. Access requires the approved GitHub Azure JIT role.

The 20-row random demo contains these event kinds:

| Event kind | Demo rows |
|---|---:|
| `assistant_usage` | 4 |
| `tool_call_executed` | 4 |
| `permission_prompt` | 3 |
| `exp_context_fetch` | 2 |
| `assistant_turn_end` | 1 |
| `assistant_turn_start` | 1 |
| `model_resolution_info` | 1 |
| `session_idle` | 1 |
| `session_start` | 1 |
| `session_usage_info` | 1 |
| `user_message` | 1 |

## Shared Top-Level Schema

Both visible tables have the following top-level fields:

| Field | Observed type | Description |
|---|---|---|
| `id` | string | Event record identifier. Replaced with a demo identifier. |
| `timestamp` | datetime string | Hydro/Kusto ingestion timestamp. Redacted in this tracked demo. |
| `created_at` | datetime string | Client-side event creation time. Redacted in this tracked demo. |
| `session_id` | string | Session identifier. Replaced with a demo identifier. |
| `copilot_tracking_id` | string | User-level analytics tracking identifier. Replaced with a demo identifier. |
| `model_call_id` | string | Link to the model call associated with the event, when present. Replaced with a demo identifier. |
| `kind` | string | Event type, for example `session_start` or `tool_call_executed`. |
| `properties` | object | Event-specific key/value fields. Keys and shape are retained; string values are redacted. |
| `metrics` | object | Event-specific numeric measurements such as duration, counts, tokens, or resource usage. |
| `features` | object | Feature flags, experiment assignments, CLI options, and configuration state. Keys are retained; string values are redacted. |
| `exp_assignment_context` | string | Raw experimentation assignment context. Redacted. |
| `client` | object | Client metadata such as CLI/platform/configuration fields. Keys are retained; string values are redacted. |
| `type_url` | string | Hydro schema type URL. |
| `site` | string | Hydro site identifier. |
| `kafka_timestamp` | datetime string | Kafka event timestamp. Redacted in this tracked demo. |
| `kafka_cluster` | string | Kafka cluster metadata. |
| `kafka_topic` | string | Kafka topic metadata. |
| `kafka_partition` / `kafka_offset` | integer | Kafka location metadata for the event. |

Dynamic fields vary by `kind`. Observed metric keys include durations, token counts, tool counts, response sizes, file/line changes, memory/process usage, and entitlement/quota measurements. Observed feature keys include CLI flags, configuration settings, experiment flags, and feature rollout assignments.

## Candidate Tables vs. Available Tables

The original investigation considered these candidate tables:

| Candidate table | Available in this query identity | Demo included |
|---|---:|---:|
| `copilot_cli_v0_telemetry` | Yes | Yes |
| `copilot_cli_v0_restricted_telemetry` | Yes | Yes |
| `copilot_cli_v0_model_call` | No | No |
| `copilot_cli_v0_restricted_model_call` | No | No |
| `copilot_cli_v0_restricted_tool_call` | No | No |

The unavailable specialized tables cannot be sampled until they become visible to the approved identity or their current replacement names are identified.

## Sampling and Sanitization

`generate_demo.py` performs deterministic reservoir sampling over the local 20,000-row exports:

- Random seed: `20260711`
- Rows per table: `20`
- Source files remain under the Git-ignored parent `exports/` directory.
- Real event, session, tracking, and model-call identifiers are replaced with sequential `demo-*` identifiers.
- Event and Kafka timestamps are replaced with `<redacted:datetime>`.
- Arbitrary string values inside `properties`, `metrics`, `features`, and `client` are replaced with `<redacted:string>`.
- Numeric and boolean values are retained to demonstrate structure and data types.
- Event kinds and schema metadata are retained.

A safety audit compared the tracked demos against all source identifiers and timestamps in the local 20K exports. No source identifier or timestamp appeared in either demo file.

## Regenerating

From this directory:

```bash
python3 generate_demo.py
```

The generator requires the source 20K JSONL exports to remain in the sibling `../exports/` directory. Those raw exports are intentionally ignored by Git.

## Data Handling

These files are designed as structure-only demos and may be committed. Do not replace them with unredacted rows. Raw restricted telemetry must remain in approved storage, must not be committed, and must only be used for the approved analysis purpose.
