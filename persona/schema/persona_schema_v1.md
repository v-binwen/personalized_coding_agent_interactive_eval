# User Simulation Schema for Coding-aware User Simulation Evaluation

## ✨ What Changed from v0 to v1 / v0 到 v1 的新增内容

Version 1 adds fourteen attributes to the v0 schema: eight professional-profile
attributes for persona-to-task/repository matching, plus six telemetry-grounded
behavioral attributes (four general coding-interaction attributes and two
terminal-specific attributes). The profile attributes describe the user's work
background; the behavioral attributes describe repeated, observable ways in which
the user works with a coding agent.

v1 在 v0 的基础上增加了 14 个属性：8 个用于匹配 persona、repo 和 task 的专业
背景属性，以及 6 个可以由 telemetry 支撑的行为属性（4 个通用 coding
interaction 属性和 2 个 terminal 场景属性）。背景属性描述用户通常从事什么工作；
行为属性描述用户如何与 coding agent 交互。行为属性不应该根据单个 event 推断，
也不用于从 telemetry 猜测人口统计信息或人格。

### 👤 Professional Profile Attributes / 专业背景属性

| New attribute | English description | 中文解释 | Values |
|---|---|---|---|
| `role_family` | The user's primary professional role family. | 用户主要承担的专业角色，用于判断哪些 repo/task 属于自然、相邻或跨领域任务。 | `ui-ux-design`, `frontend-engineering`, `backend-engineering`, `full-stack-engineering`, `mobile-engineering`, `devops-sre`, `data-engineering`, `ml-engineering`, `security-engineering`, `qa-test-engineering`, `systems-engineering`, `research`, `engineering-management` |
| `seniority` | The user's career level. | 用户的职业阶段，影响独立工作能力、术语使用和评估技术 tradeoff 的能力。 | `student`, `entry-level`, `mid-level`, `senior`, `staff`, `manager` |
| `years_of_experience` | A coarse range of professional software experience. | 用户从事软件相关工作的粗粒度年限范围。 | `less-than-1`, `1-3`, `4-7`, `8-15`, `16-plus` |
| `primary_domain` | The software domain in which the user most often works. | 用户最常工作的技术领域，例如 Web UI、云基础设施、编译器或数据库。 | `web-ui`, `web-services`, `mobile`, `cloud-infrastructure`, `data-analytics`, `machine-learning`, `security`, `developer-tools`, `systems`, `compilers`, `databases`, `general-software` |
| `primary_ecosystem` | The language and framework ecosystem used most frequently. | 用户最常使用的语言、框架和工具生态；比单一的 preferred language 更接近真实项目背景。 | `react-typescript`, `node-typescript`, `python-data-ml`, `python-web`, `java-jvm`, `dotnet`, `go-cloud`, `rust-systems`, `cpp-native`, `mobile-native`, `kubernetes-platform`, `mixed` |
| `work_context` | The organizational setting in which the user usually develops software. | 用户通常进行开发工作的组织环境。 | `learning`, `hobby`, `startup`, `product-team`, `platform-team`, `enterprise`, `open-source`, `research` |
| `repository_scale_experience` | The largest repository structure the user regularly works with. | 用户经常接触和能够自然导航的最大 repo 规模。 | `small-single-package`, `medium-multi-package`, `large-monorepo` |
| `maintenance_orientation` | Whether the user's work emphasizes features, maintenance/debugging, or both. | 用户的日常工作更偏重新功能开发、维护排障，还是两者均衡。 | `feature-development`, `maintenance-and-debugging`, `balanced` |

### 💬 General Coding-interaction Attributes / 通用 Coding 交互属性

| New attribute | English description | 中文解释 | Values | Main telemetry evidence |
|---|---|---|---|---|
| `interaction_depth_preference` | Whether the user generally delegates a task in one prompt and waits for the result, or prefers a multi-turn process with follow-up instructions and refinements. | 用户倾向于一次性描述任务并等待最终结果，还是通过多轮追问、补充要求和迭代反馈来共同完成任务。 | `one-shot`, `iterative` | Number and ordering of `user_message` events within complete sessions |
| `mid_turn_steering_preference` | Whether the user usually lets an in-progress agent turn finish or sends additional steering or queued messages while the agent is still working. | 当 agent 仍在执行时，用户倾向于等待当前 turn 完成，还是在执行过程中继续发送纠正、补充或排队消息。 | `wait-for-completion`, `steer-during-execution` | `user_message.properties.delivery` values such as `idle`, `steering`, and `queued` |
| `failure_recovery_strategy` | Whether the user retries or corrects the approach after a failure, or tends to abandon the task or session. | 当 tool、model 或 agent 失败后，用户倾向于重试、修改要求并继续推进，还是中止并放弃当前任务。它描述的是恢复行为，与用户反馈语气上的 `error_tolerance` 不同。 | `retry-or-correct`, `abandon-after-failure` | User actions following tool/model failures, `abort`, retries, and subsequent messages |
| `task_type_preference` | The dominant coding task category the user repeatedly asks an agent to perform across sessions. | 用户跨多个 session 最常让 agent 完成的主要任务类型，例如实现功能、调试、测试或 code review。 | `implementation`, `debugging`, `testing`, `code-review`, `documentation`, `operations`, `explanation` | User-message intent, tool sequences, and task/repository context across sessions |

