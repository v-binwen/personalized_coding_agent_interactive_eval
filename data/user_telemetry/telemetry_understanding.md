# Copilot CLI Telemetry 理解指南

本文用 plain language 解释 Copilot CLI telemetry 中的 `session`、`event`、常见字段，以及当前本地数据能和不能回答的问题。

## 1. Session 和 Event 是什么

可以把它们理解成：

- **Session** = 用户打开 Copilot CLI 后进行的一段工作过程。
- **Event** = 这段工作过程中发生的一件具体事情。
- 一个 session 通常包含很多 events。

例如，用户打开 CLI，让 Copilot 修改一个 bug，期间经过两轮交流并调用了几个工具，这整体算一个 **session**；用户发消息、agent 回复、执行命令等分别是一个个 **event**。

## 2. 一个简化的 Session 示例

```text
Session abc-123
│
├─ session_start
│  用户启动 Copilot CLI
│
├─ user_message
│  用户说："帮我修复登录失败的问题"
│
├─ assistant_turn_start
│  Agent 开始处理这一轮请求
│
├─ assistant_message
│  Agent 说："我先检查登录相关代码"
│
├─ tool_call_executed
│  Agent 调用搜索工具查找 login
│
├─ tool_call_executed
│  Agent 读取 auth.ts
│
├─ permission_prompt
│  Agent 请求用户批准某个操作
│
├─ assistant_message
│  Agent 说："问题是 token 过期后没有刷新"
│
├─ tool_call_executed
│  Agent 修改 auth.ts
│
├─ tool_call_executed
│  Agent 运行测试
│
├─ assistant_turn_end
│  这一轮处理结束
│
└─ session_shutdown
	 用户退出 CLI，session 结束
```

## 3. 常见 Event 的含义

| Event | Plain-language meaning |
|---|---|
| `session_start` | 用户启动了一次 Copilot CLI 工作过程 |
| `session_resume` | 用户恢复之前保存的 session |
| `session_idle` | 一段时间没有新操作 |
| `session_shutdown` | CLI 或 session 结束 |
| `user_message` | 用户发送了一条消息或 prompt |
| `assistant_turn_start` | Agent 开始处理一轮请求 |
| `assistant_message` | Agent 向用户输出了一条消息 |
| `assistant_turn_end` | Agent 完成这一轮处理 |
| `tool_call_executed` | Agent 调用了命令、文件读取、搜索、编辑或其他工具 |
| `permission_prompt` | CLI 请求用户批准一个操作 |
| `tools_available` | CLI 告诉 model 当前有哪些 tools 可用 |
| `assistant_usage` | 一次 model call 使用的 tokens、时间和费用 |
| `session_usage_info` | 当前上下文中的 system、conversation 和 tool-definition tokens |
| `model_resolution_info` | CLI 最终选择了哪个 model |
| `model_call_failure` | Model request 失败，例如 timeout 或 HTTP error |
| `memory_usage` | CLI process 的 memory usage |
| `memory_tool` | Agent 使用了 memory 功能 |
| `memory_retrieval` | Agent 从 memory 中取回相关信息 |
| `session_compaction_start` | Context 太长，开始压缩历史消息 |
| `session_compaction_complete` | Context compaction 完成 |
| `skill_invoked` | Agent 调用了一个 skill |
| `subagent_started` | Main agent 启动了一个 subagent |
| `subagent_completed` | Subagent 完成任务 |
| `mcp_server_setup` | CLI 正在连接或配置 MCP server |
| `mcp_server_error` | MCP server 出现错误 |
| `bash_shutdown` | 一个 shell/bash process 被关闭 |
| `abort` | 用户或系统中止了当前操作 |

## 4. 每条 Telemetry 大致长什么样

每一行 JSONL 代表一个 event，通常具有相同的 top-level envelope：

