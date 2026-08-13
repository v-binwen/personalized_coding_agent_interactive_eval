# Telemetry Visualization

This folder provides two views of the local Copilot CLI telemetry exports:

- `event_viewer.html`: every event, grouped into session timelines with full JSON detail.
- `index.html`: an aggregate dashboard for volume, kinds, timing, and field coverage.

Start the localhost-only viewer from this directory:

```bash
python3 server.py
```

Then open `http://127.0.0.1:8765/`. The event viewer requires this server because it
reads individual JSONL rows on demand. The aggregate `index.html` remains self-contained.

## Data scope

- Accessible volume measured in Kusto on 2026-07-11: 14,425,507 rows in the
  latest one-hour window and 2,406,306,444 rows in the latest three-day window.
- Local sample: 20,000 rows from `copilot_cli_v0_telemetry` and 20,000 rows from
  `copilot_cli_v0_restricted_telemetry`, for 40,000 downloaded rows total.
- The charts are computed from the local 40,000-row sample. They do not represent
  a full-table scan of the historical volume.
- The download query was `where timestamp > ago(1h) | take 20000` independently
  for each table, with no session-based expansion or ordering. A session timeline
  therefore contains every matching row in the local sample, but may omit events
  that were not selected by either `take` operation.

## Prompt coverage

The 40,000-row sample contains 665 `user_message` events, of which 396 have a
non-empty `properties.content` value. It contains 4,264 `assistant_message` events,
of which 622 have non-empty content. The content-bearing rows are in the restricted
export; the main table generally retains metadata and `content_length` rather than
message text.

No row in either export has a `system_prompt`, `system_message`, `instructions`, or
`prompt` field containing the active agent system prompt. System-related fields in
this dataset are feature flags and metrics such as `system_tokens`; they do not let
the viewer reconstruct the prompt text. Occurrences of the words "system prompt"
inside user messages, tool schemas, or tool results are event content, not a
separately captured active system prompt.

## Refresh

From this directory, run:

```bash
python3 generate_dashboard.py
```

The generator reads the latest matching files from the Git-ignored sibling
`../exports/` directory and replaces `index.html`.

## Data handling

The generated HTML contains aggregate counts, timestamp buckets, event kind names,
field names, and metric key names only. It does not embed raw rows, identifiers,
dynamic field values, prompts, tool arguments, or restricted content. Keep the raw
exports in the approved, Git-ignored location.

The event browser binds to `127.0.0.1` only. Event details redact identifiers and
dynamic string values by default. Enabling **显示原始 restricted 值** exposes the
selected raw row in the local browser, including message content, tool arguments,
tool results, repository metadata, and client fields. Do not screenshot, publish,
or share those raw views outside the approved environment.