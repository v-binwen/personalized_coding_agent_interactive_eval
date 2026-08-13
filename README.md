# User Simulation

A **user-simulation** framework for evaluating coding agents. Instead of treating a
coding agent as a benchmark solver, User Simulation models the **human on the other side
of the keyboard**: a population of simulated developers, each with a distinct
personality and set of coding-interaction preferences, that drive the agent and react
to its work the way real users do.

The library lets you:

- **Define** a rich persona attribute space (personality + coding preferences + expertise).
- **Sample** large, diverse persona databases (uniform or with custom skew).
- **Render** any persona into a system prompt and **simulate** it against a coding agent.
- **Visualize** the persona schema, the sampled database, the task corpus, and eval runs.

## Motivation

Most coding-agent benchmarks fix a single "average" user and a static task set. Real usage
is the opposite: a *diverse population* of developers, each with their own goals, habits,
and tolerance for friction. Simulating that population unlocks evaluation that static
benchmarks can't reach:

1. **Task diversity & more realistic task data.** Different personas ask for different
   things, in different ways — so persona-conditioned generation yields a broader, more
   lifelike distribution of tasks and prompts than a hand-curated benchmark, and surfaces
   realistic interaction data (under-specified asks, mid-task scope changes, follow-ups).

2. **Robustness of Copilot performance.** The same task phrased by a terse skeptic, a
   verbose beginner, or an adversarial QA engineer stresses the agent very differently.
   Sweeping personas measures how *stable* performance is across user styles, not just on
   one idealized prompt.

3. **Quality *and* personalization evaluation.** Beyond "did it solve the task" (quality),
   we can ask "did it adapt to *this* user" (personalization) — e.g. honoring a user's
   testing, review-granularity, or explanation preferences — which a one-size-fits-all
   benchmark cannot capture.

4. **Population-level usability, not just individual-level.** Aggregating outcomes over a
   sampled population gives a usability signal for the *whole user base* (and for specific
   segments: novices vs. experts, cautious vs. permissive), rather than a single anecdotal
   trajectory.

5. **Closer to real online A/B testing.** A controllable, reproducible population of
   simulated users approximates an online A/B test — compare agent versions or prompting
   strategies across the same persona distribution, offline, before shipping to real users.

## Repository layout

```
src/personas/        # the user-simulation library (the core of this repo)
  schema.py          #   persona attribute space (PersonaSchema, DEFAULT_SCHEMA)
  persona.py         #   Persona — a single instantiated simulated user
  generator.py       #   PersonaGenerator / Distribution — sample persona databases
  simulator.py       #   UserSimulator — litellm-backed step(observation)->action loop
  summarize.py       #   rewrite a persona into a natural-language system prompt
  __main__.py        #   CLI: python -m src.personas ...
  profiles/          #   lightweight developer-profile JSONs
persona/             # persona data, schema doc, and the standalone HTML viewer
   schema/                  #   frozen attributes, schema docs, requirements, and tests
   persona_data/            #   conflict rules, generators, and generated persona datasets
  viewer.html              #   self-contained persona-database viewer (no server needed)
persona_benchmark/         # frozen persona attributes, benchmark config, and PLAN.md
src/task-generator/  # builds coding tasks and injects personas into them
src/harbor/          # runs a persona (played by an agent) against the Copilot CLI
src/viz/             # builders for the self-contained eval workspace (data/viz/index.html)
data/viz/index.html  # the all-in-one dashboard: PersonaSchema · Personas · Tasks · Eval
```

## The persona schema

Every simulated user is a fully-instantiated point in the frozen v1 multi-level attribute
space (see [persona/schema/persona_schema_v1.md](persona/schema/persona_schema_v1.md)). A persona is rendered
into the user simulator's system prompt via `Persona.to_system_prompt(scenario=…)`.

| Level | What it captures |
| --- | --- |
| `basic_information` | Identity only — id, name, age, sex, education, occupation, region. Does not drive behaviour. |
| `professional_background` | 8 role, seniority, domain, ecosystem, work-context, and repository-affinity attributes used for persona-task matching. |
| `preference` | The 5 **Big-Five (OCEAN)** personality traits — set tone, message length, and how the user pushes back. |
| `coding_specific.concrete` | 24 observable coding-interaction preferences (verbosity, trust, testing, interaction depth, steering, recovery, …). |
| `coding_specific.abstract` | 7 latent expertise levels (overall, repo, and per-language) that shape how well the user can judge the agent's work. |
| `scenario_specific` | Extra preferences that only apply to a **terminal** CLI agent or a **vscode** chat session. |

The frozen v1 schema contains 52 categorical attributes. Newly generated persona databases
record `"schema_version": "persona-v1"` in their metadata. Older v0 JSON files remain
loadable, but they do not contain `professional_background` or the v1 behavioral additions.

