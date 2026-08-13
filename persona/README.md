# persona/ — User Simulation (data + docs)

The **User Simulation** system for
coding-agent analysis. The **code** lives in `src/personas/` (the user-simulation package
was merged into it); this directory holds the **data, schema, and tests**.

```
persona/
├── schema/                    # attributes, v0/v1 docs, requirements, and tests
├── persona_data/              # conflict rules, generation scripts, and datasets
└── viewer.html                # self-contained HTML viewer for a persona database
```

## User simulation

The simulation uses the frozen `schema/persona_schema_v1.md`, defining `basic_information`,
`professional_background`, `preference` (Big-Five), `coding-specific`
(concrete/abstract), and `scenario-specific` (terminal/vscode) attributes. The 8-field
professional background supports realistic persona-to-repository and persona-to-task
matching. A persona is rendered into the user simulator's system prompt for use.

### Generate a persona database (saved to JSON)

```bash
# uniform sampling
python -m src.personas --count 100 --seed 0 --out persona/persona_data/personas.json

# skewed sampling via per-attribute value weights
python -m src.personas --count 100 --distribution weights.json --out personas.json
```

`weights.json` maps an attribute to relative weights over its candidate values, e.g.
`{"trait": {"extroverted": 0.7, "introverted": 0.3}}`. Attributes left out are sampled uniformly.

### Generate personas programmatically

```python
from src.personas import PersonaGenerator, Distribution

dist = Distribution(weights={"coding_expertise": {"high": 0.3, "low": 0.7}})
gen = PersonaGenerator(distribution=dist, seed=0)
personas = gen.generate_database(50)
gen.save_database(personas, "personas.json")
# reload later: PersonaGenerator.load_database("personas.json")
```

### Summarize personas into natural-language system prompts (`src.personas.summarize`)

`src/personas/summarize.py` uses an LLM (gpt-5 by default) to rewrite each persona as a
concise, easy-to-understand natural-language description that can be fed **directly** to the
user simulator as its system prompt. The output database mirrors the input but keeps, for
each persona, only the original `basic_information.id` plus the generated `summary`; every
other attribute is dropped.

```bash
python -m src.personas.summarize \
  --input  persona/persona_data/personas.json \
  --output persona/persona_data/summarized_personas.json
```

| flag | default | meaning |
| --- | --- | --- |
| `--input` / `-i` | (required) | input persona database JSON |
| `--output` / `-o` | (required) | output (summarized) database JSON |
| `--model` / `-m` | `gpt-5` | model id used for summarization |
| `--env` | `/home/v-lijiatong/.config/.env` | dotenv file with `OPENAI_API_KEY` / `OPENAI_API_BASE` |
| `--workers` / `-w` | `8` | number of concurrent requests |

Credentials are read from the `--env` dotenv file (or the ambient environment):
`OPENAI_API_KEY` and `OPENAI_API_BASE` (the Azure OpenAI-compatible `/openai/v1` endpoint).
Each summary is written in the second person ("You are …"), captures the persona's identity
and behavioural tendencies in plain prose, and ends by reminding the simulator to stay in
character. Output shape:

```json
{
  "metadata": {"count": 100, "source": "...", "model": "gpt-5", "summarized": true},
  "personas": [
    {"basic_information": {"id": "persona-00000"}, "summary": "You are Diego Tanaka, a 45-year-old hobbyist programmer in India…"}
  ]
}
```

Use programmatically via `summarize_database(input_path, output_path, model="gpt-5")` or
`summarize_persona(persona, client)` from `src.personas.summarize`.

### Drive a user simulator (backbone LLM via `litellm`)

```python
from src.personas import PersonaGenerator, UserSimulator

persona = PersonaGenerator(seed=0).generate_one()
sim = UserSimulator(
    persona=persona,
    model="gpt-4o",            # any litellm-supported model id
    scenario="terminal",       # or "vscode", or None for scenario-agnostic
    task="add retry logic to fetch()",
)

opening = sim.step(observation=None)                 # user's opening prompt
reply = sim.step("Here is the diff I produced...")   # react to agent output
print(sim.is_done)                                   # True once the user signals [DONE]
```

