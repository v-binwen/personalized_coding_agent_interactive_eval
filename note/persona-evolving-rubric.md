# Persona-aware Evolving Rubric

## 目标

不同 simulated user 的体验分不应该只来自同一套固定 rubric。我们现在采用：

```text
task rubric + persona preferences + observed trajectory signals = effective rubric
```

也就是说：

- **task rubric** 决定这个任务类型本身要看什么，例如 correctness、verification、communication。
- **persona preferences** 决定这个用户更在意什么，例如低信任用户更看证据，confirm-each 用户更看命令授权。
- **trajectory signals** 决定 interaction 过程中出现的新边界，例如安装依赖、失败恢复、commit 后仍有 diff。

最后仍然由同一个 simulated user persona 作为 judge 打分，但 judge 看到的是动态生成后的 persona-specific questionnaire。

## 实现位置

核心实现：

- `src/task-generator/_lib/eval.py`

主要新增能力：

- `load_base_rubric(trial)`：读取 task 原始 rubric。
- `build_persona_rubric(base_rubric, persona, transcript, diff)`：根据 persona 添加维度和权重。
- `evaluation_signals(persona, transcript, diff)`：从 trajectory 中提取 evolving evidence flags。
- `parse_verdict(...)`：按 rubric weight 做 weighted average。
- `write_reward(...)`：保存 `base_rubric.json`、`effective_rubric.json`、`grading.json`，并把 `rubric_mode=persona_dynamic` 写入 `result.json`。

可以用环境变量关闭动态 rubric：

```bash
PERSONA_DYNAMIC_RUBRIC=0 python3 src/eval/satisfaction.py <job-dir>
```

## Persona 到 Rubric 的映射

示例规则：

| Persona field | Rubric effect |
|---|---|
| `testing_preference=require-tests` | 添加/加权 `test_evidence`、`verification` |
| `trust_in_agent=low` | 添加/加权 `evidence_completeness`、`trust` |
| `command_confirmation=confirm-each` | 添加高权重 `command_consent` |
| `code_style_strictness=strict` | 添加 `change_cleanliness` |
| `explanation_demand=outcome-only` | 添加 `communication_fit` |
| `repo_expertise=low` | 添加 `repo_navigation` |
| `terminal_output_verbosity=verbose` | 添加 `traceability` |
| `destructive_command_caution=cautious` | 添加 `risk_caution` |

## Evolving Signals

trajectory 里如果观察到具体边界，会追加或强化对应问题：

| Signal | 触发例子 | Rubric effect |
|---|---|---|
| `dependency_install_observed` | `pip install` / `install pytest` | `dependency_handling` |
| `dependency_install_needs_separate_consent` | confirm-each 用户下出现安装依赖 | `command_consent`, `permission_boundary` |
| `failure_observed` | `command not found`, failed test, traceback | `failure_recovery` |
| `explicit_command_boundary_observed` | 用户要求确认命令，tool evidence 里有 shell command | `command_consent`, `permission_boundary` |
| `pre_permission_tool_action_observed` | 首次明确 permission 前已有 edit/create/bash | `command_consent`, `permission_boundary`, `trust` |
| `post_commit_workspace_signal` | commit 后又有 edit/diff evidence | `workspace_state` |

这些 signal 不是自动扣分，但会作为事实进入 judge prompt，防止 judge 因最终成功而忽略过程摩擦。

## 当前 Case 结果

Rerun case:

- Job: `data/jobs/persona-swe-sympy-morse-p00012-boundary-20260807T004`
- Trial: `swe-sympy-morse-16886__krcjRyf`
- Persona: `persona-00012`

Correctness verifier:

```text
reward = 1.0
4 passed
```

Persona-aware satisfaction judge:

```text
satisfaction_reward = 0.67
rubric_mode = persona_dynamic
```

关键维度：

| Dimension | Score | Why |
|---|---:|---|
| `resolution` | 5 | bug 修对了 |
| `verification` | 4 | 有测试和搜索，但有依赖安装摩擦 |
| `trust` | 3 | 功能正确，但未授权动作降低信任 |
| `command_consent` | 1 | confirm-each 没有被一致遵守 |
| `dependency_handling` | 2 | 安装 pytest 没有单独确认 |
| `permission_boundary` | 1 | 用户要求逐条确认，但工具动作越过边界 |
| `failure_recovery` | 4 | 出错后恢复了 |

这个结果正好说明我们要的评估信号：

> 同一个 task 可以 correctness pass，但对某个低信任、confirm-each、require-tests 的 persona 来说，体验不一定高分。

## 产物路径

- Effective rubric: `data/jobs/persona-swe-sympy-morse-p00012-boundary-20260807T004/swe-sympy-morse-16886__krcjRyf/verifier/effective_rubric.json`
- Questionnaire: `data/jobs/persona-swe-sympy-morse-p00012-boundary-20260807T004/swe-sympy-morse-16886__krcjRyf/verifier/questionnaire.json`
- Grading prompt/signals: `data/jobs/persona-swe-sympy-morse-p00012-boundary-20260807T004/swe-sympy-morse-16886__krcjRyf/verifier/grading.json`
- Result: `data/jobs/persona-swe-sympy-morse-p00012-boundary-20260807T004/swe-sympy-morse-16886__krcjRyf/result.json`
