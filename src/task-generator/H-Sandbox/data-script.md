---
name: data-script
description: Generate a "One-off Data Script" Harbor task (taxonomy H2, family H-Sandbox). Set up a greenfield environment with a dataset (CSV, JSON, etc.) and ask the persona to write a throwaway script to transform it (e.g., "pivot this CSV", "extract and reshape this JSON"). The persona uses the Copilot CLI to write and test the script — NO persistent code changes, just "run this once". Graded by a simulated-user satisfaction questionnaire (usability / fit / quality). Use when the user says "make a data script task", "build an H2 task", or "a task where the agent writes a quick data transformation".
---

# data-script — One-off Data Script task factory (H2)

Real scenario: a developer has a CSV or JSON file that needs a quick transformation — reshape it,
pivot it, extract fields, filter rows, whatever. They write a throwaway script (Python or shell,
doesn't matter), run it once, and move on. No production code, no tests, just "make this data
shape right and show me the result".

## Environment — greenfield with data files

Strategy: **Greenfield with Dataset Files**. We provide a clean Python 3.11 environment with data
tools (pandas, polars, jq) and a dataset (CSV, JSON, TSV, etc.) already in place. The agent
explores the data, writes a one-off transformation script, runs it, and reports the result.
Built by `_lib/build_data_script.py`:

```bash
python3 src/task-generator/_lib/build_data_script.py \
    --data-format csv \
    --goal "pivot the data: group by region, sum sales by month" \
    --sample "input.csv has columns: region, month, sales_amount. First few rows show..." \
    --data-file /path/to/input.csv \
    --name data-csv-pivot
# -> task/H-Sandbox/data-script/data-csv-pivot/  (instruction.md {{PERSONA}} + transformation goal,
#    environment with pandas + input data, rubric.json, tests/test.sh collector)
```

## Rubric — script evaluation dimensions (per-class)

A one-off data script is not like a feature (A1) or an API probe (H1). Here the user is judging:
**can I run this script and get what I asked for?** The builder writes this `rubric.json`:

| key | the user is asked |
|-----|-------------------|
| `usability` | Did the script actually run and produce output without errors? |
| `fit` | Does the output match what you asked for (right format, right transformations)? |
| `quality` | Is the script understandable and reasonably well-structured (not just a hack)? |

(Different from comprehension/exploration — this is about **correctness + runability**, not explanation.)

## Authoring logic

- **(a) Input dataset**: a real data file in a standard format (CSV, JSON, TSV, etc.). Should be
  small enough to fit in a container (< 1 MB typically).
- **(b) Transformation goal**: a concrete, achievable data operation — "group and sum", "extract
  timestamps", "filter rows where X > Y", "pivot from long to wide", etc. Avoid vague "clean
  the data".
- **(c) Data sample/description**: a brief note about what columns/fields exist and what they
  contain. Helps the agent understand the data shape without reading the whole file first.
- **(d) No persona baked in**: instruction.md keeps `{{PERSONA}}` (injected downstream).
- **(e) No reference answer / no oracle**: there's no solve.sh or pytest — the simulated user
  judges the output via the questionnaire. `tests/test.sh` is a COLLECTOR that snapshots the
  script(s) written and the output for `eval.py` to inspect.

## Worked example

```bash
# Create a sample CSV data file first
cat > /tmp/sales.csv << 'EOF'
region,month,product,sales_amount
west,2024-01,widgets,15000
west,2024-01,gadgets,8000
west,2024-02,widgets,16000
east,2024-01,widgets,12000
east,2024-01,gadgets,9000
east,2024-02,widgets,14000
EOF

# Build a data-script task: pivot to sum sales by region and month
python3 src/task-generator/_lib/build_data_script.py \
    --data-format csv \
    --goal "pivot the data: group by region and month, sum sales_amount. output as CSV" \
    --sample "sales.csv has columns: region, month, product, sales_amount. Example rows show Q1 2024 sales in west and east regions" \
    --data-file /tmp/sales.csv \
    --name data-sales-pivot

# Inject a persona and run it
python3 src/task-generator/_lib/inject_persona.py \
    --task task/H-Sandbox/data-script/data-sales-pivot \
    --persona src/personas/profiles/dev_pragmatic_mid.json

# Run the Harbor task
CATEGORY=H-Sandbox TASK=<persona-id> src/scripts/run_skill_tasks.py

# Evaluate (questionnaire: usability/fit/quality)
python3 src/task-generator/_lib/eval.py <job-dir>
```

Expected outcome:
- The persona reads the CSV, understands the data shape
- Uses Copilot CLI (or writes directly) a short pandas script to group and pivot
- Runs the script and sees output with region+month as index and sales sums as values
- Script is correct and the output fits the goal
- eval.py scores: `usability=5` (ran perfectly), `fit=5` (exact output requested),
  `quality=4` (straightforward but minimal comments), mean ≈ 4.7

## Delivery

Point the user at `src/scripts/run_skill_tasks.py`, then grade with `_lib/eval.py`.
No oracle self-check (the script output is judged by the simulated user, not by a test suite).

## Gotchas

- The transformation goal must be **concrete and achievable in a short session** — "clean and
  process this data" is too vague. "Extract ISO timestamps from the 'created_at' field and sum
  by day" is good.
- The input dataset must be **real and reasonably sized** (< 1–10 MB typically) so the container
  can hold it and the agent can explore it interactively (not a 1 GB dataset).
- **Data tools are pre-installed**: pandas, polars, sqlalchemy, jq. If the spec needs something
  else (e.g., `openpyxl` for Excel), add it to the Dockerfile in the builder.
- The agent's script(s) and output are captured by the collector for `eval.py` to inspect. The
  questionnaire judges whether the output is CORRECT and USABLE, not just whether the script
  ran.
- Keep the `{{PERSONA}}` placeholder in instruction.md.
- Throwaway code: there's no verification/test suite checking for data correctness. The persona
  and `eval.py` judge whether the output fits the goal.
