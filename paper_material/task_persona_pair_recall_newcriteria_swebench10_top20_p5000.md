# Task-Persona Pair Selection

This selector changes the unit of selection from task-only to task-persona pairs.
For each original SWE-bench Verified or DeepSWE task in the selected pool, it chooses the persona most likely to plausibly request and evaluate that task.

- Task pool: `top`
- Sources: `swebench`
- Personas scanned: `5000` from `/Users/yujieli/Documents/Bingbing/ms_intern_2026/User-Simulation-main/persona/persona_data/generated/persona-v1-seed-20260805`
- Top personas retained per task: `20`
- Repeated personas allowed: `True`
- `best_persona` is the raw best match for each task and may repeat.
- `selected_persona` is the displayed assignment; by default it tries to avoid repeated personas and falls back to the raw best when the retained top-k candidates are exhausted.
- Pair score = inherited task selection score + persona match score.

## Selection Logic

- Task side: reuse the existing SWE-bench/DeepSWE selection scores for feasibility and UX-gap potential.
- Task signature: infer language, repo family, domain tags, and task kind from the original task text/metadata.
- Persona side: infer language expertise, role/domain/ecosystem tags, maintenance orientation, task-type preference, and evaluation preferences.
- Match side: reward task-persona overlap; for high evidence/UX-gap tasks, also reward personas likely to care about verification, explanation, trust, and terminal-visible evidence.
- Default score now prioritizes task likelihood; strict evaluation preferences are only low-weight secondary signals.

## Top Pairs

| Rank | Task | Source | Repo | Task score | UX gap | Persona | Match | Why this persona fits |
|---:|---|---|---|---:|---:|---|---:|---|
| 1 | `django__django-11790` | SWE-bench Verified | `django` | 78 | 38 | `persona-38004` Diego Olsen (full-stack-engineering, security) | 83 | domain overlap: auth_security, frontend_ui, python, web; security domain fits auth/security issue; full-stack-engineering fits web/framework task; python-web ecosystem fits web/framework task; full-stack-engineering fits UI/rendered behavior; secondary evaluation signal: expects verification for high-evidence task; secondary evaluation signal: verbose terminal evidence preference |
| 2 | `django__django-13741` | SWE-bench Verified | `django` | 71 | 37 | `persona-38004` Diego Olsen (full-stack-engineering, security) | 83 duplicate fallback | domain overlap: auth_security, frontend_ui, python, web; security domain fits auth/security issue; full-stack-engineering fits web/framework task; python-web ecosystem fits web/framework task; full-stack-engineering fits UI/rendered behavior; secondary evaluation signal: expects verification for high-evidence task; secondary evaluation signal: verbose terminal evidence preference |
| 3 | `django__django-16502` | SWE-bench Verified | `django` | 83 | 48 | `persona-54363` Quinn Smith (full-stack-engineering, web-services) | 69 | domain overlap: frontend_ui, python, web; full-stack-engineering fits web/framework task; web-services domain fits web/framework task; python-web ecosystem fits web/framework task; full-stack-engineering fits UI/rendered behavior; secondary evaluation signal: low trust can surface UX/evidence gaps; secondary evaluation signal: auto-run suitable for coding-agent task flow |
| 4 | `django__django-13109` | SWE-bench Verified | `django` | 71 | 42 | `persona-99331` Avery Smith (frontend-engineering, developer-tools) | 73 | domain overlap: docs, frontend_ui, python, web; frontend-engineering fits web/framework task; python-web ecosystem fits web/framework task; frontend-engineering fits UI/rendered behavior; secondary evaluation signal: expects verification for high-evidence task; secondary evaluation signal: low trust can surface UX/evidence gaps |
| 5 | `django__django-14534` | SWE-bench Verified | `django` | 73 | 44 | `persona-54363` Quinn Smith (full-stack-engineering, web-services) | 69 duplicate fallback | domain overlap: frontend_ui, python, web; full-stack-engineering fits web/framework task; web-services domain fits web/framework task; python-web ecosystem fits web/framework task; full-stack-engineering fits UI/rendered behavior; secondary evaluation signal: low trust can surface UX/evidence gaps; secondary evaluation signal: auto-run suitable for coding-agent task flow |
| 6 | `django__django-14608` | SWE-bench Verified | `django` | 71 | 37 | `persona-54363` Quinn Smith (full-stack-engineering, web-services) | 69 duplicate fallback | domain overlap: frontend_ui, python, web; full-stack-engineering fits web/framework task; web-services domain fits web/framework task; python-web ecosystem fits web/framework task; full-stack-engineering fits UI/rendered behavior; secondary evaluation signal: low trust can surface UX/evidence gaps; secondary evaluation signal: auto-run suitable for coding-agent task flow |
| 7 | `sympy__sympy-21930` | SWE-bench Verified | `sympy` | 80 | 44 | `persona-123907` Riley Garcia (ui-ux-design, developer-tools) | 58 | domain overlap: docs, frontend_ui, math, python; ui-ux-design fits UI/rendered behavior; secondary evaluation signal: expects verification for high-evidence task; secondary evaluation signal: verbose terminal evidence preference |
| 8 | `django__django-15525` | SWE-bench Verified | `django` | 69 | 46 | `persona-27776` Priya Johnson (qa-test-engineering, web-services) | 59 | domain overlap: python, testing, web; QA/test-engineering role fits testing-tool task; web-services domain fits web/framework task; python-web ecosystem fits web/framework task; secondary evaluation signal: expects verification for high-evidence task; secondary evaluation signal: low trust can surface UX/evidence gaps |
| 9 | `django__django-16612` | SWE-bench Verified | `django` | 78 | 44 | `persona-104721` Diego Nguyen (backend-engineering, web-services) | 47 | domain overlap: python, web; backend-engineering fits web/framework task; web-services domain fits web/framework task; python-web ecosystem fits web/framework task; secondary evaluation signal: expects verification for high-evidence task; secondary evaluation signal: low trust can surface UX/evidence gaps |
| 10 | `django__django-11206` | SWE-bench Verified | `django` | 68 | 28 | `persona-63273` Liam Olsen (full-stack-engineering, web-services) | 44 | domain overlap: python, web; full-stack-engineering fits web/framework task; web-services domain fits web/framework task; python-web ecosystem fits web/framework task; secondary evaluation signal: auto-run suitable for coding-agent task flow |

## Outputs

- JSON: `paper_material/task_persona_pair_recall_newcriteria_swebench10_top20_p5000.json`
- CSV: `paper_material/task_persona_pair_recall_newcriteria_swebench10_top20_p5000.csv`