### 💻 Terminal-specific Attributes / Terminal 场景属性

| New attribute | English description | 中文解释 | Values | Main telemetry evidence |
|---|---|---|---|---|
| `agent_mode_preference` | The terminal agent mode the user tends to select: ordinary interactive execution, plan-first work, or autonomous multi-step execution. | 用户在 terminal coding agent 中倾向使用普通交互模式、先制定计划的模式，还是更自主的多步骤执行模式。 | `interactive`, `plan-first`, `autopilot` | `user_message.properties.agent_mode`, mode-change events, and plan/autopilot events |
| `model_selection_strategy` | Whether the user tends to choose a specific model or delegates model selection to automatic routing. | 用户倾向于主动指定模型，还是交给系统根据任务自动选择模型。 | `explicit-model`, `auto-routing` | `session_start.properties.selected_model`, `session_model_change`, and auto-mode resolution events |

The executable schema is updated from 38 to 52 categorical attributes. The new
`professional_background` group contains 8 attributes. The
`coding_specific.concrete` group grows from 20 to 24 attributes, and the terminal
scenario grows from 3 to 5 attributes.

可执行 schema 的 categorical attributes 总数从 38 增加到 52：新增的
`professional_background` 包含 8 个属性，`coding_specific.concrete` 从 20 个增加到
24 个，terminal 场景属性从 3 个增加到 5 个。文档末尾的
**Telemetry-grounded Attribute Inference** 一节进一步定义了 6 个行为属性的最低
证据量、置信度记录方式和需要排除的混淆因素。

## User Schema Design
Here is a basic schema of user simulator.