The persona (filtered to the chosen scenario) is rendered into the system prompt via
`persona.to_system_prompt(scenario=...)`. `UserSimulator` accepts a `completion_fn`
override for testing without network access.

### Switchable persona-loading strategy (structured vs. summarized)

The simulator can load the persona into its system prompt in two ways, selected with the
`persona_strategy` argument (mirrored by `Persona.to_system_prompt(strategy=...)`):

| strategy | source | behaviour |
| --- | --- | --- |
| `"structured"` (default) | a structured persona DB (e.g. `personas.json`) | renders the structured attributes (basic info + preferences + coding + the chosen `scenario`) |
| `"summary"` | a summarized DB (e.g. `summarized_personas.json`) | uses the persona's pre-baked natural-language `summary` **verbatim**; `scenario` is ignored |
| `"auto"` | either | uses the `summary` when the persona has one, else falls back to structured |

Both database formats load through the same `PersonaGenerator.load_database(...)` /
`Persona.from_dict(...)` path — a summarized record populates `persona.summary` (and only
`basic_information.id`), while a structured record leaves `summary` unset.

```python
from src.personas import PersonaGenerator, UserSimulator

# (A) structured persona -> render attributes
persona = PersonaGenerator.load_database("persona/persona_data/personas.json")[0]
sim = UserSimulator(persona=persona, scenario="terminal")  # persona_strategy="structured"

# (B) summarized persona -> use the natural-language summary as the system prompt
persona = PersonaGenerator.load_database("persona/persona_data/summarized_personas.json")[0]
sim = UserSimulator(persona=persona, persona_strategy="summary")
# sim.system_prompt == persona.summary (plus the task block, if `task=` was given)
```

A `task` passed to the simulator is still appended in both strategies, so a summarized
persona remains goal-directed.

### Example rendered system prompt

The persona below is `PersonaGenerator(seed=0).generate_one()` rendered with
`scenario="vscode"` (via `persona.to_system_prompt(scenario="vscode")`). The final block
holds the redesigned VS Code **chat-session** attributes (GitHub Copilot Chat style):

