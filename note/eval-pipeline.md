# 评测流程：从任务分类到 persona 跑分（端到端）

> 这份 note 记录设计 Copilot CLI 评测的**整条流水线**，4 步。
> 配套文件：分类纲领见 `[task-taxonomy.md]`（6 大类业务视角）+
> `src/task-generator/taxonomy.md`（36 维细分），元技能见 `src/task-generator/gen-skill.md`。

---

## 1. 视角：把 Coding Agent 当结对编程伙伴

不把 Agent 当成"刷题/跑 benchmark"（凭空写新应用），而是当**程序员日常的结对伙伴**。
评测要覆盖真实开发场景里"用户在哪、在什么时机"与 Agent 交互。详见 `task-taxonomy.md`。

## 2. 36 维任务分类（taxonomy）

把"用户与 Coding Agent 交互的场景"细分成 **36 个 task**，归到 **8 个 family**，
落在 `src/task-generator/taxonomy.md`：

| Family | 含义 | 子任务 |
|--------|------|--------|
| **B** Exploration（看/读/查） | 理解既有代码 | B1 Codebase Q&A · B2 Call-site/impact trace · B3 Architecture summary · B4 External lookup · B5 Where does X live |
| **G** Environment（搭/配/装） | 把环境跑起来 | G1 Install deps · G2 Reproduce env · G3 Containerize · G4 Toolchain setup · G5 CI scaffolding |
| **A** Development（写/改/造） | 写/改业务代码 | A1 Feature · A2 Refactor · A3 Migration · A4 Greenfield · A5 Cross-file change |
| **H** Sandbox（试/玩/测） | 一次性探索 | H1 API probe · H2 One-off data script · H3 Prototype spike · H4 Quick check |
| **F** Verification（挑/防/审） | 测试与审查 | F1 Unit tests · F2 Code review/audit · F3 Edge-case hunting · F4 Triage test suite |
| **C** Diagnostics（查/找/定） | 排障定位 | C1 Real GitHub issue · C2 Planted-bug · C3 Log triage · C4 Perf profiling · C5 Flaky-test |
| **D** Execution（跑/推/管） | 跑流程/管仓库 | D1 Git ops · D2 Run pipeline · D3 Release ops · D4 Branch/PR mgmt |
| **E** Communication（说/写/对） | 沟通与文档 | E1 PR description · E2 README/docs · E3 Changelog · E4 Code explanation |

> 每个 task 还会再叠加 **persona**（grumpy/beginner/adversarial/低识字/隐私敏感）
> 和**表述方式**（terse/verbose/vague/自相矛盾/非英文/只贴报错栈）去覆盖真实用户。

## 3. 元技能：生成"造例技能"（meta-skill → case-gen skill）

`src/task-generator/gen-skill.md` 是一个 **"造技能的技能"**：
**输入** = taxonomy 里的一行 task（如 `B1 Codebase Q&A`、`C1 Real GitHub issue`）；
**输出** = 一个该类专用的 case-generation skill，落在 `src/task-generator/<Family>/<sub-skill>.md`。

它的重心是 **environment-first**——decide 该 task 怎么造一个**真实可跑**的 Harbor 环境，
以及配什么满意度问卷（rubric）。例如对 **debugging（C1）**：
让 agent 去找真实 GitHub repo + 抓对应的 debug issue，把 repo 整个拉下来当环境。

生成出的 case-gen skill 再调用 `_lib/` 里的 builder（如 `build_issue_env.py`、
`gen-feature-task`、`gen-debugging-task` 等）去实际产出任务。

## 4. 用 case-gen skill 量产用例 → Harbor → persona 跑分 → 可视化

- 用每个 case-gen skill 为对应 task **各生成 10 个 case**。
- 把所有 case **组装进 Harbor**（`task/<category>/<name>/`：`instruction.md` 带 `{{PERSONA}}`
  占位 + `environment/` 可直接跑 + `rubric.json`）。
- 用一个**粗略的 simulated persona** 驱动 Copilot CLI 在真实环境里跑这些 case
  （`inject_persona.py` 填充 persona → `run_skill_tasks.py` → `harbor run`，
  产物落 `test-harbor/jobs/persona-*/`）。
- `eval.py` 读每个 task 的 `rubric.json` 出 **reward + 各维度问卷分**，再 **viz** 结果。

## 完整管线一图（出自 gen-skill.md）

```
taxonomy.md 一行 case (e.g. "B1 Codebase Q&A")          ← 步骤 2 的 INPUT
   │  gen-skill 决定：环境策略 + 该类 rubric，然后写 ↓   ← 步骤 3 元技能
src/task-generator/<Family>/<sub-skill>.md             ← 一个 case-gen skill
   │  调用 _lib builder ↓
task/<category>/<name>/   （真实可跑的 Harbor task）     ← 步骤 4 量产 ×10
   │  inject_persona.py 填 {{PERSONA}}; run_skill_tasks.py → harbor run ↓
test-harbor/jobs/persona-*/   （persona 在真实环境里驱动 Copilot CLI）
   │  eval.py 读 rubric.json → 问卷 ↓
reward + 各维度问卷分  → 可视化
```

## 当前覆盖快照

taxonomy.md 里已打 ✅ 的：B1、G1/G3/G5、A1/A2/A3、C1/C2、E2(partial)；其余 🔲 待造。
（已落地的 case-gen skill 见 `task/B-Exploration/codebase-qa`、`task/D-Execution/git-operations` 等目录。）
