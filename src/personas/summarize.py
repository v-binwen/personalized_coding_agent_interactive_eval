"""Persona -> natural-language summary transformer.

Reads a persona database (as produced by :mod:`src.personas` /
``PersonaGenerator.save_database``) and uses an LLM (gpt-5 by default, served
through the Azure OpenAI-compatible ``/openai/v1`` endpoint) to rewrite every
persona as a concise, easy-to-understand natural-language description that can be
fed *directly* to the user simulator as its system prompt.

The output database mirrors the input but keeps, for each persona, only the
original ``basic_information.id`` plus the generated ``summary``; every other
attribute is dropped.

Usage::

    python -m src.personas.summarize \
        --input  persona/persona_data/personas.json \
        --output persona/persona_data/summarized_personas.json

Credentials are read from a dotenv file (default ``/home/v-lijiatong/.config/.env``)
or the ambient environment: ``OPENAI_API_KEY`` and ``OPENAI_API_BASE``.
"""

from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional

from .persona import Persona
from .schema import DEFAULT_SCHEMA, SCENARIOS, PersonaSchema

DEFAULT_ENV_PATH = "/home/v-lijiatong/.config/.env"
DEFAULT_MODEL = "gpt-5"

# Instruction given to the summariser model. The model is asked to produce a
# self-contained, second-person system prompt that the user simulator can adopt
# verbatim to roleplay the persona while interacting with an AI coding agent.
SYSTEM_INSTRUCTION = (
    "You convert a structured software-user persona into a concise, natural-language "
    "system prompt for a user simulator. The simulator will adopt your text verbatim "
    "to roleplay this person while interacting with an AI coding agent.\n\n"
    "Write in the second person ('You are ...'). Produce a few short, flowing "
    "paragraphs (no bullet lists, no headers, no attribute=value pairs). Weave the "
    "persona's identity and—more importantly—its behavioural tendencies into natural "
    "prose: how they write prompts, how much context they give, how they review and "
    "give feedback, how they approve changes, their personality and mood, their "
    "expertise, and any tool/terminal/editor habits. Keep only what shapes behaviour; "
    "drop attribute names and jargon in favour of plain language. Be faithful to every "
    "value given—do not invent traits or omit ones that would change behaviour. End "
    "with a sentence reminding the simulator to stay in character and never reveal that "
    "it is a simulation. Aim for roughly 150-250 words."
)


def _load_env(env_path: Optional[str]) -> None:
    """Load credentials from a dotenv file if present (ambient env still wins)."""
    if env_path and Path(env_path).exists():
        try:
            from dotenv import load_dotenv
        except ImportError:  # pragma: no cover - dotenv is a light dependency
            return
        load_dotenv(env_path)


def render_persona_detail(persona: Persona, schema: PersonaSchema = DEFAULT_SCHEMA) -> str:
    """Render a persona's full attribute set (every group + both scenarios) as text.

    This is the source material handed to the summariser; it lists each attribute
    with its chosen value and human-readable description so the model has the full
    behavioural picture in one place.
    """
    specs = schema.categorical_specs()
    lines: List[str] = []

    bi = persona.basic_information
    lines.append("# Identity")
    for key in ("name", "age", "sex", "education", "occupation", "region"):
        if bi.get(key) not in (None, ""):
            lines.append(f"- {key}: {bi[key]}")

    def render_group(title: str, values: Dict[str, str]) -> None:
        if not values:
            return
        lines.append("")
        lines.append(f"# {title}")
        for name, value in values.items():
            spec = specs.get(name)
            desc = f" — {spec.description}" if spec else ""
            lines.append(f"- {name}: {value}{desc}")

    render_group("Professional background", persona.professional_background)
    render_group("Personality (Big-Five)", persona.preference)
    render_group("Coding preferences", persona.coding_concrete)
    render_group("Expertise", persona.coding_abstract)
    for scenario in SCENARIOS:
        render_group(
            f"{scenario.capitalize()} scenario preferences",
            persona.scenario_specific.get(scenario, {}),
        )

    return "\n".join(lines)


def summarize_persona(
    persona: Persona,
    client: Any,
    model: str = DEFAULT_MODEL,
    schema: PersonaSchema = DEFAULT_SCHEMA,
) -> str:
    """Call the LLM to turn one persona into a natural-language system prompt."""
    detail = render_persona_detail(persona, schema)
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_INSTRUCTION},
            {"role": "user", "content": detail},
        ],
    )
    return response.choices[0].message.content.strip()


def _build_client(env_path: Optional[str]) -> Any:
    _load_env(env_path)
    api_key = os.environ.get("OPENAI_API_KEY")
    base_url = os.environ.get("OPENAI_API_BASE")
    if not api_key:
        raise RuntimeError(
            "OPENAI_API_KEY not found; set it in the environment or the --env dotenv file."
        )
    from openai import OpenAI

    return OpenAI(api_key=api_key, base_url=base_url)


def summarize_database(
    input_path: Path,
    output_path: Path,
    *,
    model: str = DEFAULT_MODEL,
    env_path: Optional[str] = DEFAULT_ENV_PATH,
    workers: int = 8,
    schema: PersonaSchema = DEFAULT_SCHEMA,
) -> Path:
    """Summarise every persona in ``input_path`` and write the reduced DB to ``output_path``."""
    data = json.loads(Path(input_path).read_text(encoding="utf-8"))
    records = data["personas"] if isinstance(data, dict) else data
    personas = [Persona.from_dict(r) for r in records]
    client = _build_client(env_path)

    summaries: List[Optional[str]] = [None] * len(personas)

    def work(index: int) -> tuple[int, str]:
        return index, summarize_persona(personas[index], client, model=model, schema=schema)

    done = 0
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = [pool.submit(work, i) for i in range(len(personas))]
        for future in as_completed(futures):
            index, summary = future.result()
            summaries[index] = summary
            done += 1
            print(f"  summarized {done}/{len(personas)}", end="\r", flush=True)
    if personas:
        print()

    out_personas: List[Dict[str, Any]] = []
    for persona, summary in zip(personas, summaries):
        out_personas.append(
            {
                "basic_information": {"id": persona.id},
                "summary": summary,
            }
        )

    payload: Dict[str, Any] = {
        "metadata": {
            "count": len(out_personas),
            "source": str(input_path),
            "model": model,
            "summarized": True,
        },
        "personas": out_personas,
    }
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return output_path


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Summarise a persona database into natural-language system prompts via an LLM."
    )
    parser.add_argument("--input", "-i", type=Path, required=True, help="input persona database JSON")
    parser.add_argument("--output", "-o", type=Path, required=True, help="output (summarized) database JSON")
    parser.add_argument("--model", "-m", default=DEFAULT_MODEL, help=f"model id (default: {DEFAULT_MODEL})")
    parser.add_argument(
        "--env", type=str, default=DEFAULT_ENV_PATH, help="dotenv file with OPENAI_API_KEY/OPENAI_API_BASE"
    )
    parser.add_argument("--workers", "-w", type=int, default=8, help="concurrent requests")
    args = parser.parse_args(argv)

    print(f"Summarizing {args.input} with {args.model} ...")
    path = summarize_database(
        args.input,
        args.output,
        model=args.model,
        env_path=args.env,
        workers=args.workers,
    )
    print(f"Wrote summarized database to {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
