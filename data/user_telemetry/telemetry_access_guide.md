# 申请 Telemetry Dataset 权限指南 (CLI Restricted Telemetry)

本文档记录了申请访问 **Copilot CLI restricted telemetry** 数据集的完整流程，
以及对每个步骤的理解和后续使用方式。

---

## 一、权限申请流程 (Permission Request)

整个流程分为两大部分：
1. **申请进入 pizza team**（一次性的 entitlements PR），拿到基础的 group 成员资格。
2. **每次查询前 JIT (Just-In-Time) 激活 Azure 角色**，拿到临时的、限时的数据访问权限。

### Step 1 — 提交 entitlements PR
- 按照示例 PR 把自己的 **GitHub handle** 加到对应的 pizza team：
  - 参考 PR: [github/entitlements #129162 — add pinlin to access github restricted telemetry](https://github.com/github/entitlements/pull/129162)
- 做法：fork / 修改 entitlements 仓库里对应 team 的成员列表，把自己的 GitHub 用户名加进去，然后提 PR。
- **理解**：这一步是把你加入一个具有 restricted telemetry 访问资格的组（group membership），是长期生效的基础资格。

### Step 2 — 获取 Manager 审批
- 需要你的 manager 在 PR 上点击 **Approve**。
- 如果 Approve 按钮对 manager 不生效，可以让 manager 直接在 PR 里评论 **"approved"** 作为替代方案。
- **理解**：这是合规要求，确保有人为你的访问权限背书。

### Step 3 — 自动邀请其他审批方并合并
- 所有必需的审批方 (required parties) 会被**自动邀请**来 review 和 approve。
- 当所有必需审批就绪后，PR 的 **合并 (merge)** 和 **部署 (deployment)** 会被**自动触发**，无需手动操作。
- **理解**：你只要保证 Step 1/2 做对，剩下的走自动化流水线。

### Step 4 — 等待部署生效
- 部署完成后，权限生效通常还需要**几个小时**。
- 参考经验（Pingping 的案例）：有时只需几分钟就生效，所以实际可能比预期快。
- **理解**：部署成功 ≠ 立即可用，需要留出传播 (propagation) 时间。

### Step 5 — 查看 PR 中的 "Help" 章节
- PR 里附带的 **Help** 部分包含更多信息，建议通读，重点包括：
  - **What Next?** —— 随时可以运行 chatop `.entitlements status <PR_URL>` 查看 PR 当前状态、卡在哪一步；该 chatop 也能触发 PR 的重新评估 (re-evaluation) 并更新状态。
  - **When will I have access?**（何时生效）
  - **How do I know my changes are correct?**（如何验证改动正确）
  - **Troubleshooting**（排障）

> 关键 chatop：`.entitlements status <PR_URL>` —— 用来查询 / 刷新你的 PR 状态。

---

## 二、验证权限 & JIT 激活 (Verify Your Permission) — ✅ 已实测

Entitlements PR 合并后，每次实际查询数据前，都要通过 **GitHub Azure JIT** 临时激活对应角色。
以下是**实测走通**的完整步骤。

### 前置：确认 entitlement 已加进去
PR merge 后（可看邮件确认），你的 entitlement 应该已包含：
- `azure-copilot-restricted-hydro-telemetry`
- `azure-copilot-code-snippets-hydro-telemetry`
- `azure-copilot-analytics-users`

### JIT 激活步骤（实测）
1. 打开 **github.okta.com**。
2. 点 **Azure Portal (JIT Access)** 磁贴 —— 会跳到 **GitHub Azure** 的 JIT 页面。
3. 在 **Choose Azure Role(s) to JIT into** 页面勾选需要的 role：
   - ☑️ `Azure - Prod - Copilot - Hydro - Restricted Telemetry`
   - ☑️ `Azure - Prod - Copilot - Hydro - Code Snippets`
   - （其他 Hydro 相关 role 按需勾）
4. **Duration** 选 **1 hour**（默认即可）。
5. **Submit / Activate**。
6. 激活后**重新登录 Azure Portal 或 ADX** 让权限生效：
   - Azure Portal 登出再登入一次，**或**
   - 直接开一个 **InPrivate / Incognito** 窗口（最省事）。

> ⚠️ JIT 是**限时**的（如 1 小时）。过期后再次查询需要重新走一遍激活。

### 连接 Data Explorer (ADX) 查询
1. 打开 **https://dataexplorer.azure.com**
2. Add cluster / 连接：
   ```
   Cluster:  gh-analytics.eastus
   Database: hydro
   ```
   （查询页处于 **Protected mode**，只读。）
3. 跑一个最小查询验证访问：
   ```kql
   copilot_cli_v0_restricted_telemetry
   | take 10
   ```
4. 能返回数据行 ✅ 即代表 JIT 权限已生效，可以正式查询。

> 💡 小贴士：如果 `take 10` 报无权限 / 看不到表，多半是 JIT 刚激活还没生效——用 InPrivate 窗口重开 ADX，或稍等再刷新。

### 📝 实测记录 & 排障 (2026-07-11)
- **登录账号**：`xiaominli1998@githubazure.com`
- **连接方式**：深链 `https://dataexplorer.azure.com/clusters/gh-analytics.eastus/databases/hydro`
- **✅ 基础表可查**：`copilot_cli_v0_telemetry | take 10` 正常返回 10 行 → **连接本身没问题**。
- **❌ restricted 表查不到**：`copilot_cli_v0_restricted_tool_call | take 1` 报
  `'take' operator: Failed to resolve table or column expression named 'copilot_cli_v0_restricted_tool_call'`
  即使**重新 JIT 激活 + 深链重开**后仍然如此。

**最终诊断（已通过 Python SDK 验证）**：连接和 restricted JIT 权限均有效。网页查询失败的直接原因是当前身份下不存在/不可见
`copilot_cli_v0_restricted_tool_call` 这个表名，而不是整个 restricted 权限未生效。

Python SDK 使用 `xiaominli1998@githubazure.com` device login 后可以列出并读取
`copilot_cli_v0_restricted_telemetry`，证明 restricted 数据访问已经生效。在 Kusto 中，未部署或无权访问的表都可能表现为
`Failed to resolve table`，所以必须先用 `.show tables` 确认实际表名，不能只依赖旧文档。

**待排查项（按优先级）**：
1. **列出能看到的表**，确认 restricted 表是否真的存在/可见：
   ```kql
   .show tables | where TableName contains "restricted"
   ```
   ```kql
   .show tables | where TableName startswith "copilot_cli"
   ```
2. **restricted 数据可能在另一个 database**（不一定是 `hydro`）。列出所有 database：
   ```kql
   .show databases | project DatabaseName
   ```
   若有类似 `hydro_restricted` / 专门的 restricted database，切过去再查。
3. **RBAC 传播延迟**：restricted 角色刚 merge/JIT 时可能要**几小时**才生效（base 角色可能先生效）。等一等再用 InPrivate 重开。
4. **确认 JIT 里 restricted 角色真的处于 active**：回 GitHub Azure JIT 页面看 `Azure - Prod - Copilot - Hydro - Restricted Telemetry` 是否显示已激活（不是只勾了没 activate）。
5. 仍不行 → 问 pingping / Slack `#entitlements` 或 hydro/telemetry 团队，确认 restricted 表的**确切 cluster + database + 表名**，以及 restricted 角色是否需要额外的 Kusto RBAC 授权。

### 使用 Python SDK 查询和导出
脚本：`query_kusto.py`。它使用 device-code 登录；认证时选择 `xiaominli1998@githubazure.com`。

列出当前可见的 CLI / restricted 表：
```bash
python3 query_kusto.py
```

导出最近 1 小时的基础 user telemetry 为 JSONL：
```bash
python3 query_kusto.py \
   --query 'copilot_cli_v0_telemetry | where timestamp > ago(1h)' \
   --output exports/copilot_cli_v0_telemetry_1h.jsonl
```

导出当前可见的 restricted telemetry（先小范围验证）：
```bash
python3 query_kusto.py \
   --query 'copilot_cli_v0_restricted_telemetry | where timestamp > ago(15m) | take 100' \
   --output exports/copilot_cli_v0_restricted_telemetry_15m.jsonl
```

也可加 `--format csv` 输出 CSV。restricted 数据可能包含敏感原始内容；仅按获批用途查询，并保存到获批的安全位置，不要上传到普通仓库或个人云盘。

### 实测取数流程与下载结果（2026-07-11 UTC）

#### 实际操作步骤
1. 在 GitHub Azure JIT 页面激活 Restricted Telemetry 和 Code Snippets role。
2. 使用 Python SDK `azure-kusto-data` 连接：
   - Cluster：`https://gh-analytics.eastus.kusto.windows.net`
   - Database：`hydro`
3. SDK 输出 device code 后，打开 `https://login.microsoft.com/device`，使用
   `xiaominli1998@githubazure.com` 完成认证。
4. 先运行 `.show tables`，同时筛选 `copilot_cli*` 和 `copilot_api*` 表；不要直接假设旧文档里的表名仍然存在。System prompt / full LLM request body 位于 `copilot_api_v0_restricted_llm_body`，仅筛 `copilot_cli*` 会漏掉它。
5. 对实际可见表统计最近 1 小时与 3 天的数据量。
6. 因源表体量巨大，只下载最近 1 小时窗口中的 20,000 条样本，而不是全量下载。
7. 将数据保存到 `UserSimulation/data/user_telemetry/exports/`，并用 `git check-ignore` 验证整个目录不会被 Git 跟踪。

#### 我们关注的候选表

| Candidate table | 用途（按同事文档） | 本次是否可见 |
|---|---|---|
| `copilot_cli_v0_telemetry` | CLI 主 telemetry / user telemetry | ✅ 可见并已下载 |
| `copilot_cli_v0_restricted_telemetry` | Restricted CLI telemetry | ✅ 可见并已下载 |
| `copilot_api_v0_restricted_llm_body` | Full LLM request/response body，包括 system prompt、messages、tools | ⚠️ 当时 discovery filter 漏查，未下载 |
| `copilot_cli_v0_model_call` | Deprecated model call metrics | ❌ 2026-04 后不再填充 |
| `copilot_cli_v0_restricted_model_call` | 旧文档中的 restricted model call | ❌ 当前不可见 |
| `copilot_cli_v0_restricted_tool_call` | Deprecated tool call 明细 | ❌ 2026-04 后不再填充；改用 restricted telemetry 的 `tool_call_executed` |

Hydro 中还存在大量其他产品和 restricted 表。本次用 `TableName startswith "copilot_cli"`
限定研究范围，因此只能确认并下载两张 CLI 表；这个 filter 会漏掉
`copilot_api_v0_restricted_llm_body`。后续应同时搜索：

```kql
.show tables
| where TableName startswith "copilot_cli" or TableName startswith "copilot_api"
```

#### 实际表规模与下载量

| 实际可见表 | 最近 1 小时行数 | 最近 3 天行数 | 下载行数 | 下载文件大小 |
|---|---:|---:|---:|---:|
| `copilot_cli_v0_restricted_telemetry` | 4,855,205 | 666,009,886 | 20,000 | 144,268,233 bytes（磁盘约 138 MB） |
| `copilot_cli_v0_telemetry` | 9,570,302 | 1,740,296,558 | 20,000 | 100,742,100 bytes（磁盘约 97 MB） |

总计下载 **40,000 行，磁盘约 234 MB**。最初用于验证的两份 1,000 行样本已被 20,000 行版本替代并删除。

保留文件：
```text
exports/
├── copilot_cli_v0_restricted_telemetry_20k_20260711T053147Z.jsonl
├── copilot_cli_v0_telemetry_20k_20260711T053147Z.jsonl
└── download_summary_20k_20260711T053147Z.json
```

相关 notebook：`download_cli_telemetry.ipynb`。默认设置为最近 1 小时、每张实际可见候选表最多 20,000 行。
所有导出文件均已通过 `git check-ignore` 验证；`exports/` 目录不得提交或分享。

---

## 三、可用的数据表 & 结构 (Useful Tables)

CLI telemetry 存储在 **Hydro** 里，由一系列表组成。主表是 `copilot_cli_v0_telemetry`。
本次实测还可以访问 `copilot_cli_v0_restricted_telemetry`。同事文档提到还可与
`copilot_cli_v0_restricted_tool_call`、`copilot_cli_v0_restricted_model_call`、
`copilot_cli_v0_model_call` 等 specialized 表 join，但这三张表在本次身份下不可见，当前不能直接查询或 join。

> 提示：可以用 **Copilot CLI + kusto mcp** 来概览数据并自动生成查询。

### 表清单与保留期 (Retention)

| Table | Retention |
|---|---|
| `copilot_cli_v0_telemetry` | 14 天（查询常用 `ago(14d)` 做 WoW 周同比） |
| `copilot_cli_v0_restricted_telemetry` | 3 天 |
| `copilot_api_v0_restricted_llm_body` | 约 2 天；full LLM request/response bodies |
| `copilot_cli_v0_model_call` | Deprecated；2026-04 后不再填充 |
| `copilot_cli_v0_restricted_model_call` | 旧文档参考；当前不可见 |
| `copilot_cli_v0_restricted_tool_call` | Deprecated；tool data 已迁移到 restricted telemetry events |

> ⚠️ restricted 表只保留 **3 天**，需要及时查询 / 落盘。

### 表之间的关联键 (Join Keys)

> 以下 join 关系来自同事文档，供未来获得这些 specialized 表访问权限后参考。本次不能在当前身份下执行验证。

```
copilot_cli_v0_telemetry        copilot_cli_v0_model_call       copilot_cli_v0_restricted_tool_call
├─ session_id            <──>   ├─ session_id                   ├─ session_id
├─ model_call_id         <──>   ├─ api_id (= model_call_id)     ├─ model_call_id ──> api_id
└─ copilot_tracking_id          └─ copilot_tracking_id          └─ copilot_tracking_id
```

- `copilot_cli_v0_telemetry.model_call_id` = `copilot_cli_v0_model_call.api_id`
- restricted_tool_call 通过 `model_call_id` 链接到产生该 tool 请求的 model call。

### 主要字段说明

#### `copilot_cli_v0_telemetry`
| Column | Kusto Type | 说明 |
|---|---|---|
| `kind` | string | 事件类型（如 `session_start`, `session_error`, `tool_call_executed`, `assistant_usage`） |
| `timestamp` | datetime | Kusto 摄入时间（事件另带 `created_at`） |
| `created_at` | datetime | 客户端在事件创建时设置的 ISO 8601 时间 |
| `session_id` | string | 会话标识（UUID 或 hashed） |
| `copilot_tracking_id` | string | 用户级分析追踪 ID |
| `model_call_id` | string | 指向产生该事件的 model call |
| `properties` | dynamic | 事件相关的 key-value 字符串对（随 `kind` 变化） |
| `metrics` | dynamic | 事件相关的数值测量（随 `kind` 变化） |
| `features` | dynamic | 特征/实验分配（含已解析的 feature flags、ExP flags、config 开关，如 `config_reasoning_effort`，以及 `EXPERIMENTAL_MODE`, `ALT_SCREEN`, `MSFT_AGENCY`, `COPILOT_GH` 等特殊键） |
| `exp_assignment_context` | string | 原始 ExP 分配上下文字符串 |
| `client` | dynamic | 客户端元数据（`cli_version`, `os_platform`, `os_version`, `os_arch`, `node_version`, `copilot_plan`, `client_type`, `client_name`, `is_staff`, `dev_device_id`） |

#### `copilot_cli_v0_model_call`（文档参考；本次不可见）
| Column | Type | 说明 |
|---|---|---|
| `created_at` | datetime | ISO 8601 事件时间 |
| `api_id` | string | API 响应 ID（如 `chatcmpl-xxx`），被其他事件作为 `model_call_id` 引用 |
| `model` | string | 使用的模型（如 `claude-sonnet-4`, `gpt-4.1`） |
| `completion_tokens_count` | int | 补全 token 数 |
| `prompt_tokens_count` | int | 提示 token 数 |
| `total_tokens_count` | int | 总 token 数 |
| `cached_tokens_count` | int | 缓存/复用 token 数 |
| `tool_calls_count` | int | 响应中 tool call 数量 |
| `duration_ms` | int | 客户端测量的调用时长 (ms) |
| `status` | int | model call 响应的 HTTP 状态码 |
| `request_id` | string | GitHub 请求追踪 ID |

#### `copilot_cli_v0_restricted_tool_call`（文档参考；本次不可见）
| Column | Type | 说明 |
|---|---|---|
| `created_at` | datetime | ISO 8601 事件时间 |
| `model_call_id` | string | 链接到请求该 tool 的 model call |
| `tool_name` | string | 工具名（除非 `safe_for_telemetry`，否则为 hashed） |
| `tool_call_id` | string | 来自 model 响应的 tool call ID |
| `result_type` | string | 执行结果：`SUCCESS`, `FAILURE`, `TIMEOUT`, `UNKNOWN_RESULT` |
| `duration_ms` | int | 执行时长 (ms) |
| `arguments` | string | **Restricted** — tool call 参数 |
| `content` | string | **Restricted** — tool call 响应内容 |
| `error` | string | **Restricted** — tool call 错误信息 |
| `session_id` | string | 会话标识 |
| `copilot_tracking_id` | string | 用户追踪 ID |
| `exp_assignment_context` | string | ExP 分配上下文 |
| `features` | dynamic | 调用时的 feature flags |
| `client` | dynamic | 客户端信息 |

> `arguments` / `content` / `error` 这几列属于 **restricted** 字段，正是需要 JIT
> `Restricted Telemetry` 角色才能读取的敏感内容。

---

## 四、示例查询 (Sample Query)

### 验证 full LLM body table（不输出敏感正文）

下列查询只返回 aggregate counts 和 body length，不显示 prompt 内容：

```kql
copilot_api_v0_restricted_llm_body
| where timestamp > ago(2d)
| where integration_id == "copilot-developer-cli"
| where type startswith "CAPI_"
| extend
   has_system_role = indexof(body, '"role":"system"') >= 0
      or indexof(body, '"role": "system"') >= 0,
   has_top_level_system = indexof(body, '"system":') >= 0
      or indexof(body, '"instructions":') >= 0
| summarize
   rows = count(),
   requests_with_system_signal = countif(
      type == "CAPI_REQUEST_BODY" and (has_system_role or has_top_level_system)
   ),
   average_body_bytes = avg(strlen(body))
   by type, endpoint
| order by type asc, endpoint asc
```

如果该查询返回 `CAPI_REQUEST_BODY`，说明当前 JIT/RBAC 可以读取 full LLM request。
`requests_with_system_signal` 大于 0 表示 body 中出现了 system-role message、top-level
`system` 或 `instructions`。这只是安全的 string-level signal；不同 provider/endpoint 的 JSON
格式可能不同。

### 按 session 获取 system prompt、messages 和 completion

```kql
let sid = "<SESSION_ID>";
let session_requests =
   copilot_cli_v0_restricted_telemetry
   | where timestamp > ago(2d)
   | where session_id == sid and ['kind'] == "assistant_message"
   | extend request_id = tostring(properties.request_id)
   | where isnotempty(request_id)
   | project session_id, event_time = timestamp, request_id, turn_id = tostring(properties.turn_id);
let capi_bodies =
   copilot_api_v0_restricted_llm_body
   | where timestamp > ago(2d)
   | where integration_id == "copilot-developer-cli"
   | where type startswith "CAPI_"
   | summarize
      llm_request_body = max(iif(type == "CAPI_REQUEST_BODY", body, "")),
      llm_response_body = max(iif(type == "CAPI_RESPONSE_BODY", body, ""))
      by github_request_id;
session_requests
| join kind=leftouter capi_bodies on $left.request_id == $right.github_request_id
| project session_id, event_time, turn_id, request_id, llm_request_body, llm_response_body
| order by event_time asc
```

`llm_request_body` 是 full request JSON，按 endpoint/provider 可能使用：

- `messages` 中的 `role == "system"`
- top-level `system`
- top-level `instructions`

其中通常还包含 conversation messages 和 tool definitions。`llm_response_body` 包含 model
completion 和 tool calls。该表 retention 约 **2 天**，必须及时导出；2026-07-11 的 body
在 2026-07-28 已经过期，无法从当前 Hydro retention 中补回。

获取带原始内容的 session log 的示例 KQL：
- [copilot-cli-prod-eval/cli-telemetry-analysis/get_session_data.kql at main · github/copilot-cli-prod-eval](https://github.com/github/copilot-cli-prod-eval)

最小验证查询：
```kql
copilot_cli_v0_restricted_telemetry
| take 10
```

按 session join specialized 表的思路（**仅文档示意；当前不可执行，因为 specialized 表不可见**）：
```kql
copilot_cli_v0_telemetry
| where copilot_tracking_id == "<YOUR_TRACKING_ID>"
| where timestamp > ago(14d)
| join kind=leftouter (
    copilot_cli_v0_model_call
  ) on $left.model_call_id == $right.api_id
| join kind=leftouter (
    copilot_cli_v0_restricted_tool_call
  ) on $left.model_call_id == $right.model_call_id
```

---

## 五、要点速记 (TL;DR)

1. **一次性**：提 entitlements PR 加入 pizza team → manager approve → 自动合并部署（Step 1–4）。
2. **每次用之前**：**github.okta.com → Azure Portal (JIT Access) → GitHub Azure** 页面勾选 `Azure - Prod - Copilot - Hydro - Restricted Telemetry`(+ `Code Snippets`)，Duration 选 1h，Submit/Activate，然后用 **InPrivate 窗口**重开生效。
3. **查询环境**：**https://dataexplorer.azure.com**，Cluster `gh-analytics.eastus`、Database `hydro`（Protected / 只读）。
4. **本次实际可见表**：`copilot_cli_v0_telemetry` + `copilot_cli_v0_restricted_telemetry`；文档中的 model/tool-call specialized 表当前不可见。
5. **状态查询 chatop**：`.entitlements status <PR_URL>`。
6. **本次下载**：两张可见表各 20,000 行，共 40,000 行、约 234 MB，保存在被 Git 忽略的 `exports/`。
7. **restricted 数据**可能包含敏感内容，只能按获批用途使用，不得提交或随意分享。