## Install

```bash
pip install -r persona/schema/requirements.txt    # litellm>=1.0, pytest>=7.0
```

The package imports without `litellm` installed; it's only required when you actually
drive a `UserSimulator` against a backbone LLM.

## Generate a persona database

```bash
# uniform sampling
python -m src.personas --count 100 --seed 0 --out persona/persona_data/personas.json

# skewed sampling via per-attribute value weights
python -m src.personas --count 100 --distribution weights.json --out personas.json
```

`weights.json` maps an attribute to relative weights over its candidate values, e.g.
`{"trait": {"extroverted": 0.7, "introverted": 0.3}}`. Attributes left out are sampled
uniformly. Programmatically:

```python
from src.personas import PersonaGenerator, Distribution

dist = Distribution(weights={"coding_expertise": {"high": 0.3, "low": 0.7}})
gen = PersonaGenerator(distribution=dist, seed=0)
personas = gen.generate_database(50)
gen.save_database(personas, "personas.json")
# reload later: PersonaGenerator.load_database("personas.json")
```

## Drive a user simulator

`UserSimulator` wraps a backbone LLM (via `litellm`) and a `Persona`, exposing a generic,
scenario-agnostic `step(observation) -> action` loop: the simulated user *receives*
information from the coding agent and *acts* by producing the next user message.

```python
from src.personas import PersonaGenerator, UserSimulator

persona = PersonaGenerator(seed=0).generate_one()
sim = UserSimulator(
    persona=persona,
    model="gpt-4o",            # any litellm-supported model id
    scenario="terminal",       # or "vscode", or None for scenario-agnostic
    task="add retry logic to fetch()",
)

opening = sim.step(observation=None)                  # the user's opening prompt
reply   = sim.step("Here is the diff I produced...")  # react to the agent's output
print(sim.is_done)                                    # True once the user signals [DONE]
```

Pass `completion_fn=` to inject a fake completion for testing without network access.

### Structured vs. summarized persona loading

`persona_strategy` (mirrored by `Persona.to_system_prompt(strategy=…)`) selects how the
persona is loaded into the system prompt:

| strategy | source | behaviour |
| --- | --- | --- |
| `"structured"` (default) | a structured DB (e.g. `personas_100.json`) | renders the structured attributes (basic + preferences + coding + the chosen `scenario`) |
| `"summary"` | a summarized DB (e.g. `summarized_personas.json`) | uses the persona's pre-baked natural-language `summary` **verbatim**; `scenario` ignored |
| `"auto"` | either | uses the `summary` when present, else falls back to structured |

### Summarize personas into natural-language prompts

`src/personas/summarize.py` uses an LLM to rewrite each persona as a concise,
second-person description (“You are …”) that can be fed **directly** to the simulator as
its system prompt:

```bash
python -m src.personas.summarize \
   --input  persona/persona_data/personas.json \
   --output persona/persona_data/summarized_personas.json
```

See [persona/README.md](persona/README.md) for the full flag list and credential setup.

## Visualize

Two self-contained, dependency-free HTML views (no build step):

1. **The dashboard** — [data/viz/index.html](data/viz/index.html): an all-in-one workspace
   with tabs for **🧬 PersonaSchema** (the attribute schema), **🎭 Personas** (whole-DB
   distributions + browsable cards), **🗂️ Task library**, and **📊 Eval results**.
   Regenerate it with the builders in `src/viz/` (`build_index.py`, `build_schema.py`, …).

2. **The standalone persona viewer** — [persona/viewer.html](persona/viewer.html): load any
   persona database JSON to inspect the schema, attribute distributions, a per-persona
   explorer, and the exact rendered system prompt.

```bash
# serve the repo and browse (works on a remote/WSL host):
python -m http.server 8000
# then open:
#   http://localhost:8000/data/viz/index.html        (dashboard)
#   http://localhost:8000/persona/viewer.html         (standalone viewer)
```

## Downstream: tasks & eval

The persona library feeds a full evaluation pipeline:

- `src/task-generator/` assembles coding tasks and injects a persona into each task's
  instruction (`inject_persona.py`).
- `src/harbor/` runs a persona (played by a driver agent) against the **GitHub Copilot CLI**
  and scores the trajectory, capturing both sides of the interaction.

See `src/README.md`, `src/task-generator/README.md`, and `note/task-taxonomy.md` for the
task taxonomy and the end-to-end flow.

For the versioned persona storage policy, telemetry-to-persona promotion boundary,
multi-turn runner design, benchmark manifest, metrics, and implementation phases, see
[`persona_benchmark/PLAN.md`](persona_benchmark/PLAN.md). Official eval
cohorts belong in `persona/datasets/benchmark/`; private telemetry inference artifacts
belong in the Git-ignored `data/user_telemetry/persona_inference/` directory.