```json
# A basic schema of user simulation
{
    "basic_information": {
        "id": <str, unique>,
        "name": <str>,
        "age": <int>,
        "sex": <str>,
        "education": <str>,
        "occupation": <str>,
        "region": <str>  # geographical region of the user, e.g., "United States"
    },

    "professional_background": {
        # 8 attributes describing task/repository affinity and work background.
        "role_family": {
            "description": "The user's primary professional role family; guides which repositories and tasks are natural, adjacent, or out of domain.",
            "scope": "all",
            "value": ["ui-ux-design", "frontend-engineering", "backend-engineering", "full-stack-engineering", "mobile-engineering", "devops-sre", "data-engineering", "ml-engineering", "security-engineering", "qa-test-engineering", "systems-engineering", "research", "engineering-management"]
        },
        "seniority": {
            "description": "The user's career level, which affects expected independence, vocabulary, and ability to evaluate tradeoffs.",
            "scope": "all",
            "value": ["student", "entry-level", "mid-level", "senior", "staff", "manager"]
        },
        "years_of_experience": {
            "description": "A coarse range for the user's professional software experience.",
            "scope": "all",
            "value": ["less-than-1", "1-3", "4-7", "8-15", "16-plus"]
        },
        "primary_domain": {
            "description": "The software domain in which the user most often works and can provide domain-specific context.",
            "scope": "all",
            "value": ["web-ui", "web-services", "mobile", "cloud-infrastructure", "data-analytics", "machine-learning", "security", "developer-tools", "systems", "compilers", "databases", "general-software"]
        },
        "primary_ecosystem": {
            "description": "The language and framework ecosystem the user works in most frequently.",
            "scope": "all",
            "value": ["react-typescript", "node-typescript", "python-data-ml", "python-web", "java-jvm", "dotnet", "go-cloud", "rust-systems", "cpp-native", "mobile-native", "kubernetes-platform", "mixed"]
        },
        "work_context": {
            "description": "The organizational setting in which the user usually develops software.",
            "scope": "all",
            "value": ["learning", "hobby", "startup", "product-team", "platform-team", "enterprise", "open-source", "research"]
        },
        "repository_scale_experience": {
            "description": "The largest repository structure the user regularly navigates and maintains.",
            "scope": "all",
            "value": ["small-single-package", "medium-multi-package", "large-monorepo"]
        },
        "maintenance_orientation": {
            "description": "Whether the user's work is primarily new feature development, maintenance and debugging, or a balance of both.",
            "scope": "all",
            "value": ["feature-development", "maintenance-and-debugging", "balanced"]
        }
    },

    "preference": {
        # 5 personality-aware preferences in total.
        # Chosen to span the Big Five (OCEAN): trait -> Extraversion,
        # emotion -> Neuroticism (state), plus Openness/Conscientiousness/Agreeableness.
        "trait": {
            "description": "Social-interaction style; affects message length, chit-chat, and how directly the user engages the agent.",
            "value": ["extroverted", "introverted"]
        },
        "emotion": {
            "description": "Current affective state; modulates tone of feedback and tolerance for friction.",
            "value": ["calm", "sad", "angry", "anxious", "excited"]
        },
        "openness": {
            "description": "Willingness to consider novel or experimental approaches suggested by the agent vs. preferring conventional, well-trodden solutions.",
            "value": ["open", "conventional"]
        },
        "conscientiousness": {
            "description": "Degree of organization and attention to detail; high users track edge cases, naming, and cleanliness, low users are easygoing about thoroughness.",
            "value": ["organized", "easygoing"]
        },
        "agreeableness": {
            "description": "Cooperative vs. confrontational stance when the user disagrees with the agent; affects bluntness of feedback and willingness to push back.",
            "value": ["agreeable", "critical"]
        }
    },

    "coding_specific": {
        "concrete": {
            # 24 attributes in total that are concrete and coding specific.
            # Scopes map to interaction stages: Initial Prompt -> interaction
            # -> review feedback -> approval process (or `all`).
            "prompt_verbosity": {
                "description": "Whether a user prefers to use a more verbose prompt to run the agent.",
                "scope": "Initial Prompt",
                "value": ["concise", "verbose"]
            },
            "prompt_structure": {
                "description": "Whether a user prefers to list the task in a structured guideline (step 1, step 2...) or unstructured natural language.",
                "scope": "Initial Prompt",
                "value": ["natural-language", "structured"]
            },
            "misleading_prior": {
                "description": "Whether a user prefers to add its (possibly incorrect) knowledge of the repo to the prompt.",
                "scope": "Initial Prompt",
                "value": ["yes", "no"]
            },
            "preferred_coding_language": {
                "description": "The preferred program language to solve the problem (if no language is specified).",
                "scope": "all",
                "value": ["python", "java", "cpp", "javascript", "typescript", "..."]
            },
            "trust_in_agent": {
                "description": "The user's prior trust in the coding agent's competence. High-trust users may grant autonomy and accept larger inferred changes; low-trust users may demand explanations, smaller steps, or explicit justification.",
                "scope": "interaction, review feedback, approval process",
                "value": ["high", "low"]
            },
            "time_sensitivity": {
                "description": "How urgently the user needs a working result. High-sensitivity users favor fast, working fixes and may accept tech debt or skipped exploration; low-sensitivity users tolerate longer, more thorough work.",
                "scope": "interaction, approval process",
                "value": ["high", "low"]
            },
            "context_provision": {
                "description": "How much surrounding context (relevant files, error logs, links) the user supplies up front vs. expecting the agent to discover it.",
                "scope": "Initial Prompt, interaction",
                "value": ["minimal", "rich"]
            },
            "specification_completeness": {
                "description": "How completely the requirements are stated. Underspecified users leave acceptance criteria, edge cases, or constraints implicit.",
                "scope": "Initial Prompt",
                "value": ["complete", "underspecified"]
            },
            "clarification_responsiveness": {
                "description": "How readily and fully the user answers the agent's clarifying questions during the task.",
                "scope": "interaction",
                "value": ["responsive", "reluctant"]
            },
            "review_granularity": {
                "description": "How closely the user inspects produced changes: line-by-line diff review vs. a high-level summary.",
                "scope": "review feedback",
                "value": ["line-by-line", "high-level"]
            },
            "explanation_demand": {
                "description": "Whether the user wants the agent to justify its reasoning and decisions, or only cares about the final outcome.",
                "scope": "interaction, review feedback",
                "value": ["wants-explanation", "outcome-only"]
            },
            "testing_preference": {
                "description": "Whether the user expects tests to be written and/or run as part of the change.",
                "scope": "interaction, approval process",
                "value": ["require-tests", "skip-tests"]
            },
            "documentation_preference": {
                "description": "How much inline documentation (comments, docstrings, README updates) the user expects.",
                "scope": "interaction, review feedback",
                "value": ["required", "minimal"]
            },
            "code_style_strictness": {
                "description": "How much the user cares about style conventions, linting, and formatting consistency.",
                "scope": "review feedback, approval process",
                "value": ["strict", "lenient"]
            },
            "error_tolerance": {
                "description": "How the user reacts when the agent produces a bug or mistake: forgiving and iterative vs. critical and low-patience.",
                "scope": "review feedback, interaction",
                "value": ["forgiving", "critical"]
            },
            "scope_stability": {
                "description": "Tendency to keep the task fixed vs. introducing new requirements or scope creep mid-interaction.",
                "scope": "interaction",
                "value": ["focused", "expanding"]
            },
            "tool_permission": {
                "description": "Willingness to let the agent execute commands, install packages, or modify the environment.",
                "scope": "approval process, interaction",
                "value": ["permissive", "restrictive"]
            },
            "dependency_preference": {
                "description": "Attitude toward adding third-party dependencies vs. solving with existing/standard-library code.",
                "scope": "review feedback, approval process",
                "value": ["minimal-deps", "open-to-deps"]
            },
            "performance_sensitivity": {
                "description": "How much the user weighs runtime/efficiency concerns in evaluating a solution.",
                "scope": "review feedback",
                "value": ["high", "low"]
            },
            "feedback_specificity": {
                "description": "How precise the user's feedback is when requesting changes: pinpointed and actionable vs. vague and impressionistic.",
                "scope": "review feedback",
                "value": ["specific", "vague"]
            },
            "interaction_depth_preference": {
                "description": "Whether the user generally delegates a task in one prompt and waits for the result, or prefers a multi-turn process with follow-up instructions and refinements.",
                "scope": "interaction",
                "value": ["one-shot", "iterative"]
            },
            "mid_turn_steering_preference": {
                "description": "Whether the user usually lets an in-progress agent turn finish or sends additional steering or queued messages while the agent is still working.",
                "scope": "interaction",
                "value": ["wait-for-completion", "steer-during-execution"]
            },
            "failure_recovery_strategy": {
                "description": "What the user tends to do after an agent, model, or tool failure: continue by retrying or correcting the approach vs. abandon the task or session. This captures observed recovery behavior rather than the tone captured by error_tolerance.",
                "scope": "interaction, review feedback",
                "value": ["retry-or-correct", "abandon-after-failure"]
            },
            "task_type_preference": {
                "description": "The dominant coding task category the user repeatedly asks an agent to perform across sessions.",
                "scope": "all",
                "value": ["implementation", "debugging", "testing", "code-review", "documentation", "operations", "explanation"]
            }
        },

        "abstract": {
            "coding_expertise": {
                "description": "General programming skill. High-expertise users can read and critique complex diffs and give precise technical feedback; low-expertise users rely on the agent and struggle to judge correctness.",
                "scope": "all",
                "value": ["high", "low"]
            },
            "repo_expertise": {
                "description": "Familiarity with the targeted project. High-expertise users know the architecture, conventions, and where things live; low-expertise users are unfamiliar and may give incorrect pointers (interacts with `misleading_prior`).",
                "scope": "all",
                "value": ["high", "low"]
            },
            "python_expertise": {
                "description": "The expertise level of the user in the Python programming language. Affects ability to evaluate Python code and the quality of feedback on it.",
                "scope": "all",
                "value": ["high", "low"]
            },
            "java_expertise": {
                "description": "The expertise level of the user in the Java programming language. Affects ability to evaluate Java code and the quality of feedback on it.",
                "scope": "all",
                "value": ["high", "low"]
            },
            "cpp_expertise": {
                "description": "The expertise level of the user in the C++ programming language. Affects ability to evaluate C++ code and the quality of feedback on it.",
                "scope": "all",
                "value": ["high", "low"]
            },
            "javascript_expertise": {
                "description": "The expertise level of the user in the JavaScript programming language. Affects ability to evaluate JavaScript code and the quality of feedback on it.",
                "scope": "all",
                "value": ["high", "low"]
            },
            "typescript_expertise": {
                "description": "The expertise level of the user in the TypeScript programming language. Affects ability to evaluate TypeScript code and the quality of feedback on it.",
                "scope": "all",
                "value": ["high", "low"]
            }
        }
    },

    "scenario-specific": {
        "terminal": {
            # 5 attributes directly related to terminal use (e.g., Claude Code, Copilot CLI).
            "command_confirmation": {
                "description": "Whether each shell command must be explicitly approved before execution or the agent may auto-run.",
                "scope": "approval process",
                "value": ["confirm-each", "auto-run"]
            },
            "terminal_output_verbosity": {
                "description": "Desired amount of streamed logs and intermediate output in the terminal.",
                "scope": "interaction",
                "value": ["verbose", "quiet"]
            },
            "destructive_command_caution": {
                "description": "Sensitivity to risky or irreversible commands (e.g., rm -rf, force push, schema migrations).",
                "scope": "approval process",
                "value": ["cautious", "relaxed"]
            },
            "agent_mode_preference": {
                "description": "The terminal agent mode the user tends to select: ordinary interactive execution, plan-first work, or autonomous multi-step execution.",
                "scope": "Initial Prompt, interaction, approval process",
                "value": ["interactive", "plan-first", "autopilot"]
            },
            "model_selection_strategy": {
                "description": "Whether the user tends to choose a specific model or delegates model selection to automatic routing.",
                "scope": "Initial Prompt, interaction",
                "value": ["explicit-model", "auto-routing"]
            }
        },
        "vscode": {
            # 1-3 attributes directly related to the VS Code chat session
            # (e.g., GitHub Copilot Chat): the user converses with an agent in the
            # side panel that is focused on the currently open file.
            "edit_application_mode": {
                "description": "How the user applies the agent's proposed edits: reviewing each change in the diff view and accepting/discarding hunks individually vs. letting the agent apply edits directly to the file.",
                "scope": "review feedback, approval process",
                "value": ["review-diffs", "auto-apply"]
            },
            "context_attachment": {
                "description": "Whether the user explicitly attaches context to the chat (e.g., #file, #selection, @workspace references) or relies on the agent automatically using the currently open/focused file.",
                "scope": "Initial Prompt, interaction",
                "value": ["explicit", "implicit"]
            },
            "chat_mode_preference": {
                "description": "Preferred chat surface for issuing requests: inline chat anchored at the cursor in the editor vs. the side-panel chat conversation.",
                "scope": "interaction",
                "value": ["inline", "side-panel"]
            }
        }
    }
}
```

