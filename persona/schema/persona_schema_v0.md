# User Simulation Schema for Coding-aware User Simulation Evaluation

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
            # 20 attributes in total that are concrete and coding specific.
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
            # 1-3 attributes directly related to terminal use (e.g., Claude Code, Copilot CLI).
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