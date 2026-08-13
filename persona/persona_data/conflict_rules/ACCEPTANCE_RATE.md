# Conflict-rule Acceptance Rate

## Production Run: 25M Candidates

| Field | Value |
|---|---:|
| Date | 2026-08-05 |
| Seed | `20260805` |
| Candidates generated | 25,000,000 |
| Accepted personas | 1,001,513 |
| Rejected personas | 23,998,487 |
| Acceptance rate | 4.006052% |
| Elapsed time | 909.71 seconds (15.2 minutes) |
| Candidate throughput | 27,481/s |
| Accepted throughput | 1,101/s |
| Output shards | 11 gzip JSONL files |
| Committed to Git | No; the generated directory is locally ignored |

Output:

```text
persona/persona_data/generated/persona-v1-seed-20260805/
├── accepted-00000.jsonl.gz ... accepted-00009.jsonl.gz  # 100,000 rows each
├── accepted-00010.jsonl.gz                              # 1,513 rows
└── manifest.json
```

All 11 gzip files were reopened and counted after generation. The manifest totals equal
the shard totals, all accepted IDs are generated from distinct candidate indexes, and no
`.partial` file remains. A full rule recheck over the first 900,000 accepted records found
zero conflicts.

## Deduplication Audit

All 1,001,513 accepted records were scanned after generation.

| Deduplication key | Duplicate rows | Unique rows |
|---|---:|---:|
| Complete JSON record | 0 | 1,001,513 |
| All 52 categorical attributes, excluding basic identity | 0 | 1,001,513 |
| Stable profile, excluding basic identity and transient `emotion` | 0 | 1,001,513 |

Maximum profile multiplicity was 1. No dataset rewrite is needed. Future generation runs
should still compute a compact profile hash while streaming so duplicate profiles can be
rejected if the schema, distributions, or generation strategy changes.

## Baseline Run

| Field | Value |
|---|---|
| Date | 2026-08-05 |
| Persona schema | `persona-v1` |
| Rule set | `persona-v1-conflicts-001` |
| Generator | Independent uniform sampling with `PersonaGenerator` |
| Seed | `20260805` |
| Candidates | 10,000 |
| Hard rules | 17 |
| Highly-unlikely rules | 30 |

## Results

| Outcome | Count | Rate |
|---|---:|---:|
| Accepted | 409 | 4.09% |
| Rejected | 9,591 | 95.91% |
| First rejection was `hard_reject` | 8,151 | 81.51% |
| First rejection was `highly_unlikely_reject` | 1,440 | 14.40% |

Hard rules were evaluated before highly-unlikely rules. The two rejection rows therefore
assign each rejected persona to its first matching severity and sum to the overall
rejection count.

## Most Frequent Rule Triggers

A persona may match more than one rule, so these counts overlap.

| Severity | Rule | Matches | Candidate rate |
|---|---|---:|---:|
| Highly unlikely | `U028_line_by_line_review_but_auto_apply` | 2,510 | 25.10% |
| Hard | `H015_one_shot_but_steers_during_execution` | 2,474 | 24.74% |
| Highly unlikely | `U027_restrictive_tools_but_autopilot` | 1,687 | 16.87% |
| Highly unlikely | `U026_low_trust_but_autopilot` | 1,661 | 16.61% |
| Highly unlikely | `U025_experienced_primary_ecosystem_with_low_language_expertise` | 1,656 | 16.56% |
| Hard | `H016_autopilot_but_confirm_every_command` | 1,629 | 16.29% |
| Highly unlikely | `U029_engineering_manager_without_manager_seniority` | 1,393 | 13.93% |
| Hard | `H003_less_than_one_year_with_senior_plus_level` | 1,018 | 10.18% |
| Highly unlikely | `U004_one_to_three_years_with_senior_plus_level` | 1,014 | 10.14% |
| Hard | `H010_qa_occupation_with_non_qa_role` | 932 | 9.32% |
| Hard | `H009_devops_occupation_with_non_devops_role` | 903 | 9.03% |
| Hard | `H006_engineering_manager_occupation_with_non_manager_role` | 892 | 8.92% |

## Generation Guidance

The observed acceptance probability was $0.0409$, so independent rejection sampling
requires approximately:

$$
\frac{1}{0.0409} \approx 24.45
$$

candidates per accepted persona. Use an oversampling factor of **25-30x**:

| Desired accepted personas | Suggested candidates |
|---:|---:|
| 100 | 2,500-3,000 |
| 1,000 | 25,000-30,000 |
| 10,000 | 250,000-300,000 |

This is a baseline for independent uniform sampling, not a target population rate.
Conditional generation of occupation, role, seniority, experience, domain, ecosystem,
and agent-control attributes should substantially improve efficiency.