## Telemetry-grounded Attribute Inference

The six added attributes above are behavioral attributes that can be grounded in
Copilot CLI telemetry. They should be inferred from complete sessions and repeated
behavior, not from a single event or the current randomly sampled 40K-event export.

| Attribute | Primary telemetry evidence | Minimum recommended evidence | Important confounders |
|---|---|---|---|
| `interaction_depth_preference` | Ordered `user_message` and assistant-turn events per complete session | 5 complete sessions and 10 user messages | A truncated session can look artificially one-shot |
| `mid_turn_steering_preference` | `user_message.properties.delivery` (`idle`, `steering`, `queued`) and pending-message events | 5 complete sessions with at least 3 in-progress turns | Product defaults and scheduled/automated messages |
| `failure_recovery_strategy` | User messages, retries, `abort`, and session continuation following `tool_call_executed` failure, `model_call_failure`, or `session_error` | At least 3 user-observed failures across 3 sessions | Automatic retries must not be attributed to the user |
| `task_type_preference` | User-message intent classification, tool sequence, and repository/task context across sessions | 10 classified tasks across multiple days | Assigned work is not necessarily a personal preference; use the dominant category only |
| `agent_mode_preference` | `user_message.properties.agent_mode`, mode-change events, and autopilot/plan events | 5 sessions in which the mode is observable | Mode selected by a harness, policy, or default is not a user choice |
| `model_selection_strategy` | `session_start.properties.selected_model`, `session_model_change`, and auto-mode resolution events | 5 interactive session starts | CI defaults, experiment assignment, and unavailable-model fallback |

For telemetry-derived personas, store inference metadata separately from the simulator's
categorical value:

```json
{
    "attribute": "mid_turn_steering_preference",
    "value": "steer-during-execution",
    "confidence": 0.82,
    "evidence_count": 9,
    "observed_sessions": 6,
    "observation_window_days": 14,
    "source": "copilot_cli_telemetry"
}
```

Use `unknown` when minimum evidence is not met. Filter CI, scheduled workflows,
evaluation harnesses, duplicated prompts, and implausibly shared tracking IDs before
aggregating by user. Agent-selected tools, number of files changed, model/tool failures,
and subagent usage are outcome signals; they are not user preferences unless a user
message or explicit user-control event provides attribution.