```json
{
	"id": "event-identifier",
	"timestamp": "2026-07-11T05:00:00Z",
	"kind": "tool_call_executed",
	"created_at": "2026-07-11T04:59:59Z",
	"session_id": "abc-123",
	"copilot_tracking_id": "user-tracking-id",
	"model_call_id": "response-456",
	"properties": {
		"tool_name": "bash",
		"arguments": "npm test",
		"result": "12 tests passed",
		"result_type": "SUCCESS"
	},
	"metrics": {
		"duration_ms": 3400,
		"result_length": 15
	},
	"features": {
		"feature_flag_name": "enabled"
	},
	"client": {
		"cli_version": "...",
		"os_platform": "..."
	}
}
```

各部分的含义：

- `kind`：发生了什么，例如 `user_message` 或 `tool_call_executed`。
- `session_id`：属于哪一次 CLI 工作过程。
- `model_call_id`：关联到哪一次 model response。
- `properties`：event-specific details，例如消息、tool input、result 或 model。
- `metrics`：数字测量，例如 duration、token count、content length。
- `features`：当时启用的 experiment 和 feature flags。
- `client`：CLI version、OS、Node version 等客户端环境。
- `timestamp`：Hydro/Kusto ingestion time。
- `created_at`：CLI 产生 event 的时间。

`properties` 和 `metrics` 会随着 `kind` 改变。例如：

- `user_message` 关注 `content`、attachment 和 `content_length`。
- `assistant_message` 关注 `content`、model、turn ID 和 tool request count。
- `tool_call_executed` 关注 `tool_name`、`arguments`、`result/error`、`result_type` 和 `duration_ms`。
- `assistant_usage` 关注 input/output/cache/reasoning tokens、duration 和 cost。
- `permission_prompt` 关注 permission type 和 user response。

## 5. Main Telemetry 和 Restricted Telemetry

这两张表不是完全无关的两批 telemetry，也不是可以通过 row `id` 严格一一对应的两组 attributes。更准确的理解是：

- 它们是同一个 Copilot CLI event stream 的两个 projections。
- Main table 保留 non-restricted operational fields。
- Restricted table 对 eligible events 增加 raw content、repository、path、tool result 等敏感 fields。
- 两张表分别采样和写入，不能假设每个 event 都同时存在于两张表。
- 跨表近似匹配可使用 `session_id + kind + created_at/timestamp + model_call_id`，但没有 guaranteed 1:1 event key。

本地两份 20K sample 的实测结果：

| Join signal | Overlap |
|---|---:|
| Exact event `id` | 0 |
| Shared `session_id` | 1,574 |
| Shared `model_call_id` | 345 |
| Approximate same logical event | 821 |

在这 821 个 approximate matches 中，Restricted row 有更多 `properties` keys 的有 815 个；常见新增字段包括 `repository`、`branch`、`git_root`、`content`、`result` 和 `tool_schemas`。对应的 `metrics`、`features` 和 `client` key sets 基本相同。

### Main telemetry

Main telemetry 更像 operational record：它告诉我们发生了什么、耗时多少、内容多长，但通常不保留敏感正文。

例如：

```text
kind = user_message
content_length = 42
```

它可能只说明用户发送了 42 个字符，而不告诉我们具体内容。

### Restricted telemetry

Restricted telemetry 可能包含实际内容，例如：

- 用户具体说了什么：`user_message.properties.content`
- Assistant 具体回复了什么：`assistant_message.properties.content`
- Tool input：`tool_call_executed.properties.arguments`
- Tool output：`tool_call_executed.properties.result`
- Tool error：`tool_call_executed.properties.error`
- Repository、branch 或 client environment 信息

例如：

```text
kind = user_message
content = "Please fix the login timeout bug"
```

这些字段属于 sensitive/restricted data，只能按获批用途使用。

## 6. Prompt Coverage：哪些 Prompt 真的存在

对本地 40,000 行样本做字段级扫描后：

