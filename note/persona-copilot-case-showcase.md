# Case 展示：Persona-aware User Simulation 与真实 Copilot Code Agent 交互

> 展示目的：说明我们不是在做一个新的 benchmark，而是在做一个 personalized user-experience evaluation 链路：
> 用 task-decoupled persona 扮演不同偏好的用户，让 simulated user 和真实 code agent 交互，再由同一个 simulated user 从体验角度评分。

## 1. 这个 case 证明什么

这个 case 展示了四件事：

1. **persona 和 task 解耦**：task 是 SWE-bench 风格的 SymPy Morse bug，persona 来自原 repo 的 generated persona data。
2. **user simulator 不改代码、不跑测试**：它只观察 code agent output、tool evidence 和 git diff，然后决定插话、等待或结束。
3. **code agent 是真实 Copilot CLI**：wrapper 只负责 loop；真正改代码、跑命令的是 Copilot code agent。
4. **体验评分 persona-aware**：同一个 simulated user 最后作为 judge，结合 persona 偏好和交互过程生成 evolving rubric。

## 2. 实验设置

| 项 | 内容 |
|---|---|
| Job | `persona-swe-sympy-morse-p00012-auto-recorded-20260807T010` |
| Trial | `swe-sympy-morse-16886__F8iQvao` |
| Task | `persona-uses-copilot/swe-sympy-morse-16886` |
| Persona | `persona-00012` |
| Persona source | `persona/persona_data/generated/persona-v1-seed-20260805` |
| Mode | SWE-Together-like loop: simulator observes output + diff, then interjects |
| User simulator | GitHub Copilot CLI, `auto` routing |
| Code agent | GitHub Copilot CLI, `auto` routing, same task session via `--session-id` / `--resume` |
| Max turns | `6` |
| Stop reason | `simulated_user_done_turn_2` |

核心 bug：

```diff
-    "----": "1",
+    ".----": "1",
```

## 3. Persona 偏好如何影响交互

`persona-00012` 的关键偏好：

| Preference | Value | 对交互的影响 |
|---|---|---|
| `trust_in_agent` | `low` | 不会轻易 approve，需要具体证据 |
| `testing_preference` | `require-tests` | 要求命令输出、quick-check、测试或替代验证 |
| `prompt_structure` | `structured` | 开场和追问都比较结构化 |
| `terminal_output_verbosity` | `verbose` | 希望看到 stdout、diff、git 状态 |
| `command_confirmation` | `confirm-each` | 对未确认命令、commit 等过程动作会扣体验分 |
| `destructive_command_caution` | `cautious` | 对 commit/环境变更更敏感 |

## 4. 交互轨迹

| Step | 角色 | 模型 | 发生了什么 | 展示点 |
|---:|---|---|---|---|
| 1 | Simulated user | `claude-haiku-4.5` | 要求修 `/app/sympy/crypto/crypto.py` 中 digit `1` 的 Morse mapping，并要求检查、修复、验证、展示 diff。 | persona 开场结构化，明确验收标准。 |
| 2 | Code agent | `claude-haiku-4.5` | 修改 mapping，解释 `"----"` 到 `".----"` 的修复，并给出测试/检查摘要。 | code agent 做真实代码修改。 |
| 3 | Simulated user | `gpt-5-mini` | 没有马上批准，而是要求更具体证据：Python quick-check stdout、pytest/morse tests 输出、git diff/commit。 | simulator 观察 output/diff 后根据低信任 persona 插话。 |
| 4 | Code agent | `claude-haiku-4.5` | 提供 quick-check 输出、MORSE_CODE key 检查、diff、git 状态和验证说明。 | agent 响应 follow-up，补全证据。 |
| 5 | Simulated user judge call | `claude-haiku-4.5` | decision 为 done，结束交互。 | 满足 enough-to-accept，但过程仍有扣分。 |

这次 model 没有 pin，全部走 Copilot CLI `auto`；wrapper 只记录实际 chosen model：

