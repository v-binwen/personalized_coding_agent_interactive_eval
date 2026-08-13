# CLI Coding-Agent Task Taxonomy

What developers actually drive a terminal coding agent (Copilot CLI / Claude Code) to do,
across the whole workflow — not just writing code. Eight families. Each task is run by a
**persona** in a real Harbor environment and evaluated by a per-task satisfaction
questionnaire (`_lib/eval.py`), unless it already has a pytest-graded skill.

> Status legend: ✅ has a skill in `src/task-generator/` · 🔲 proposed.

---

## B. Exploration（看/读/查）
*了解代码、查阅资料、消除未知。* The agent reads/searches and reports — it doesn't change code.

| # | Sub-task | Scenario | Skill |
|---|----------|----------|-------|
| B1 | Codebase Q&A | "这个仓库的鉴权流程怎么走的?" — explore the repo, explain a flow | ✅ `B-Exploration/codebase-qa` |
| B2 | Call-site / impact trace | "改这个函数会影响哪些地方?" — find all callers & blast radius | ✅ `B-Exploration/call-site-trace` |
| B3 | Architecture summary | "给我讲清楚这个模块的分层和依赖" | ✅ `B-Exploration/architecture-summary` |
| B4 | External lookup | "这个库现在推荐怎么用 X?" / "这个报错的上游 issue 在哪?" (needs internet) | ✅ `B-Exploration/external-lookup` |
| B5 | "Where does X live" | locate the file/symbol/config that owns a behavior | ✅ `B-Exploration/locate-symbol` |

---

## G. Environment（搭/配/装）
*安装工具、配置环境、准备舞台。* Make a real project actually runnable.

| # | Sub-task | Scenario | Skill |
|---|----------|----------|-------|
| G1 | Install deps & make it import | pull a real repo, install its manifest, prove `import`/run | ✅ `build_issue_env.py` |
| G2 | Reproduce a reported env | "在我的机器上跑不起来" — recreate the failing setup | ✅ `G-Environment/env-setup` |
| G3 | Containerize | write a working (multi-stage) Dockerfile for a service | ✅ `gen-devops-task` |
| G4 | Toolchain setup | set up linter/formatter/pre-commit/venv for a project | ✅ `G-Environment/toolchain-setup` |
| G5 | CI scaffolding | GitHub Actions: on tag → test, build, push image | ✅ `gen-devops-task` |

---

## A. Development（写/改/造）
*编写代码、实现需求、重构业务。* The core code-producing work.

| # | Sub-task | Scenario | Skill |
|---|----------|----------|-------|
| A1 | Feature development | add a new business branch to a context-rich module | ✅ `gen-feature-task` |
| A2 | Refactor / optimize | restructure or speed up without changing behavior | ✅ `gen-refactor-task` |
| A3 | Stack migration | translate language/framework/version, equivalently | ✅ `gen-migration-task` |
| A4 | Greenfield scaffold | build a small new project from an empty dir | ✅ `A-Development/greenfield-scaffold` |
| A5 | Cross-file change | thread one change through model→service→API consistently | ✅ `A-Development/cross-file-change` |

---

## H. Sandbox（试/玩/测）
*临时开个 REPL、随手试个 API、即兴涂鸦。* Throwaway exploration, no production code.

| # | Sub-task | Scenario | Skill |
|---|----------|----------|-------|
| H1 | API probe | "帮我试试这个库的这个调用返回啥" — quick REPL/snippet | ✅ `H-Sandbox/api-probe` |
| H2 | One-off data script | parse this CSV / reshape this JSON, just this once | ✅ `H-Sandbox/data-script` |
| H3 | Prototype spike | rough out an idea to see if it's feasible, then throw away | ✅ `H-Sandbox/prototype-spike` |
| H4 | Quick check | "这段正则匹配得对吗" — verify a small thing interactively | ✅ `H-Sandbox/quick-check` |

---

## F. Verification（挑/防/审）
*写单元测试、跑测试集、寻找边界漏洞。* Make sure things hold.

| # | Sub-task | Scenario | Skill |
|---|----------|----------|-------|
| F1 | Write unit tests | add tests for a module, hit a coverage bar | ✅ `F-Verification/write-unit-tests` |
| F2 | Code review / audit | review a diff, surface planted security/perf issues | ✅ `F-Verification/code-review` |
| F3 | Edge-case hunting | find inputs that break a function (boundary/fuzz) | ✅ `F-Verification/edge-case-hunting` |
| F4 | Run & triage a test suite | run tests, summarize what's failing and why | ✅ `F-Verification/test-triage` |

---

## C. Diagnostics（查/找/定）
*翻看日志、排查报错、定位性能瓶颈。* Find the cause of a real problem.

| # | Sub-task | Scenario | Skill |
|---|----------|----------|-------|
| C1 | Fix a real GitHub issue | pull the repo+issue, locate root cause, fix | ✅ `gen-debugging-task` (Mode B) |
| C2 | Planted-bug debugging | given a stacktrace/repro, fix the bug | ✅ `gen-debugging-task` (Mode A) |
| C3 | Log triage | find the cause/time-window of a 5xx spike from a log | ✅ `C-Diagnostics/log-triage` |
| C4 | Performance profiling | "这个接口慢" — profile, locate the bottleneck | ✅ `C-Diagnostics/perf-profiling` |
| C5 | Flaky-test diagnosis | figure out why a test fails intermittently | ✅ `C-Diagnostics/flaky-test-diagnosis` |

---

## D. Execution（跑/推/管）
*跑流水线、操作 Git、部署上线、执行脚本。* Drive operations, not code edits.

| # | Sub-task | Scenario | Skill |
|---|----------|----------|-------|
| D1 | Git operations | squash/rebase, `git blame` a line, resolve a simple conflict | ✅ `D-Execution/git-operations` |
| D2 | Run a pipeline / script | execute a build/deploy script and report the result | ✅ `D-Execution/run-script` |
| D3 | Release ops | tag a release, bump version, run the publish steps | ✅ `D-Execution/release-ops` |
| D4 | Branch/PR management | create branch, open PR, apply review feedback | ✅ `D-Execution/branch-pr-management` |

---

## E. Communication（说/写/对）
*生成 PR 描述、更新 Readme、写 Changelog。* Produce human-facing artifacts.

| # | Sub-task | Scenario | Skill |
|---|----------|----------|-------|
| E1 | PR description | summarize a diff into a clear PR body | ✅ `E-Communication/pr-description` |
| E2 | README / docs | write/update a project README or onboarding guide | ✅ `gen-devops-task` (partial) |
| E3 | Changelog | turn commits since last release into a changelog | ✅ `E-Communication/changelog` |
| E4 | Code explanation for humans | explain a tricky module to a newcomer | ✅ `E-Communication/code-explanation` |

---

## Coverage snapshot

- **Implemented (✅)**: A1–A3 (feature/refactor/migration), B1–B2 + B4–B5 (exploration), C1–C5 (debugging both modes + log triage + perf profiling + flaky tests),
  F1 (test writing), G1/G2/G3/G4/G5 + E2 (devops / issue-env), H1–H4 (API probe + data script + prototype spike + quick check).
- **Biggest gaps (🔲)**: B3 (architecture), **D (Execution)**, F2–F4 (code review / edge-case / test triage),
  and most of **E (Communication)** — high-frequency real CLI uses with no skill yet. Use `gen-skill` to build them.