| Content type | Events | Events with content |
|---|---:|---:|
| User messages | 665 | 396 |
| Assistant messages | 4,264 | 622 |
| Tool calls | 7,452 | 5,937 with arguments |
| Tool calls | 7,452 | 4,456 with results |
| Explicit agent system prompt | - | 0 |

因此需要区分：

- Viewer 可以完整展示本地 JSONL 中已经存在的字段。
- 不是每个 `user_message` 或 `assistant_message` event 都包含正文。
- 当前两张表都没有 `system_prompt`、`system_message`、`instructions` 或 `prompt` 正文字段。
- `metrics.system_tokens` 只是 system prompt 的 token count，不是 prompt text。
- `features.*system*` 和 `features.*prompt*` 通常是 feature flags，不是实际 prompt。
- `tools_available.properties.tool_schemas` 可能包含 tool schemas，但不是 agent system prompt。
- User message 或 tool result 中出现 “system prompt” 字样，只代表内容在讨论 system prompt，不代表 telemetry 单独采集了 active system prompt。

所以，**当前下载的这两份 20K sample 不能还原 agent 实际收到的完整 system prompt**。但这不代表 Hydro 中没有其他可用数据源。

### System prompt 所在的其他表

当前推荐的数据源是：

```text
copilot_api_v0_restricted_llm_body
```

这是 CAPI server-side restricted table，不是 CLI runtime 自己发出的 telemetry。它包含：

- `CAPI_REQUEST_BODY`：full LLM request JSON，包括 system prompt、messages 和 tool definitions。
- `CAPI_RESPONSE_BODY`：full model response/completion，包括 tool calls。

Join path：

```text
copilot_cli_v0_restricted_telemetry
	kind == "assistant_message"
	properties.request_id
				↓
copilot_api_v0_restricted_llm_body.github_request_id
```

当时的 table discovery 只使用了 `TableName startswith "copilot_cli"`，因此会漏掉以 `copilot_api_` 开头的这张表。该表 retention 约 2 天，所以 2026-07-11 的 LLM bodies 在 2026-07-28 已经过期，不能再补回当时的 system prompts。以后需要在 session 发生后尽快导出。

旧文档中的 `copilot_cli_v0_model_call` 和 `copilot_cli_v0_restricted_tool_call` 已于 2026-04 停止填充。当前应使用：

- LLM bodies：`copilot_api_v0_restricted_llm_body`
- Tool calls：`copilot_cli_v0_restricted_telemetry | where kind == "tool_call_executed"`

## 7. 当前 Session Timeline 是否完整

本地下载对两张表分别执行：

```kql
| where timestamp > ago(1h)
| take 20000
```

这个 query 没有按 session 扩展，也没有保证取到 session 的开头和结尾。因此：

- Viewer 没有丢掉本地 40,000 行中的字段。
- 一个 session timeline 展示的是该 session 在本地 sample 中出现的 events。
- Session 的 earlier steps、later steps 或中间 events 可能没有被 `take 20000` 选中。
- 当前 timeline 不能视为完整 conversation transcript。

若要获得完整 session，需要先选定 `session_id`，再回 Kusto 查询该 session 的全部 events。若要获得完整 agent system prompt，还需要找到明确记录 API request messages/system prompt 的数据源或 runtime session log；当前两张 telemetry 表无法恢复它。

## 8. 如何使用本地 Viewer

启动：

```bash
cd UserSimulation/data/user_telemetry/telemetry_visualization
python3 server.py
```

打开：

- Event browser：<http://127.0.0.1:8765/>
- Aggregate overview：<http://127.0.0.1:8765/overview>

推荐阅读流程：

1. 在左侧选择一个 session。
2. 在右侧按时间查看该 session 的 events。
3. 点击 event 查看所有 JSON fields。
4. 默认查看 redacted JSON。
5. 仅在确有需要时点击 **Show raw values** 查看源数据中的 restricted values。

Raw view 可能包含 user prompt、assistant response、tool arguments/result、repository 和 client 信息。不要截图、提交、上传或在未获批环境中分享这些内容。