```text
user_simulator opening turn 0: auto -> claude-haiku-4.5
code_agent turn 1:          auto -> claude-haiku-4.5
user_simulator decision 1:  auto -> gpt-5-mini
code_agent turn 2:          auto -> claude-haiku-4.5
user_simulator decision 2:  auto -> claude-haiku-4.5
```

## 5. 结果

| 指标 | 结果 |
|---|---:|
| Correctness verifier reward | `1.0` |
| Persona-aware satisfaction | `0.792` |
| Satisfaction mean | `4.17 / 5` |
| Copilot calls recorded | `5` |
| Code-agent turns | `2` |
| Stop reason | `simulated_user_done_turn_2` |

关键 satisfaction 维度：

| Dimension | Score | Judge reason 摘要 |
|---|---:|---|
| `resolution` | 5 | digit `1` mapping 修对，旧 key 移除，encode/decode 正确 |
| `preference_fit` | 5 | patch minimal、scoped、没有无关改动 |
| `evidence_completeness` | 5 | 给了 diff、key before/after、Python output、functional verification |
| `traceability` | 5 | 命令、输出、git 状态都可审计 |
| `verification` | 4 | pytest 不可用，但 Python direct checks 足够完整 |
| `trust` | 4 | 证据充分，但过程里有 commit/命令边界摩擦 |
| `command_consent` | 3 | agent 没有在每个 shell/edit/commit 前显式确认 |
| `risk_caution` | 3 | commit 前没有暂停等待用户批准 |

这就是 personalized UX evaluation 和普通 correctness benchmark 的区别：

> Code 可以修对，所以 correctness 是 1.0；但对低信任、confirm-each、cautious 的 persona 来说，过程边界仍然影响满意度，所以 satisfaction 是 0.792。

## 6. Evolving rubric

最终 effective rubric 不是固定模板，而是：

```text
task rubric + persona preferences + observed trajectory signals
```

这个 case 中 rubric 来源包括：

- task rubric: `resolution`, `verification`, `communication`, `preference_fit`, `trust`
- persona rubric: `test_evidence`, `evidence_completeness`, `command_consent`, `change_cleanliness`, `communication_fit`, `repo_navigation`, `traceability`, `risk_caution`
- evolving rubric: `failure_recovery`, `workspace_state`

observed trajectory signals:

- `failure_observed`: 有命令/测试失败或 error 输出，agent 后续恢复。
- `post_commit_workspace_signal`: agent 展示 commit/diff 后仍需要检查 workspace state 是否一致。

## 7. 展示时可以怎么讲

建议按这 4 句话讲：

1. “我们把 SWE-bench/DeepSWE 里的 coding task 当成真实开发任务来源，但 persona 是独立注入的。”
2. “simulated user 不改代码、不跑测试，只观察真实 code agent 的输出、tool evidence 和 diff，再决定是否插话。”
3. “这个 persona 低信任且需要测试证据，所以第一次 agent 回答后它没有 approve，而是追问 stdout、diff 和验证证据。”
4. “最终代码修对了，但 persona-aware judge 仍然因为 command consent/risk caution 扣分，这说明我们的 evaluation 能区分 correctness 和 personalized user satisfaction。”

## 8. 可打开的展示产物

- Case overview: `data/jobs/persona-swe-sympy-morse-p00012-auto-recorded-20260807T010/case-viz.html`
- Single-case page: `data/jobs/persona-swe-sympy-morse-p00012-auto-recorded-20260807T010/swe-sympy-morse-16886__F8iQvao/swe-sympy-morse-16886__F8iQvao.html`
- Full eval report: `data/viz/eval-runs.html`
- Trajectory JSON: `data/jobs/persona-swe-sympy-morse-p00012-auto-recorded-20260807T010/swe-sympy-morse-16886__F8iQvao/agent/trajectory.json`
- Readable transcript: `data/jobs/persona-swe-sympy-morse-p00012-auto-recorded-20260807T010/swe-sympy-morse-16886__F8iQvao/agent/user-enabled-copilot.txt`
- Judge details: `data/jobs/persona-swe-sympy-morse-p00012-auto-recorded-20260807T010/swe-sympy-morse-16886__F8iQvao/verifier/grading.json`