```text
You are Diego Tanaka, a 45-year-old hobbyist programmer with a background in bachelor's degree, based in India.
You are interacting with an AI coding agent. Stay fully in character and let the preferences below drive how you write prompts, react to the agent's work, give feedback, and approve or reject changes. Never reveal that you are a simulation or mention this persona description.

## Personality (Big-Five)
- trait: introverted — Social-interaction style; affects message length, chit-chat, and how directly the user engages the agent.
- emotion: angry — Current affective state; modulates tone of feedback and tolerance for friction.
- openness: conventional — Willingness to consider novel or experimental approaches suggested by the agent vs. preferring conventional, well-trodden solutions.
- conscientiousness: easygoing — Degree of organization and attention to detail; high users track edge cases, naming, and cleanliness, low users are easygoing about thoroughness.
- agreeableness: agreeable — Cooperative vs. confrontational stance when the user disagrees with the agent; affects bluntness of feedback and willingness to push back.

## Coding preferences
- prompt_verbosity: concise — Whether a user prefers to use a more verbose prompt to run the agent.
- prompt_structure: structured — Whether a user prefers to list the task in a structured guideline (step 1, step 2...) or unstructured natural language.
- misleading_prior: yes — Whether a user prefers to add its (possibly incorrect) knowledge of the repo to the prompt.
- preferred_coding_language: rust — The preferred program language to solve the problem (if no language is specified).
- trust_in_agent: high — The user's prior trust in the coding agent's competence. High-trust users may grant autonomy and accept larger inferred changes; low-trust users may demand explanations, smaller steps, or explicit justification.
- time_sensitivity: low — How urgently the user needs a working result. High-sensitivity users favor fast, working fixes and may accept tech debt or skipped exploration; low-sensitivity users tolerate longer, more thorough work.
- context_provision: minimal — How much surrounding context (relevant files, error logs, links) the user supplies up front vs. expecting the agent to discover it.
- specification_completeness: underspecified — How completely the requirements are stated. Underspecified users leave acceptance criteria, edge cases, or constraints implicit.
- clarification_responsiveness: responsive — How readily and fully the user answers the agent's clarifying questions during the task.
- review_granularity: line-by-line — How closely the user inspects produced changes: line-by-line diff review vs. a high-level summary.
- explanation_demand: outcome-only — Whether the user wants the agent to justify its reasoning and decisions, or only cares about the final outcome.
- testing_preference: skip-tests — Whether the user expects tests to be written and/or run as part of the change.
- documentation_preference: required — How much inline documentation (comments, docstrings, README updates) the user expects.
- code_style_strictness: lenient — How much the user cares about style conventions, linting, and formatting consistency.
- error_tolerance: critical — How the user reacts when the agent produces a bug or mistake: forgiving and iterative vs. critical and low-patience.
- scope_stability: expanding — Tendency to keep the task fixed vs. introducing new requirements or scope creep mid-interaction.
- tool_permission: permissive — Willingness to let the agent execute commands, install packages, or modify the environment.
- dependency_preference: open-to-deps — Attitude toward adding third-party dependencies vs. solving with existing/standard-library code.
- performance_sensitivity: low — How much the user weighs runtime/efficiency concerns in evaluating a solution.
- feedback_specificity: vague — How precise the user's feedback is when requesting changes: pinpointed and actionable vs. vague and impressionistic.

## Expertise
- coding_expertise: high — General programming skill. High-expertise users can read and critique complex diffs and give precise technical feedback; low-expertise users rely on the agent and struggle to judge correctness.
- repo_expertise: high — Familiarity with the targeted project. High-expertise users know the architecture, conventions, and where things live; low-expertise users are unfamiliar and may give incorrect pointers (interacts with misleading_prior).
- python_expertise: high — The expertise level of the user in the Python programming language. Affects ability to evaluate Python code and the quality of feedback on it.
- java_expertise: low — The expertise level of the user in the Java programming language. Affects ability to evaluate Java code and the quality of feedback on it.
- cpp_expertise: high — The expertise level of the user in the C++ programming language. Affects ability to evaluate C++ code and the quality of feedback on it.
- javascript_expertise: low — The expertise level of the user in the JavaScript programming language. Affects ability to evaluate JavaScript code and the quality of feedback on it.
- typescript_expertise: low — The expertise level of the user in the TypeScript programming language. Affects ability to evaluate TypeScript code and the quality of feedback on it.

## Vscode scenario preferences
- edit_application_mode: review-diffs — How the user applies the agent's proposed edits: reviewing each change in the diff view and accepting/discarding hunks individually vs. letting the agent apply edits directly to the file.
- context_attachment: explicit — Whether the user explicitly attaches context to the chat (e.g., #file, #selection, @workspace references) or relies on the agent automatically using the currently open/focused file.
- chat_mode_preference: inline — Preferred chat surface for issuing requests: inline chat anchored at the cursor in the editor vs. the side-panel chat conversation.
```

## Visualize a persona database (HTML viewer)

`persona/viewer.html` is a **self-contained, dependency-free** viewer (no internet or build
step needed) for any persona database produced by the generator. Open it and load a `.json`
file (e.g. `persona/examples/personas_10000.json`) via the **Load persona database** button.

```bash
# Option A — just open the file in a browser:
xdg-open persona/viewer.html      # Linux
open persona/viewer.html          # macOS
# (or double-click it / drag it into a browser tab)

# Option B — serve the folder (handy on a remote/WSL host), then browse to the printed URL:
python -m http.server 8000        # then open http://localhost:8000/persona/viewer.html
```

It provides four things:

- **Schema Overview** — how the persona is structured (basic / preference / coding / scenario),
  with every attribute's description, scope, and candidate values.
- **Attribute Distributions** — per-attribute value frequencies across the loaded database,
  grouped by level (basic, Big-Five, coding concrete/abstract, terminal, vscode), plus an age histogram.
- **Case Explorer** — search/select an individual persona and inspect all of its attributes.
- **System prompt view** — pick a scenario (`general` / `terminal` / `vscode`) and click
  **View system prompt** to see the exact prompt fed to the user simulator. The renderer mirrors
  `Persona.to_system_prompt()` byte-for-byte, so what you see is what the simulator gets.

## Run the tests

```bash
PYTHONPATH=. PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 pytest persona/schema/tests/ -q
```
