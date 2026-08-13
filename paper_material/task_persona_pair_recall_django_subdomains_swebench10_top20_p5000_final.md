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
- Persona side: infer role/domain/ecosystem/work-context tags and retain interaction preferences only as secondary evaluation signals.
- Match side: reward occupational/domain/ecosystem overlap; for high evidence/UX-gap tasks, retain verification, explanation, trust, and terminal-visible evidence only as low-weight secondary evaluation signals.
- Default score now prioritizes task likelihood; strict evaluation preferences are only low-weight secondary signals.

## Top Pairs

| Rank | Task | Source | Repo | Task score | UX gap | Persona | Match | Why this persona fits |
|---:|---|---|---|---:|---:|---|---:|---|
| 1 | `django__django-13741` | SWE-bench Verified | `django` | 71 | 37 | `persona-38004` Diego Olsen (full-stack-engineering, security) | 133 | domain overlap: auth_security, django_auth_security, django_forms_rendering, frontend_ui, web; security domain fits auth/security issue; full-stack-engineering fits web/framework task; python-web ecosystem fits Django framework task; full-stack-engineering fits UI/rendered behavior; full-stack-engineering fits Django forms/rendering work; full-stack-engineering fits Django ORM/database work; full-stack-engineering fits Django auth/security work |
| 2 | `django__django-13109` | SWE-bench Verified | `django` | 71 | 42 | `persona-63273` Liam Olsen (full-stack-engineering, web-services) | 117 | domain overlap: django_forms_rendering, django_orm_db, frontend_ui, web; full-stack-engineering fits web/framework task; web-services domain fits web/framework task; python-web ecosystem fits Django framework task; full-stack-engineering fits UI/rendered behavior; full-stack-engineering fits Django forms/rendering work; full-stack-engineering fits Django ORM/database work; web-services domain fits ORM/database work |
| 3 | `django__django-14534` | SWE-bench Verified | `django` | 73 | 44 | `persona-54363` Quinn Smith (full-stack-engineering, web-services) | 115 | domain overlap: django_forms_rendering, django_http_request, frontend_ui, web; full-stack-engineering fits web/framework task; web-services domain fits web/framework task; python-web ecosystem fits Django framework task; full-stack-engineering fits UI/rendered behavior; full-stack-engineering fits Django forms/rendering work; full-stack-engineering fits Django request/response behavior; web-services domain fits request/response behavior |
| 4 | `django__django-16612` | SWE-bench Verified | `django` | 78 | 44 | `persona-104721` Diego Nguyen (backend-engineering, web-services) | 109 | domain overlap: django_admin, django_config_tooling, django_http_request, web; backend-engineering fits web/framework task; web-services domain fits web/framework task; python-web ecosystem fits Django framework task; backend-engineering fits Django request/response behavior; web-services domain fits request/response behavior; backend-engineering fits Django admin work; backend-engineering fits Django config/tooling work |
| 5 | `django__django-15525` | SWE-bench Verified | `django` | 69 | 46 | `persona-104721` Diego Nguyen (backend-engineering, web-services) | 105 duplicate fallback | domain overlap: django_http_request, django_orm_db, web; backend-engineering fits web/framework task; web-services domain fits web/framework task; python-web ecosystem fits Django framework task; backend-engineering fits Django ORM/database work; web-services domain fits ORM/database work; backend-engineering fits Django request/response behavior; web-services domain fits request/response behavior |
| 6 | `django__django-16502` | SWE-bench Verified | `django` | 83 | 48 | `persona-104721` Diego Nguyen (backend-engineering, web-services) | 89 duplicate fallback | domain overlap: django_admin, django_http_request, web; backend-engineering fits web/framework task; web-services domain fits web/framework task; python-web ecosystem fits Django framework task; backend-engineering fits Django request/response behavior; web-services domain fits request/response behavior; backend-engineering fits Django admin work; secondary evaluation signal: expects verification for high-evidence task |
| 7 | `django__django-11790` | SWE-bench Verified | `django` | 78 | 38 | `persona-31392` Quinn Silva (security-engineering, security) | 75 | domain overlap: auth_security, django_auth_security, web; security role fits auth/security issue; security domain fits auth/security issue; python-web ecosystem fits Django framework task; security-engineering fits Django auth/security work; secondary evaluation signal: expects verification for high-evidence task; secondary evaluation signal: verbose terminal evidence preference |
| 8 | `django__django-14608` | SWE-bench Verified | `django` | 71 | 37 | `persona-54363` Quinn Smith (full-stack-engineering, web-services) | 81 duplicate fallback | domain overlap: django_forms_rendering, frontend_ui, web; full-stack-engineering fits web/framework task; web-services domain fits web/framework task; python-web ecosystem fits Django framework task; full-stack-engineering fits UI/rendered behavior; full-stack-engineering fits Django forms/rendering work; secondary evaluation signal: low trust can surface UX/evidence gaps; secondary evaluation signal: auto-run suitable for coding-agent task flow |
| 9 | `django__django-11206` | SWE-bench Verified | `django` | 68 | 28 | `persona-63273` Liam Olsen (full-stack-engineering, web-services) | 66 duplicate fallback | domain overlap: django_http_request, web; full-stack-engineering fits web/framework task; web-services domain fits web/framework task; python-web ecosystem fits Django framework task; full-stack-engineering fits Django request/response behavior; web-services domain fits request/response behavior; secondary evaluation signal: auto-run suitable for coding-agent task flow |
| 10 | `sympy__sympy-21930` | SWE-bench Verified | `sympy` | 80 | 44 | `persona-87870` Diego Garcia (ml-engineering, general-software) | 48 | domain overlap: docs, frontend_ui, math; ml-engineering fits data/math task; secondary evaluation signal: expects verification for high-evidence task; secondary evaluation signal: verbose terminal evidence preference |

## Outputs

- JSON: `paper_material/task_persona_pair_recall_django_subdomains_swebench10_top20_p5000_final.json`
- CSV: `paper_material/task_persona_pair_recall_django_subdomains_swebench10_top20_p5000_final.csv`
