#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import heapq
import json
import math
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


REPO_TOP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_TOP))

from src.scripts.select_deepswe_candidates import score_case as score_deepswe_case  # noqa: E402
from src.scripts.select_swebench_verified_candidates import score_case as score_swe_case  # noqa: E402


DEFAULT_PERSONA_DB = REPO_TOP / "persona/persona_data/generated/persona-v1-seed-20260805"
SWE_ROOT = REPO_TOP / "src/harbor/swebench-verified-raw/swe-bench-verified"
DEEPSWE_ROOT = REPO_TOP / "src/harbor/deepswe-raw/tasks"
DEFAULT_OUT_PREFIX = REPO_TOP / "paper_material/task_persona_pair_selection"
SOURCE_LABELS = {
    "swebench": "SWE-bench Verified",
    "deepswe": "DeepSWE",
}


DOMAIN_KEYWORDS = {
    "web": [
        "django",
        "fastapi",
        "flask",
        "http",
        "request",
        "response",
        "redirect",
        "url",
        "route",
        "middleware",
    ],
    "frontend_ui": ["html", "render", "rendering", "widget", "css", "dom", "browser"],
    "auth_security": [
        "authentication",
        "permission",
        "security",
        "csrf",
        "taint",
        "bandit",
        "policy",
        "login",
        "password",
    ],
    "testing": ["pytest", "fixture", "unittest", "test runner", "test framework", "vitest", "testem", "mobly"],
    "tooling": ["cli", "config", "cache", "logging", "lint", "pylint", "sphinx", "warning", "deprecation"],
    "math": ["sympy", "latex", "mathml", "matrix", "polynomial", "algebra", "equation", "morse"],
    "data_ml": ["scikit", "sklearn", "numpy", "pandas", "astropy", "dataframe", "estimator", "classifier", "regressor"],
    "parsing": ["parse", "parser", "parsing", "multipart", "schema", "serialization", "deserialize"],
    "concurrency": ["async", "await", "concurrent", "concurrency", "thread", "stream", "streaming", "cancellation"],
    "performance": ["performance", "memory", "cache", "caching", "benchmark", "slow", "fast"],
    "docs": ["documentation", "docstring", "sphinx", "warning", "deprecation", "deprecated"],
    "version_control": [
        "version control",
        "git repository",
        "git index",
        "worktree",
        "merge commit",
        "merge conflict",
        "commit hash",
    ],
    "messaging": [
        "message queue",
        "consumer",
        "broker",
        "dead letter",
        "queue ttl",
        "virtual transport",
        "single-active-consumer",
    ],
    "language_tooling": [
        "syntax",
        "parser",
        "interpreter",
        "compiler",
        "formatter",
        "lint rule",
        "abstract syntax tree",
        "parameter list",
        "typed variable",
    ],
    "data_modeling": [
        "schema",
        "serialization",
        "dataclass",
        "field mapping",
        "type safety",
        "validation",
        "recursive data",
        "attribute requirements",
    ],
    "database": ["sql", "dynamodb", "database", "ddl", "table schema", "query formatter"],
    "standards_interop": ["rfc ", "rfc-", "icalendar", "interoperability", "protocol compliance"],
}

LANGUAGE_TAGS = {"python", "javascript", "typescript", "java", "go", "rust", "cpp"}
GENERIC_DOMAIN_TAG_WEIGHTS = {
    "docs": 4,
    "parsing": 4,
    "performance": 4,
}

DJANGO_SUBDOMAIN_KEYWORDS = {
    "django_forms_rendering": [
        "form",
        "modelform",
        "formset",
        "boundfield",
        "widget",
        "errorlist",
        "readonlypasswordhashfield",
        "cleaned_data",
        "non-form",
        "nonform",
    ],
    "django_templates_i18n": [
        "template",
        "template tag",
        "template filter",
        "urlize",
        "json_script",
        "localization",
        "translation",
        "i18n",
        "l10n",
        "number format",
        "date format",
    ],
    "django_orm_db": [
        "queryset",
        "orm",
        "model",
        "foreignkey",
        "manytomany",
        "onetoone",
        "manager",
        "migration",
        "database",
        "db",
        "sql",
        "transaction",
        "save()",
        "delete()",
        "fixture",
        "serializer",
        "contenttype",
        "output_field",
        "expression",
        "annotate",
        "aggregate",
        "lookup",
        "primary key",
    ],
    "django_http_request": [
        "request",
        "response",
        "redirect",
        "middleware",
        "asgi",
        "wsgi",
        "runserver",
        "http",
        "header",
        "url resolver",
        "view",
        "async",
        "head",
        "post",
        "get",
    ],
    "django_admin": [
        "admin",
        "modeladmin",
        "changelist",
        "admindoc",
        "admin doc",
        "autocomplete",
    ],
    "django_auth_security": [
        "authentication",
        "permission",
        "security",
        "csrf",
        "login",
        "password",
        "passwordreset",
        "userchangeform",
        "readonlypasswordhashfield",
    ],
    "django_config_tooling": [
        "setting",
        "settings",
        "cache",
        "logging",
        "system check",
        "management command",
        "deprecation",
        "warning",
        "check framework",
    ],
}

ROLE_TAGS = {
    "ui-ux-design": {"frontend_ui"},
    "backend-engineering": {
        "web",
        "tooling",
        "parsing",
        "version_control",
        "messaging",
        "language_tooling",
        "data_modeling",
        "database",
        "standards_interop",
        "django_orm_db",
        "django_http_request",
        "django_admin",
        "django_config_tooling",
    },
    "full-stack-engineering": {
        "web",
        "frontend_ui",
        "tooling",
        "parsing",
        "messaging",
        "language_tooling",
        "data_modeling",
        "database",
        "standards_interop",
        "django_forms_rendering",
        "django_templates_i18n",
        "django_admin",
        "django_http_request",
    },
    "frontend-engineering": {"frontend_ui", "django_forms_rendering", "django_templates_i18n"},
    "mobile-engineering": {"frontend_ui", "tooling"},
    "qa-test-engineering": {"testing"},
    "security-engineering": {"auth_security", "testing", "django_auth_security"},
    "data-engineering": {"data_ml", "tooling", "performance", "data_modeling", "database", "django_orm_db"},
    "ml-engineering": {"data_ml", "math", "performance"},
    "data-science": {"data_ml", "math"},
    "research": {"math", "data_ml", "docs"},
    "systems-engineering": {
        "tooling",
        "concurrency",
        "performance",
        "version_control",
        "messaging",
        "language_tooling",
        "standards_interop",
    },
    "devops-sre": {"tooling", "performance", "web", "version_control", "messaging"},
    "devops": {"tooling", "performance", "web", "version_control", "messaging"},
    "engineering-management": {"docs", "tooling"},
    "ui-ux": {"frontend_ui"},
}

DOMAIN_TAGS = {
    "web-ui": {"frontend_ui", "web"},
    "web-services": {
        "web",
        "parsing",
        "messaging",
        "data_modeling",
        "database",
        "standards_interop",
        "django_http_request",
        "django_orm_db",
    },
    "security": {"auth_security", "testing", "django_auth_security"},
    "cloud-infrastructure": {"web", "tooling", "performance", "version_control", "messaging"},
    "data-analytics": {"data_ml", "math"},
    "machine-learning": {"data_ml", "math", "performance"},
    "developer-tools": {
        "tooling",
        "testing",
        "docs",
        "version_control",
        "language_tooling",
        "django_config_tooling",
    },
    "systems": {"tooling", "concurrency", "performance", "version_control", "messaging", "standards_interop"},
    "compilers": {"tooling", "parsing", "performance", "language_tooling"},
    "databases": {"tooling", "performance", "data_modeling", "database", "django_orm_db"},
    "general-software": {"tooling", "docs"},
    "compiler-tools": {"tooling", "parsing", "performance"},
    "mobile": {"frontend_ui"},
}

ECOSYSTEM_TAGS = {
    "react-typescript": {"typescript", "javascript", "frontend_ui", "web"},
    "python-web": {"python", "web"},
    "python-data-ml": {"python", "data_ml", "math"},
    "node-typescript": {"typescript", "javascript", "web"},
    "react-frontend": {"typescript", "javascript", "frontend_ui", "web"},
    "dotnet": {"web", "tooling"},
    "go-cloud": {"go", "web", "tooling", "performance"},
    "kubernetes-platform": {"go", "tooling", "performance"},
    "java-jvm": {"java", "web", "tooling"},
    "rust-systems": {"rust", "systems", "tooling", "performance"},
    "cpp-native": {"cpp", "performance", "systems"},
    "mobile-native": {"frontend_ui"},
    "mixed": {"python", "javascript", "tooling"},
}

REPO_TAGS = {
    "django": {"python", "web"},
    "sympy": {"python", "math", "docs"},
    "pytest-dev": {"python", "testing", "tooling"},
    "pylint-dev": {"python", "tooling"},
    "sphinx-doc": {"python", "docs", "tooling"},
    "scikit-learn": {"python", "data_ml", "math"},
    "astropy": {"python", "data_ml", "math"},
    "matplotlib": {"python", "frontend_ui", "data_ml"},
    "psf": {"python", "web", "tooling"},
    "fastapi/fastapi": {"python", "web", "docs"},
    "encode/httpx": {"python", "web", "parsing"},
    "langchain-ai/langchain": {"python", "data_ml", "concurrency", "web"},
    "PyCQA/bandit": {"python", "auth_security", "tooling"},
    "PyCQA/bandit.git": {"python", "auth_security", "tooling"},
    "pytest-dev/pytest": {"python", "testing", "tooling"},
    "pallets/flask": {"python", "web"},
    "testem/testem": {"javascript", "testing", "tooling"},
    "vitest-dev/vitest.git": {"typescript", "testing", "tooling"},
    "google/mobly": {"python", "testing", "tooling"},
}

TASK_TYPE_ALIASES = {
    "debugging": {"debugging", "code-review", "testing"},
    "implementation": {"implementation", "debugging"},
    "testing": {"testing", "debugging"},
    "documentation": {"documentation", "explanation"},
    "explanation": {"explanation", "code-review"},
}

PERSONA_DIVERSITY_FIELDS = (
    "role_family",
    "primary_domain",
    "primary_ecosystem",
    "seniority",
)
INTERACTION_DIVERSITY_FIELDS = (
    "testing_preference",
    "trust_in_agent",
    "explanation_demand",
    "review_granularity",
    "command_confirmation",
    "terminal_output_verbosity",
)
COUNTERFACTUAL_ATTRIBUTES = set(INTERACTION_DIVERSITY_FIELDS)


@dataclass(frozen=True)
class TaskProfile:
    task_id: str
    source: str
    repo: str
    language: str
    category: str
    selection_score: int
    ux_gap_score: int
    feasibility_score: int
    infra_risk_score: int
    instruction_preview: str
    raw_path: str
    tags: set[str]
    task_kind: str
    task_reasons: list[str]


@dataclass
class PersonaProfile:
    persona_id: str
    name: str
    occupation: str
    role_family: str
    seniority: str
    primary_domain: str
    primary_ecosystem: str
    maintenance_orientation: str
    preferred_language: str
    task_type_preference: str
    testing_preference: str
    trust_in_agent: str
    explanation_demand: str
    review_granularity: str
    command_confirmation: str
    terminal_output_verbosity: str
    coding_expertise: str
    repo_expertise: str
    language_expertise: dict[str, str]
    tags: set[str]
    raw: dict = field(repr=False)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""


def first_sentence(text: str, limit: int = 220) -> str:
    cleaned = re.sub(r"\s+", " ", text.strip())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit].rstrip() + "..."


def token_match(text: str, token: str) -> bool:
    if re.search(r"\W", token):
        return token in text
    return bool(re.search(rf"(?<![a-z0-9_]){re.escape(token)}(?![a-z0-9_])", text))


def infer_django_subdomain_tags(lower: str, compact_lower: str) -> set[str]:
    tags: set[str] = set()
    for tag, words in DJANGO_SUBDOMAIN_KEYWORDS.items():
        if any(token_match(lower, word) for word in words):
            tags.add(tag)
    if "authenticationform" in compact_lower or "passwordreset" in compact_lower:
        tags.add("django_auth_security")
    if "readonlypasswordhashfield" in compact_lower:
        tags.update({"django_auth_security", "django_forms_rendering"})
    if tags & {"django_forms_rendering", "django_templates_i18n"}:
        tags.add("frontend_ui")
    if "django_auth_security" in tags:
        tags.add("auth_security")
    if not tags:
        tags.add("django_framework_internals")
    return tags


def infer_tags(text: str, repo: str, language: str) -> set[str]:
    lower = text.lower()
    compact_lower = re.sub(r"[^a-z0-9]+", "", lower)
    tags: set[str] = set()
    if language:
        tags.add(language)
    tags.update(REPO_TAGS.get(repo, set()))
    for tag, words in DOMAIN_KEYWORDS.items():
        if any(token_match(lower, word) for word in words):
            tags.add(tag)
    if repo == "django" and any(
        token_match(lower, word)
        for word in ["authentication", "permission", "security", "csrf", "login", "password"]
    ):
        tags.add("auth_security")
    if repo == "django" and any(word in compact_lower for word in ["authenticationform", "passwordreset"]):
        tags.add("auth_security")
    if repo == "django":
        tags.update(infer_django_subdomain_tags(lower, compact_lower))
        if not (tags & {"django_forms_rendering", "django_templates_i18n"}):
            tags.discard("frontend_ui")
    if "data_ml" in tags and repo == "django":
        tags.discard("data_ml")
    return tags


def infer_task_kind(text: str, category: str) -> str:
    lower = text.lower()
    if category in {"bugfix", "debugging"}:
        return "debugging"
    if category in {"feature_request", "enhancement"}:
        return "implementation"
    if any(token_match(lower, w) for w in ["regression", "bug", "incorrect", "wrong", "fails", "failure"]):
        return "debugging"
    if any(token_match(lower, w) for w in ["test", "pytest", "fixture", "coverage"]):
        return "testing"
    if any(token_match(lower, w) for w in ["documentation", "docstring", "deprecation", "warning"]):
        return "documentation"
    if any(token_match(lower, w) for w in ["add", "support", "implement", "feature"]):
        return "implementation"
    return "debugging"


def task_profile_from_swe(task_dir: Path) -> TaskProfile:
    row = score_swe_case(task_dir)
    instruction = read(task_dir / "instruction.md")
    repo = row["repo"]
    tags = infer_tags(instruction + "\n" + row["task_id"], repo, "python")
    task_kind = infer_task_kind(instruction, "debugging")
    reasons = (row.get("ux_gap_reasons") or row.get("feasibility_reasons") or [])[:6]
    return TaskProfile(
        task_id=row["task_id"],
        source="SWE-bench Verified",
        repo=repo,
        language="python",
        category="debugging",
        selection_score=int(row["selection_score"]),
        ux_gap_score=int(row["ux_gap_score"]),
        feasibility_score=int(row["feasibility_score"]),
        infra_risk_score=int(row["infra_risk_score"]),
        instruction_preview=row["instruction_preview"],
        raw_path=row["raw_path"],
        tags=tags,
        task_kind=task_kind,
        task_reasons=reasons,
    )


def task_profile_from_deepswe(task_dir: Path) -> TaskProfile:
    row = score_deepswe_case(task_dir)
    instruction = read(task_dir / "instruction.md")
    search_text = "\n".join(
        [
            row["task_id"],
            row.get("display_title", ""),
            row.get("display_description", ""),
            instruction,
        ]
    )
    tags = infer_tags(search_text, row["repo"], row["language"])
    task_kind = infer_task_kind(search_text, row["category"])
    reasons = (row.get("ux_gap_reasons") or row.get("feasibility_reasons") or [])[:6]
    return TaskProfile(
        task_id=row["task_id"],
        source="DeepSWE",
        repo=row["repo"],
        language=row["language"],
        category=row["category"],
        selection_score=int(row["selection_score"]),
        ux_gap_score=int(row["ux_gap_score"]),
        feasibility_score=int(row["feasibility_score"]),
        infra_risk_score=int(row["infra_risk_score"]),
        instruction_preview=row["instruction_preview"],
        raw_path=row["raw_path"],
        tags=tags,
        task_kind=task_kind,
        task_reasons=reasons,
    )


def load_tasks(sources: set[str], pool: str, top_swe: int, top_deepswe: int) -> list[TaskProfile]:
    tasks: list[TaskProfile] = []
    if "swebench" in sources:
        swe = [
            task_profile_from_swe(path)
            for path in sorted(SWE_ROOT.iterdir())
            if (path / "task.toml").exists()
        ]
        swe.sort(key=lambda t: (-t.selection_score, t.repo, t.task_id))
        tasks.extend(swe if pool == "all" else swe[:top_swe])
    if "deepswe" in sources:
        deepswe = [
            task_profile_from_deepswe(path)
            for path in sorted(DEEPSWE_ROOT.iterdir())
            if (path / "task.toml").exists()
        ]
        deepswe.sort(key=lambda t: (-t.selection_score, t.language, t.task_id))
        tasks.extend(deepswe if pool == "all" else deepswe[:top_deepswe])
    tasks.sort(key=lambda t: (-t.selection_score, t.source, t.task_id))
    return tasks


def _balanced_source_quotas(
    tasks: list[TaskProfile],
    target: int,
    requested: dict[str, int] | None = None,
) -> dict[str, int]:
    available = Counter(task.source for task in tasks)
    if requested:
        if sum(max(0, int(count)) for count in requested.values()) > target:
            raise ValueError("requested source quotas exceed --target-pairs")
        unknown = sorted(set(requested) - set(available))
        if unknown:
            raise ValueError(f"requested source quota has no available tasks: {', '.join(unknown)}")
        quotas = {
            source: min(available.get(source, 0), max(0, int(count)))
            for source, count in requested.items()
            if source in available
        }
    else:
        quotas = {source: 0 for source in sorted(available)}

    remaining = min(target, len(tasks)) - sum(quotas.values())
    while remaining > 0:
        candidates = [
            source
            for source in sorted(available)
            if quotas.get(source, 0) < available[source]
        ]
        if not candidates:
            break
        source = min(
            candidates,
            key=lambda name: (
                quotas.get(name, 0) / available[name],
                quotas.get(name, 0),
                name,
            ),
        )
        quotas[source] = quotas.get(source, 0) + 1
        remaining -= 1
    return quotas


def select_diverse_tasks(
    tasks: list[TaskProfile],
    target: int,
    *,
    max_per_repo: int = 2,
    diversity_weight: float = 12.0,
    source_quotas: dict[str, int] | None = None,
) -> list[TaskProfile]:
    """Select a high-quality task set while discouraging repeated strata."""
    if target <= 0:
        return list(tasks)
    quotas = _balanced_source_quotas(tasks, target, source_quotas)
    if target >= len(tasks):
        return list(tasks)
    selected: list[TaskProfile] = []
    remaining = list(tasks)
    counts: dict[str, Counter[str]] = {
        "source": Counter(),
        "repo": Counter(),
        "language": Counter(),
        "task_kind": Counter(),
        "category": Counter(),
        "tag": Counter(),
    }

    def utility(task: TaskProfile) -> tuple[float, int, str]:
        novelty = (
            2.0 / (1 + counts["repo"][task.repo])
            + 1.5 / (1 + counts["language"][task.language])
            + 2.5 / (1 + counts["task_kind"][task.task_kind])
            + 1.0 / (1 + counts["category"][task.category])
        )
        informative_tags = sorted(task.tags - LANGUAGE_TAGS)
        if informative_tags:
            novelty += sum(
                0.5 / (1 + counts["tag"][tag])
                for tag in informative_tags[:5]
            )
        return (
            task.selection_score + diversity_weight * novelty,
            task.ux_gap_score,
            task.task_id,
        )

    while remaining and len(selected) < target:
        eligible = [
            task
            for task in remaining
            if counts["source"][task.source] < quotas.get(task.source, 0)
            and (
                max_per_repo <= 0
                or counts["repo"][task.repo] < max_per_repo
            )
        ]
        if not eligible:
            eligible = [
                task
                for task in remaining
                if counts["source"][task.source] < quotas.get(task.source, 0)
            ]
        if not eligible:
            break
        chosen = max(eligible, key=utility)
        selected.append(chosen)
        remaining.remove(chosen)
        counts["source"][chosen.source] += 1
        counts["repo"][chosen.repo] += 1
        counts["language"][chosen.language] += 1
        counts["task_kind"][chosen.task_kind] += 1
        counts["category"][chosen.category] += 1
        counts["tag"].update(chosen.tags - LANGUAGE_TAGS)
    return selected


def persona_id(record: dict) -> str:
    return record.get("basic_information", {}).get("id") or record.get("id") or ""


def iter_persona_files(db_path: Path) -> list[tuple[Path, int | None]]:
    if db_path.is_file():
        return [(db_path, None)]
    manifest = db_path / "manifest.json"
    if manifest.exists():
        data = json.loads(manifest.read_text(encoding="utf-8"))
        files: list[tuple[Path, int | None]] = []
        for shard in data.get("shards", []):
            path = db_path / shard["path"]
            if path.name.endswith(".gz") and path.with_suffix("").exists():
                path = path.with_suffix("")
            if path.exists():
                files.append((path, int(shard.get("rows") or 0) or None))
        if files:
            return files
    return [(p, None) for p in sorted([*db_path.glob("*.jsonl"), *db_path.glob("*.jsonl.gz")])]


def open_jsonl(path: Path):
    if path.name.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8")
    return path.open("rt", encoding="utf-8")


def iter_personas(db_path: Path, max_personas: int | None = None) -> Iterable[dict]:
    seen = 0
    for path, _rows in iter_persona_files(db_path):
        with open_jsonl(path) as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                yield json.loads(line)
                seen += 1
                if max_personas is not None and seen >= max_personas:
                    return


def compact(record: dict, path: str, default: str = "") -> str:
    cur = record
    for part in path.split("."):
        if not isinstance(cur, dict):
            return default
        cur = cur.get(part)
    return cur if isinstance(cur, str) else default


def persona_profile(record: dict) -> PersonaProfile:
    basic = record.get("basic_information", {})
    prof = record.get("professional_background", {})
    concrete = record.get("coding_specific", {}).get("concrete", {})
    abstract = record.get("coding_specific", {}).get("abstract", {})
    terminal = record.get("scenario_specific", {}).get("terminal", {})

    role_family = prof.get("role_family", "")
    primary_domain = prof.get("primary_domain", "")
    primary_ecosystem = prof.get("primary_ecosystem", "")
    preferred_language = concrete.get("preferred_coding_language", "")

    tags: set[str] = set()
    tags.update(ROLE_TAGS.get(role_family, set()))
    tags.update(DOMAIN_TAGS.get(primary_domain, set()))
    tags.update(ECOSYSTEM_TAGS.get(primary_ecosystem, set()))

    return PersonaProfile(
        persona_id=basic.get("id", persona_id(record)),
        name=basic.get("name", ""),
        occupation=basic.get("occupation", ""),
        role_family=role_family,
        seniority=prof.get("seniority", ""),
        primary_domain=primary_domain,
        primary_ecosystem=primary_ecosystem,
        maintenance_orientation=prof.get("maintenance_orientation", ""),
        preferred_language=preferred_language,
        task_type_preference=concrete.get("task_type_preference", ""),
        testing_preference=concrete.get("testing_preference", ""),
        trust_in_agent=concrete.get("trust_in_agent", ""),
        explanation_demand=concrete.get("explanation_demand", ""),
        review_granularity=concrete.get("review_granularity", ""),
        command_confirmation=terminal.get("command_confirmation", ""),
        terminal_output_verbosity=terminal.get("terminal_output_verbosity", ""),
        coding_expertise=abstract.get("coding_expertise", ""),
        repo_expertise=abstract.get("repo_expertise", ""),
        language_expertise={
            "python": abstract.get("python_expertise", ""),
            "java": abstract.get("java_expertise", ""),
            "cpp": abstract.get("cpp_expertise", ""),
            "javascript": abstract.get("javascript_expertise", ""),
            "typescript": abstract.get("typescript_expertise", ""),
            "go": "high" if preferred_language == "go" else "",
            "rust": "high" if preferred_language == "rust" else "",
        },
        tags=tags,
        raw=record,
    )


def language_fit(task: TaskProfile, persona: PersonaProfile) -> tuple[bool, int, list[str]]:
    language = task.language.lower()
    if not language:
        return True, 0, []

    preferred = persona.preferred_language == language
    ecosystem = language in ECOSYSTEM_TAGS.get(persona.primary_ecosystem, set())
    expert = persona.language_expertise.get(language) == "high"
    if not (preferred or ecosystem or expert):
        return False, 0, [f"language mismatch: task requires {language}"]

    score = 0
    reasons: list[str] = []
    if preferred:
        score += 12
        reasons.append(f"prefers task language: {language}")
    if ecosystem:
        score += 10
        reasons.append(f"{persona.primary_ecosystem} ecosystem supports {language}")
    if expert:
        score += 6
        reasons.append(f"high {language} expertise")
    return True, score, reasons


def score_task_persona_components(task: TaskProfile, persona: PersonaProfile) -> tuple[int, int, list[str], list[str]]:
    likelihood = 0
    evaluation = 0
    likelihood_reasons: list[str] = []
    evaluation_reasons: list[str] = []

    compatible, language_score, language_reasons = language_fit(task, persona)
    if not compatible:
        return -100, 0, language_reasons, []
    likelihood += language_score
    likelihood_reasons.extend(language_reasons)

    overlap = sorted((task.tags & persona.tags) - LANGUAGE_TAGS)
    if not overlap:
        return -50, 0, ["no role/domain/ecosystem overlap"], []
    points = min(
        sum(GENERIC_DOMAIN_TAG_WEIGHTS.get(tag, 10) for tag in overlap[:5]),
        50,
    )
    likelihood += points
    likelihood_reasons.append(f"domain overlap: {', '.join(overlap[:5])}")

    if "testing" in task.tags or task.ux_gap_score >= 30:
        if persona.testing_preference == "require-tests":
            evaluation += 5
            evaluation_reasons.append("expects verification for high-evidence task")
        if persona.terminal_output_verbosity == "verbose":
            evaluation += 2
            evaluation_reasons.append("verbose terminal evidence preference")

    if task.ux_gap_score >= 35:
        if persona.trust_in_agent == "low":
            evaluation += 3
            evaluation_reasons.append("low trust can surface UX/evidence gaps")
        if persona.explanation_demand == "wants-explanation":
            evaluation += 3
            evaluation_reasons.append("wants explanation for user-visible behavior")

    if "auth_security" in task.tags and persona.role_family == "security-engineering":
        likelihood += 16
        likelihood_reasons.append("security role fits auth/security issue")
    if "auth_security" in task.tags and persona.primary_domain == "security":
        likelihood += 10
        likelihood_reasons.append("security domain fits auth/security issue")
    if "tooling" in task.tags and persona.primary_domain == "developer-tools":
        likelihood += 8
        likelihood_reasons.append("developer-tools domain fits tooling task")
    if "testing" in task.tags and persona.role_family == "qa-test-engineering":
        likelihood += 12
        likelihood_reasons.append("QA/test-engineering role fits testing-tool task")
    if "web" in task.tags and persona.role_family in {"backend-engineering", "full-stack-engineering"}:
        likelihood += 10
        likelihood_reasons.append(f"{persona.role_family} fits web/framework task")
    if "web" in task.tags and persona.primary_domain == "web-services":
        likelihood += 8
        likelihood_reasons.append("web-services domain fits web/framework task")
    if "web" in task.tags and task.repo == "django" and persona.primary_ecosystem == "python-web":
        likelihood += 4
        likelihood_reasons.append("python-web ecosystem fits Django framework task")
    elif "web" in task.tags and task.repo != "django" and persona.primary_ecosystem in {
        "python-web",
        "node-typescript",
        "react-typescript",
    }:
        likelihood += 6
        likelihood_reasons.append(f"{persona.primary_ecosystem} ecosystem fits web/framework task")
    if "frontend_ui" in task.tags and persona.role_family in {
        "frontend-engineering",
        "full-stack-engineering",
        "ui-ux",
        "ui-ux-design",
        "qa-test-engineering",
    }:
        likelihood += 14
        likelihood_reasons.append(f"{persona.role_family} fits UI/rendered behavior")
    if "django_forms_rendering" in task.tags and persona.role_family in {
        "frontend-engineering",
        "full-stack-engineering",
        "ui-ux",
        "ui-ux-design",
    }:
        likelihood += 14
        likelihood_reasons.append(f"{persona.role_family} fits Django forms/rendering work")
    if "django_forms_rendering" in task.tags and persona.role_family == "backend-engineering":
        likelihood += 6
        likelihood_reasons.append("backend role can own Django form plumbing")
    if "django_templates_i18n" in task.tags and persona.role_family in {
        "frontend-engineering",
        "full-stack-engineering",
        "ui-ux",
        "ui-ux-design",
    }:
        likelihood += 12
        likelihood_reasons.append(f"{persona.role_family} fits Django template/presentation behavior")
    if "django_orm_db" in task.tags and persona.role_family in {
        "backend-engineering",
        "full-stack-engineering",
        "data-engineering",
    }:
        likelihood += 16
        likelihood_reasons.append(f"{persona.role_family} fits Django ORM/database work")
    if "django_orm_db" in task.tags and persona.primary_domain in {"databases", "web-services"}:
        likelihood += 10
        likelihood_reasons.append(f"{persona.primary_domain} domain fits ORM/database work")
    if "django_http_request" in task.tags and persona.role_family in {
        "backend-engineering",
        "full-stack-engineering",
        "devops-sre",
        "devops",
    }:
        likelihood += 14
        likelihood_reasons.append(f"{persona.role_family} fits Django request/response behavior")
    if "django_http_request" in task.tags and persona.primary_domain == "web-services":
        likelihood += 10
        likelihood_reasons.append("web-services domain fits request/response behavior")
    if "django_admin" in task.tags and persona.role_family in {
        "backend-engineering",
        "full-stack-engineering",
        "security-engineering",
    }:
        likelihood += 10
        likelihood_reasons.append(f"{persona.role_family} fits Django admin work")
    if "django_auth_security" in task.tags and persona.role_family in {
        "security-engineering",
        "backend-engineering",
        "full-stack-engineering",
    }:
        likelihood += 12
        likelihood_reasons.append(f"{persona.role_family} fits Django auth/security work")
    if "django_config_tooling" in task.tags and persona.role_family in {
        "backend-engineering",
        "systems-engineering",
        "devops-sre",
        "devops",
    }:
        likelihood += 10
        likelihood_reasons.append(f"{persona.role_family} fits Django config/tooling work")
    if "django_config_tooling" in task.tags and persona.primary_domain == "developer-tools":
        likelihood += 8
        likelihood_reasons.append("developer-tools domain fits Django config/tooling work")
    if {"data_ml", "math"} & task.tags and persona.role_family in {
        "ml-engineering",
        "data-science",
        "data-engineering",
        "research",
    }:
        likelihood += 14
        likelihood_reasons.append(f"{persona.role_family} fits data/math task")
    if "concurrency" in task.tags and persona.role_family in {
        "systems-engineering",
        "backend-engineering",
        "full-stack-engineering",
        "devops-sre",
    }:
        likelihood += 14
        likelihood_reasons.append(f"{persona.role_family} fits concurrency task")
    if "language_tooling" in task.tags and persona.role_family in {
        "systems-engineering",
        "backend-engineering",
    }:
        likelihood += 12
        likelihood_reasons.append(f"{persona.role_family} fits language-tooling work")
    if "language_tooling" in task.tags and persona.primary_domain in {
        "compilers",
        "developer-tools",
    }:
        likelihood += 10
        likelihood_reasons.append(f"{persona.primary_domain} domain fits language-tooling work")
    if {"data_modeling", "database"} & task.tags and persona.role_family in {
        "backend-engineering",
        "full-stack-engineering",
        "data-engineering",
    }:
        likelihood += 12
        likelihood_reasons.append(f"{persona.role_family} fits data-modeling/database work")
    if {"data_modeling", "database"} & task.tags and persona.primary_domain in {
        "databases",
        "web-services",
        "data-analytics",
    }:
        likelihood += 10
        likelihood_reasons.append(f"{persona.primary_domain} domain fits data-modeling/database work")
    if "messaging" in task.tags and persona.role_family in {
        "backend-engineering",
        "systems-engineering",
        "devops-sre",
    }:
        likelihood += 12
        likelihood_reasons.append(f"{persona.role_family} fits messaging infrastructure")
    if "messaging" in task.tags and persona.primary_domain in {
        "cloud-infrastructure",
        "systems",
        "web-services",
    }:
        likelihood += 10
        likelihood_reasons.append(f"{persona.primary_domain} domain fits messaging infrastructure")
    if "version_control" in task.tags and persona.role_family in {
        "backend-engineering",
        "systems-engineering",
        "devops-sre",
    }:
        likelihood += 10
        likelihood_reasons.append(f"{persona.role_family} fits version-control workflow")
    if "version_control" in task.tags and persona.primary_domain in {
        "cloud-infrastructure",
        "developer-tools",
        "systems",
    }:
        likelihood += 8
        likelihood_reasons.append(f"{persona.primary_domain} domain fits version-control workflow")
    if "standards_interop" in task.tags and persona.role_family in {
        "backend-engineering",
        "systems-engineering",
        "research",
    }:
        likelihood += 10
        likelihood_reasons.append(f"{persona.role_family} fits standards/interoperability work")
    if "docs" in task.tags and compact(persona.raw, "coding_specific.concrete.documentation_preference") == "required":
        evaluation += 2
        evaluation_reasons.append("documentation preference fits docs/deprecation task")

    if task.task_kind in TASK_TYPE_ALIASES.get(persona.task_type_preference, set()):
        likelihood += 4
        likelihood_reasons.append(f"prefers {persona.task_type_preference} tasks")

    if persona.command_confirmation == "auto-run":
        evaluation += 1
        evaluation_reasons.append("auto-run suitable for coding-agent task flow")

    return likelihood, evaluation, likelihood_reasons[:8], evaluation_reasons[:6]


def task_persona_score(task: TaskProfile, persona: PersonaProfile) -> tuple[int, list[str]]:
    likelihood, evaluation, likelihood_reasons, evaluation_reasons = score_task_persona_components(task, persona)
    score = likelihood
    reasons = likelihood_reasons + [f"secondary evaluation signal: {r}" for r in evaluation_reasons[:2]]
    return score, reasons[:8]


def persona_summary(persona: PersonaProfile) -> dict:
    basic = persona.raw.get("basic_information", {})
    prof = persona.raw.get("professional_background", {})
    concrete = persona.raw.get("coding_specific", {}).get("concrete", {})
    return {
        "persona_id": persona.persona_id,
        "name": persona.name,
        "education": basic.get("education", ""),
        "region": basic.get("region", ""),
        "occupation": persona.occupation,
        "role_family": persona.role_family,
        "seniority": persona.seniority,
        "years_of_experience": prof.get("years_of_experience", ""),
        "primary_domain": persona.primary_domain,
        "primary_ecosystem": persona.primary_ecosystem,
        "preferred_language": persona.preferred_language,
        "coding_expertise": persona.coding_expertise,
        "language_expertise": persona.language_expertise,
        "work_context": prof.get("work_context", ""),
        "repository_scale_experience": prof.get("repository_scale_experience", ""),
        "testing_preference": persona.testing_preference,
        "documentation_preference": concrete.get("documentation_preference", ""),
        "performance_sensitivity": concrete.get("performance_sensitivity", ""),
        "dependency_preference": concrete.get("dependency_preference", ""),
        "trust_in_agent": persona.trust_in_agent,
        "explanation_demand": persona.explanation_demand,
        "review_granularity": persona.review_granularity,
        "command_confirmation": persona.command_confirmation,
        "terminal_output_verbosity": persona.terminal_output_verbosity,
    }


def task_summary(task: TaskProfile) -> dict:
    return {
        "task_id": task.task_id,
        "source": task.source,
        "repo": task.repo,
        "language": task.language,
        "category": task.category,
        "selection_score": task.selection_score,
        "ux_gap_score": task.ux_gap_score,
        "feasibility_score": task.feasibility_score,
        "infra_risk_score": task.infra_risk_score,
        "task_kind": task.task_kind,
        "tags": sorted(task.tags),
        "instruction_preview": task.instruction_preview,
        "raw_path": task.raw_path,
        "task_reasons": task.task_reasons,
    }


def candidate_tiebreak(task_id: str, persona_id_value: str) -> str:
    return hashlib.sha256(f"{task_id}\0{persona_id_value}".encode()).hexdigest()


def candidate_rank(task_id: str, candidate: dict) -> tuple[int, str]:
    pid = candidate_persona_id(candidate)
    return int(candidate.get("match_score") or 0), candidate_tiebreak(task_id, pid)


def build_pairs(
    tasks: list[TaskProfile],
    persona_db: Path,
    max_personas: int | None,
    top_k: int,
) -> tuple[list[dict], int]:
    heaps: dict[str, list[tuple[int, str, dict]]] = {task.task_id: [] for task in tasks}
    persona_count = 0
    for record in iter_personas(persona_db, max_personas=max_personas):
        profile = persona_profile(record)
        if not profile.persona_id:
            continue
        persona_count += 1
        for task in tasks:
            likelihood, evaluation, likelihood_reasons, evaluation_reasons = score_task_persona_components(task, profile)
            score = likelihood
            reasons = (likelihood_reasons + [f"secondary evaluation signal: {r}" for r in evaluation_reasons[:2]])[:8]
            candidate = {
                "match_score": score,
                "likelihood_score": likelihood,
                "evaluation_signal_score": evaluation,
                "match_reasons": reasons,
                "likelihood_reasons": likelihood_reasons,
                "evaluation_signal_reasons": evaluation_reasons,
                "persona": persona_summary(profile),
            }
            item = (
                score,
                candidate_tiebreak(task.task_id, profile.persona_id),
                candidate,
            )
            heap = heaps[task.task_id]
            if len(heap) < top_k:
                heapq.heappush(heap, item)
            elif item[:2] > heap[0][:2]:
                heapq.heapreplace(heap, item)

    pairs: list[dict] = []
    task_by_id = {task.task_id: task for task in tasks}
    for task_id, heap in heaps.items():
        task = task_by_id[task_id]
        top_personas = [entry for _score, _pid, entry in sorted(heap, reverse=True)]
        best = top_personas[0] if top_personas else None
        pairs.append(
            {
                "task": task_summary(task),
                "best_persona": best,
                "top_personas": top_personas,
                "pair_score": task.selection_score + (best["match_score"] if best else 0),
            }
        )
    pairs.sort(key=lambda row: (-row["pair_score"], row["task"]["source"], row["task"]["task_id"]))
    return pairs, persona_count


def select_diverse_matchable_pairs(
    tasks: list[TaskProfile],
    pairs: list[dict],
    target: int,
    *,
    minimum_match_score: int,
    max_per_repo: int,
    diversity_weight: float,
    source_quotas: dict[str, int] | None,
) -> tuple[list[TaskProfile], list[dict]]:
    """Apply task diversity only after excluding tasks without a viable persona."""
    matchable_ids = {
        pair["task"]["task_id"]
        for pair in pairs
        if int(((pair.get("best_persona") or {}).get("match_score") or 0))
        >= minimum_match_score
    }
    matchable_tasks = [task for task in tasks if task.task_id in matchable_ids]
    selected_tasks = select_diverse_tasks(
        matchable_tasks,
        target,
        max_per_repo=max_per_repo,
        diversity_weight=diversity_weight,
        source_quotas=source_quotas,
    )
    selected_ids = {task.task_id for task in selected_tasks}
    return (
        selected_tasks,
        [pair for pair in pairs if pair["task"]["task_id"] in selected_ids],
    )


def candidate_persona_id(candidate: dict) -> str:
    return ((candidate.get("persona") or {}).get("persona_id") or "").strip()


def viable_assignment_candidates(pair: dict, score_window: int, minimum_match_score: int) -> list[dict]:
    top_personas = pair.get("top_personas") or []
    if not top_personas:
        return []
    best_score = int(top_personas[0].get("match_score") or 0)
    if best_score < minimum_match_score:
        return []
    cutoff = max(minimum_match_score, best_score - score_window)
    viable = [candidate for candidate in top_personas if int(candidate.get("match_score") or 0) >= cutoff]
    return viable


def apply_assignment(
    pair: dict,
    selected: dict | None,
    used: set[str],
    *,
    cap_fallback: bool = False,
) -> dict:
    if selected:
        pid = candidate_persona_id(selected)
        duplicate = bool(pid in used)
        if pid:
            used.add(pid)
        pair["selected_persona"] = selected
        pair["selected_match_score"] = selected["match_score"]
        pair["selected_pair_score"] = pair["task"]["selection_score"] + selected["match_score"]
        pair["selected_persona_duplicate"] = duplicate
        pair["selected_diversity_cap_fallback"] = cap_fallback
        pair["selected_match_score_drop"] = (
            int((pair.get("best_persona") or {}).get("match_score") or 0)
            - int(selected.get("match_score") or 0)
        )
    else:
        pair["selected_persona"] = None
        pair["selected_match_score"] = None
        pair["selected_pair_score"] = pair["task"]["selection_score"]
        pair["selected_persona_duplicate"] = False
        pair["selected_diversity_cap_fallback"] = False
        pair["selected_match_score_drop"] = None
    return pair


def _candidate_within_caps(
    candidate: dict,
    counters: dict[str, Counter[str]],
    caps: dict[str, int],
) -> bool:
    persona = candidate.get("persona") or {}
    return all(
        cap <= 0
        or not persona.get(field)
        or counters[field][str(persona[field])] < cap
        for field, cap in caps.items()
    )


def _candidate_diversity_rank(
    task_id: str,
    candidate: dict,
    counters: dict[str, Counter[str]],
    diversity_weight: float,
    seniority_floor: int,
) -> tuple[float, int, str]:
    persona = candidate.get("persona") or {}
    novelty = sum(
        1.0 / (1 + counters[field][str(persona.get(field) or "")])
        for field in PERSONA_DIVERSITY_FIELDS
        if persona.get(field)
    )
    novelty += 0.25 * sum(
        1.0 / (1 + counters[field][str(persona.get(field) or "")])
        for field in INTERACTION_DIVERSITY_FIELDS
        if persona.get(field)
    )
    seniority = str(persona.get("seniority") or "")
    if seniority and counters["seniority"][seniority] < seniority_floor:
        novelty += 1.5
    return (
        int(candidate.get("match_score") or 0) + diversity_weight * novelty,
        int(candidate.get("match_score") or 0),
        candidate_tiebreak(task_id, candidate_persona_id(candidate)),
    )


def assign_selected_personas(
    pairs: list[dict],
    allow_repeated: bool,
    score_window: int,
    minimum_match_score: int,
    *,
    diversity_weight: float = 0.0,
    max_per_role: int = 0,
    max_per_domain: int = 0,
    max_per_ecosystem: int = 0,
    seniority_floor: int = 0,
) -> list[dict]:
    used: set[str] = set()
    assigned: list[dict] = []
    counters = {
        field: Counter()
        for field in (*PERSONA_DIVERSITY_FIELDS, *INTERACTION_DIVERSITY_FIELDS)
    }
    caps = {
        "role_family": max_per_role,
        "primary_domain": max_per_domain,
        "primary_ecosystem": max_per_ecosystem,
    }

    def record(candidate: dict) -> None:
        persona = candidate.get("persona") or {}
        for field, counter in counters.items():
            value = str(persona.get(field) or "")
            if value:
                counter[value] += 1

    if allow_repeated:
        for pair in pairs:
            top_personas = pair.get("top_personas") or []
            selected = top_personas[0] if top_personas else None
            if selected and int(selected.get("match_score") or 0) >= minimum_match_score:
                assigned.append(apply_assignment(pair, selected, used))
                record(selected)
        assigned.sort(
            key=lambda row: (
                -row["selected_pair_score"],
                row["task"]["source"],
                row["task"]["task_id"],
            )
        )
        return assigned

    remaining = list(pairs)
    while remaining:
        ranked: list[
            tuple[
                tuple[int, int, int, int, str],
                int,
                list[dict],
                list[dict],
                list[dict],
            ]
        ] = []
        for idx, pair in enumerate(remaining):
            top_personas = pair.get("top_personas") or []
            viable = viable_assignment_candidates(pair, score_window, minimum_match_score)
            available = [candidate for candidate in viable if candidate_persona_id(candidate) not in used]
            under_caps = [
                candidate
                for candidate in available
                if _candidate_within_caps(candidate, counters, caps)
            ]
            assignable = under_caps or available
            best_score = int(top_personas[0].get("match_score") or 0) if top_personas else 0
            best_available_score = max(
                (int(candidate.get("match_score") or 0) for candidate in assignable),
                default=0,
            )
            score_drop = best_score - best_available_score
            priority = (
                0 if assignable else 1,
                len(assignable) if assignable else 10**9,
                -score_drop,
                -best_score,
                pair["task"]["task_id"],
            )
            ranked.append((priority, idx, assignable, under_caps, top_personas))
        _priority, idx, available, under_caps, top_personas = min(
            ranked,
            key=lambda item: item[0],
        )
        pair = remaining.pop(idx)
        if available:
            selected = max(
                available,
                key=lambda candidate: _candidate_diversity_rank(
                    pair["task"]["task_id"],
                    candidate,
                    counters,
                    diversity_weight,
                    seniority_floor,
                ),
            )
            assigned.append(
                apply_assignment(
                    pair,
                    selected,
                    used,
                    cap_fallback=not bool(under_caps),
                )
            )
            record(selected)
        elif top_personas and int(top_personas[0].get("match_score") or 0) >= minimum_match_score:
            selected = top_personas[0]
            assigned.append(
                apply_assignment(pair, selected, used, cap_fallback=True)
            )
            record(selected)
    assigned.sort(
        key=lambda row: (
            -row["selected_pair_score"],
            row["task"]["source"],
            row["task"]["task_id"],
        )
    )
    return assigned


def _distribution(values: Iterable[object]) -> dict[str, int]:
    counts = Counter(str(value or "(missing)") for value in values)
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def _normalized_entropy(distribution: dict[str, int]) -> float:
    total = sum(distribution.values())
    if total <= 0 or len(distribution) <= 1:
        return 0.0
    entropy = -sum(
        (count / total) * math.log(count / total)
        for count in distribution.values()
        if count
    )
    return round(entropy / math.log(len(distribution)), 3)


def _mean_pairwise_hamming(rows: list[dict], fields: tuple[str, ...]) -> float | None:
    if len(rows) < 2:
        return None
    total = 0.0
    comparisons = 0
    for idx, left in enumerate(rows):
        for right in rows[idx + 1 :]:
            usable = [
                field
                for field in fields
                if left.get(field) not in (None, "")
                and right.get(field) not in (None, "")
            ]
            if not usable:
                continue
            total += sum(left[field] != right[field] for field in usable) / len(usable)
            comparisons += 1
    return round(total / comparisons, 3) if comparisons else None


def build_counterfactual_candidates(
    pairs: list[dict],
    attributes: list[str],
    *,
    score_window: int,
    minimum_match_score: int,
) -> list[dict]:
    """Find technically matched persona A/B candidates differing on one preference."""
    technical_fields = (
        "role_family",
        "primary_domain",
        "primary_ecosystem",
        "preferred_language",
        "coding_expertise",
        "seniority",
    )
    rows: list[dict] = []
    for pair in pairs:
        viable = viable_assignment_candidates(
            pair,
            score_window,
            minimum_match_score,
        )
        for attribute in attributes:
            controlled_interaction_fields = tuple(
                field
                for field in INTERACTION_DIVERSITY_FIELDS
                if field != attribute
            )
            matched_fields = (*technical_fields, *controlled_interaction_fields)
            groups: dict[tuple[str, ...], list[dict]] = defaultdict(list)
            for candidate in viable:
                persona = candidate.get("persona") or {}
                if not persona.get(attribute):
                    continue
                signature = tuple(
                    str(persona.get(field) or "")
                    for field in matched_fields
                )
                groups[signature].append(candidate)
            choices: list[tuple[tuple[int, int, str], dict, dict]] = []
            for candidates in groups.values():
                by_value: dict[str, dict] = {}
                for candidate in sorted(
                    candidates,
                    key=lambda value: (
                        -int(value.get("match_score") or 0),
                        candidate_persona_id(value),
                    ),
                ):
                    persona = candidate.get("persona") or {}
                    by_value.setdefault(str(persona.get(attribute)), candidate)
                values = sorted(by_value)
                for idx, left_value in enumerate(values):
                    for right_value in values[idx + 1 :]:
                        left = by_value[left_value]
                        right = by_value[right_value]
                        rank = (
                            min(
                                int(left.get("match_score") or 0),
                                int(right.get("match_score") or 0),
                            ),
                            int(left.get("match_score") or 0)
                            + int(right.get("match_score") or 0),
                            candidate_persona_id(left) + candidate_persona_id(right),
                        )
                        choices.append((rank, left, right))
            if not choices:
                continue
            _rank, left, right = max(choices, key=lambda item: item[0])
            left_persona = left.get("persona") or {}
            right_persona = right.get("persona") or {}
            rows.append(
                {
                    "task_id": pair["task"]["task_id"],
                    "attribute": attribute,
                    "persona_a_id": candidate_persona_id(left),
                    "persona_a_value": left_persona.get(attribute),
                    "persona_a_match_score": left.get("match_score"),
                    "persona_b_id": candidate_persona_id(right),
                    "persona_b_value": right_persona.get(attribute),
                    "persona_b_match_score": right.get("match_score"),
                    "matched_technical_profile": {
                        field: left_persona.get(field)
                        for field in technical_fields
                    },
                    "controlled_interaction_profile": {
                        field: left_persona.get(field)
                        for field in controlled_interaction_fields
                    },
                }
            )
    return rows


def build_diversity_report(pairs: list[dict], args: argparse.Namespace) -> dict:
    task_rows = [pair["task"] for pair in pairs]
    persona_rows = [
        (pair.get("selected_persona") or {}).get("persona") or {}
        for pair in pairs
    ]
    task_fields = ("source", "language", "task_kind", "category", "repo")
    persona_fields = (*PERSONA_DIVERSITY_FIELDS, *INTERACTION_DIVERSITY_FIELDS)
    task_distributions = {
        field: _distribution(row.get(field) for row in task_rows)
        for field in task_fields
    }
    persona_distributions = {
        field: _distribution(row.get(field) for row in persona_rows)
        for field in persona_fields
    }
    caps = {
        "role_family": args.max_personas_per_role,
        "primary_domain": args.max_personas_per_domain,
        "primary_ecosystem": args.max_personas_per_ecosystem,
    }
    quota_violations = {
        field: {
            value: count - cap
            for value, count in persona_distributions[field].items()
            if cap > 0 and count > cap
        }
        for field, cap in caps.items()
    }
    counterfactuals = build_counterfactual_candidates(
        pairs,
        args.counterfactual_attribute,
        score_window=args.assignment_score_window,
        minimum_match_score=args.minimum_match_score,
    )
    return {
        "pair_count": len(pairs),
        "unique_persona_count": len(
            {
                row.get("persona_id")
                for row in persona_rows
                if row.get("persona_id")
            }
        ),
        "task_distributions": task_distributions,
        "task_normalized_entropy": {
            field: _normalized_entropy(distribution)
            for field, distribution in task_distributions.items()
        },
        "persona_distributions": persona_distributions,
        "persona_normalized_entropy": {
            field: _normalized_entropy(distribution)
            for field, distribution in persona_distributions.items()
        },
        "task_mean_pairwise_hamming": _mean_pairwise_hamming(
            task_rows,
            task_fields,
        ),
        "persona_mean_pairwise_hamming": _mean_pairwise_hamming(
            persona_rows,
            persona_fields,
        ),
        "mean_match_score": (
            round(
                sum(float(pair.get("selected_match_score") or 0) for pair in pairs)
                / len(pairs),
                3,
            )
            if pairs
            else None
        ),
        "mean_match_score_drop": (
            round(
                sum(float(pair.get("selected_match_score_drop") or 0) for pair in pairs)
                / len(pairs),
                3,
            )
            if pairs
            else None
        ),
        "duplicate_persona_count": sum(
            bool(pair.get("selected_persona_duplicate")) for pair in pairs
        ),
        "diversity_cap_fallback_count": sum(
            bool(pair.get("selected_diversity_cap_fallback")) for pair in pairs
        ),
        "quota_violations": quota_violations,
        "counterfactual_attributes": args.counterfactual_attribute,
        "counterfactual_pair_count": len(counterfactuals),
        "counterfactual_pairs": counterfactuals,
    }


def write_outputs(
    pairs: list[dict],
    args: argparse.Namespace,
    persona_count: int,
    *,
    task_pool_count: int,
    matchable_task_count: int,
) -> None:
    out_prefix = args.out_prefix
    out_json = out_prefix.with_suffix(".json")
    out_md = out_prefix.with_suffix(".md")
    out_csv = out_prefix.with_suffix(".csv")
    out_diversity = out_prefix.with_name(out_prefix.name + "_diversity").with_suffix(".json")
    out_json.parent.mkdir(parents=True, exist_ok=True)
    diversity = build_diversity_report(pairs, args)

    metadata = {
        "selection_policy": {
            "goal": "Select a diverse, high-quality task subset, then choose a technically plausible and professionally diverse persona for each task.",
            "task_score": "Inherited feasibility + UX-gap score, combined with deterministic source/repository/language/task-kind/category/tag novelty.",
            "default_matching_goal": "Prioritize who is most likely to encounter/request the task, not who would be strictest as a judge.",
            "persona_match_score": [
                "required-language compatibility from preferred language, ecosystem, or recorded language expertise",
                "role/domain/ecosystem overlap with task tags, with reduced weight for generic parsing/docs/performance tags",
                "Django tasks are split into forms/rendering, template/i18n, ORM/database, request/response, admin, auth/security, and config/tooling subdomains",
                "extra role fit for auth/security, UI/rendering, data/math, concurrency, and docs/deprecation tasks",
                "testing, trust, explanation, and terminal-output preferences are recorded for evaluation but do not affect matching",
            ],
            "match_score": "likelihood_score only; evaluation_signal_score is audit metadata",
            "pair_score": "task.selection_score + selected_persona.match_score; best_persona/top_personas are still preserved for auditing.",
            "unique_assignment": "Use scarcity-first unique matching over near-best candidates, preferring underrepresented professional attributes under configured caps; record any cap or duplicate fallback.",
            "note": "Persona is still injected separately at run time; this selector only chooses which persona should be paired with which task.",
        },
        "task_pool": args.task_pool,
        "sources": args.sources,
        "top_swebench": args.top_swebench,
        "top_deepswe": args.top_deepswe,
        "persona_db": str(args.persona_db),
        "personas_scanned": persona_count,
        "top_k_personas_per_task": args.top_k,
        "unique_assignment_score_window": args.assignment_score_window,
        "minimum_match_score": args.minimum_match_score,
        "allow_repeated_personas": args.allow_repeated_personas,
        "target_pairs": args.target_pairs,
        "task_pool_count": task_pool_count,
        "matchable_task_count": matchable_task_count,
        "selected_task_count": len(pairs),
        "source_quotas": parse_source_quotas(args.source_quota),
        "task_diversity_weight": args.task_diversity_weight,
        "persona_diversity_weight": args.persona_diversity_weight,
        "max_tasks_per_repo": args.max_tasks_per_repo,
        "max_personas_per_role": args.max_personas_per_role,
        "max_personas_per_domain": args.max_personas_per_domain,
        "max_personas_per_ecosystem": args.max_personas_per_ecosystem,
        "minimum_personas_per_seniority": args.minimum_personas_per_seniority,
    }

    out_json.write_text(
        json.dumps({**metadata, "diversity": diversity, "pairs": pairs}, indent=2),
        encoding="utf-8",
    )
    out_diversity.write_text(json.dumps(diversity, indent=2), encoding="utf-8")

    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "rank",
                "task_id",
                "source",
                "repo",
                "language",
                "task_score",
                "ux_gap_score",
                "selected_match_score",
                "selected_likelihood_score",
                "selected_evaluation_signal_score",
                "selected_pair_score",
                "selected_persona_id",
                "selected_persona_name",
                "selected_occupation",
                "selected_role_family",
                "selected_primary_domain",
                "selected_primary_ecosystem",
                "selected_testing_preference",
                "selected_trust_in_agent",
                "selected_duplicate_fallback",
                "selected_diversity_cap_fallback",
                "selected_match_score_drop",
                "selected_match_reasons",
                "best_match_score",
                "best_likelihood_score",
                "best_evaluation_signal_score",
                "best_pair_score",
                "best_persona_id",
                "best_persona_name",
                "best_role_family",
                "best_primary_domain",
                "best_match_reasons",
            ],
        )
        writer.writeheader()
        for rank, pair in enumerate(pairs, 1):
            selected = pair.get("selected_persona") or pair.get("best_persona") or {}
            persona = selected.get("persona") or {}
            best = pair.get("best_persona") or {}
            best_persona = best.get("persona") or {}
            task = pair["task"]
            writer.writerow(
                {
                    "rank": rank,
                    "task_id": task["task_id"],
                    "source": task["source"],
                    "repo": task["repo"],
                    "language": task["language"],
                    "task_score": task["selection_score"],
                    "ux_gap_score": task["ux_gap_score"],
                    "selected_match_score": selected.get("match_score"),
                    "selected_likelihood_score": selected.get("likelihood_score"),
                    "selected_evaluation_signal_score": selected.get("evaluation_signal_score"),
                    "selected_pair_score": pair.get("selected_pair_score", pair["pair_score"]),
                    "selected_persona_id": persona.get("persona_id"),
                    "selected_persona_name": persona.get("name"),
                    "selected_occupation": persona.get("occupation"),
                    "selected_role_family": persona.get("role_family"),
                    "selected_primary_domain": persona.get("primary_domain"),
                    "selected_primary_ecosystem": persona.get("primary_ecosystem"),
                    "selected_testing_preference": persona.get("testing_preference"),
                    "selected_trust_in_agent": persona.get("trust_in_agent"),
                    "selected_duplicate_fallback": pair.get("selected_persona_duplicate", False),
                    "selected_diversity_cap_fallback": pair.get(
                        "selected_diversity_cap_fallback",
                        False,
                    ),
                    "selected_match_score_drop": pair.get("selected_match_score_drop"),
                    "selected_match_reasons": "; ".join(selected.get("match_reasons") or []),
                    "best_match_score": best.get("match_score"),
                    "best_likelihood_score": best.get("likelihood_score"),
                    "best_evaluation_signal_score": best.get("evaluation_signal_score"),
                    "best_pair_score": pair.get("pair_score"),
                    "best_persona_id": best_persona.get("persona_id"),
                    "best_persona_name": best_persona.get("name"),
                    "best_role_family": best_persona.get("role_family"),
                    "best_primary_domain": best_persona.get("primary_domain"),
                    "best_match_reasons": "; ".join(best.get("match_reasons") or []),
                }
            )

    lines = [
        "# Task-Persona Pair Selection",
        "",
        "This selector changes the unit of selection from task-only to task-persona pairs.",
        "For each original SWE-bench Verified or DeepSWE task in the selected pool, it chooses the persona most likely to plausibly request and evaluate that task.",
        "",
        f"- Task pool: `{args.task_pool}`",
        f"- Sources: `{', '.join(args.sources)}`",
        f"- Personas scanned: `{persona_count}` from `{args.persona_db}`",
        f"- Top personas retained per task: `{args.top_k}`",
        f"- Repeated personas allowed: `{args.allow_repeated_personas}`",
        f"- Matchable tasks: `{matchable_task_count}/{task_pool_count}`",
        f"- Task mean pairwise diversity: `{diversity['task_mean_pairwise_hamming']}`",
        f"- Persona mean pairwise diversity: `{diversity['persona_mean_pairwise_hamming']}`",
        f"- Mean persona match-score drop: `{diversity['mean_match_score_drop']}`",
        f"- Diversity-cap fallbacks: `{diversity['diversity_cap_fallback_count']}`",
        f"- Counterfactual A/B candidates: `{diversity['counterfactual_pair_count']}`",
        "- `best_persona` is the raw best match for each task and may repeat.",
        "- `selected_persona` is the displayed assignment; by default it tries to avoid repeated personas and falls back to the raw best when the retained top-k candidates are exhausted.",
        "- Pair score = inherited task selection score + persona match score.",
        "",
        "## Selection Logic",
        "",
        "- Task side: reuse the existing SWE-bench/DeepSWE selection scores for feasibility and UX-gap potential.",
        "- Task signature: infer language, repo family, domain tags, and task kind from the original task text/metadata.",
        "- Persona side: infer role/domain/ecosystem/work-context tags and retain interaction preferences only as secondary evaluation signals.",
        "- Match side: reward occupational/domain/ecosystem overlap; for high evidence/UX-gap tasks, retain verification, explanation, trust, and terminal-visible evidence only as low-weight secondary evaluation signals.",
        "- Default score now prioritizes task likelihood; strict evaluation preferences are only low-weight secondary signals.",
        "",
        "## Top Pairs",
        "",
        "| Rank | Task | Source | Repo | Task score | UX gap | Persona | Match | Why this persona fits |",
        "|---:|---|---|---|---:|---:|---|---:|---|",
    ]
    for rank, pair in enumerate(pairs[: min(50, len(pairs))], 1):
        task = pair["task"]
        selected = pair.get("selected_persona") or pair.get("best_persona")
        persona = selected["persona"] if selected else {}
        why = "; ".join((selected or {}).get("match_reasons") or [])
        dup = " duplicate fallback" if pair.get("selected_persona_duplicate") else ""
        lines.append(
            f"| {rank} | `{task['task_id']}` | {task['source']} | `{task['repo']}` | "
            f"{task['selection_score']} | {task['ux_gap_score']} | "
            f"`{persona.get('persona_id', '')}` {persona.get('name', '')} "
            f"({persona.get('role_family', '')}, {persona.get('primary_domain', '')}) | "
            f"{(selected or {}).get('match_score', '')}{dup} | {why} |"
        )
    lines.extend(
        [
            "",
            "## Outputs",
            "",
            f"- JSON: `{out_json.relative_to(REPO_TOP)}`",
            f"- CSV: `{out_csv.relative_to(REPO_TOP)}`",
            f"- Diversity audit: `{out_diversity.relative_to(REPO_TOP)}`",
        ]
    )
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_args(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--persona-db", type=Path, default=DEFAULT_PERSONA_DB)
    ap.add_argument(
        "--sources",
        nargs="+",
        choices=["swebench", "deepswe"],
        default=["swebench", "deepswe"],
    )
    ap.add_argument("--task-pool", choices=["top", "all"], default="top")
    ap.add_argument("--top-swebench", type=int, default=30)
    ap.add_argument("--top-deepswe", type=int, default=30)
    ap.add_argument(
        "--max-personas",
        type=int,
        default=100000,
        help="Maximum personas to scan. Use 0 to scan the whole persona DB.",
    )
    ap.add_argument("--top-k", type=int, default=500)
    ap.add_argument(
        "--assignment-score-window",
        type=int,
        default=25,
        help="For unique assignment, only treat candidates within this many match-score points of the raw best persona as near-best alternatives.",
    )
    ap.add_argument(
        "--minimum-match-score",
        type=int,
        default=40,
        help="Drop tasks whose best available persona scores below this threshold.",
    )
    ap.add_argument(
        "--allow-repeated-personas",
        action="store_true",
        help="Keep the raw best persona for each task even if the same persona is selected many times.",
    )
    ap.add_argument(
        "--target-pairs",
        type=int,
        default=0,
        help="Select up to this many diverse, matchable tasks. Zero keeps the full task pool.",
    )
    ap.add_argument(
        "--source-quota",
        action="append",
        default=[],
        metavar="SOURCE=COUNT",
        help="Optional target count per source, for example swebench=45 or deepswe=48.",
    )
    ap.add_argument("--max-tasks-per-repo", type=int, default=2)
    ap.add_argument("--task-diversity-weight", type=float, default=12.0)
    ap.add_argument("--persona-diversity-weight", type=float, default=3.0)
    ap.add_argument("--max-personas-per-role", type=int, default=15)
    ap.add_argument("--max-personas-per-domain", type=int, default=15)
    ap.add_argument("--max-personas-per-ecosystem", type=int, default=18)
    ap.add_argument("--minimum-personas-per-seniority", type=int, default=8)
    ap.add_argument(
        "--counterfactual-attribute",
        action="append",
        default=[],
        choices=sorted(COUNTERFACTUAL_ATTRIBUTES),
        help="Find technically matched A/B persona candidates that differ on this preference.",
    )
    ap.add_argument(
        "--out-prefix",
        type=Path,
        default=DEFAULT_OUT_PREFIX,
        help="Output prefix; .json/.md/.csv will be written next to this path.",
    )
    return ap.parse_args(argv)


def parse_source_quotas(raw: list[str]) -> dict[str, int]:
    quotas: dict[str, int] = {}
    for item in raw:
        source, separator, count = item.partition("=")
        if not separator or source not in SOURCE_LABELS:
            raise ValueError(
                f"invalid --source-quota {item!r}; expected "
                f"{'|'.join(sorted(SOURCE_LABELS))}=COUNT"
            )
        value = int(count)
        if value < 0:
            raise ValueError("--source-quota values must be non-negative")
        quotas[SOURCE_LABELS[source]] = value
    return quotas


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    args.persona_db = args.persona_db.resolve()
    args.out_prefix = args.out_prefix if args.out_prefix.is_absolute() else (REPO_TOP / args.out_prefix)
    max_personas = None if args.max_personas == 0 else args.max_personas
    task_pool = load_tasks(set(args.sources), args.task_pool, args.top_swebench, args.top_deepswe)
    if not task_pool:
        raise SystemExit("no tasks found")
    task_pool_count = len(task_pool)
    pairs, persona_count = build_pairs(
        task_pool,
        args.persona_db,
        max_personas,
        args.top_k,
    )
    matchable_task_count = sum(
        int(((pair.get("best_persona") or {}).get("match_score") or 0))
        >= args.minimum_match_score
        for pair in pairs
    )
    tasks = task_pool
    if args.target_pairs:
        try:
            tasks, pairs = select_diverse_matchable_pairs(
                task_pool,
                pairs,
                args.target_pairs,
                minimum_match_score=args.minimum_match_score,
                max_per_repo=args.max_tasks_per_repo,
                diversity_weight=args.task_diversity_weight,
                source_quotas=parse_source_quotas(args.source_quota),
            )
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
    task_count = len(pairs)
    pairs = assign_selected_personas(
        pairs,
        args.allow_repeated_personas,
        args.assignment_score_window,
        args.minimum_match_score,
        diversity_weight=args.persona_diversity_weight,
        max_per_role=args.max_personas_per_role,
        max_per_domain=args.max_personas_per_domain,
        max_per_ecosystem=args.max_personas_per_ecosystem,
        seniority_floor=args.minimum_personas_per_seniority,
    )
    write_outputs(
        pairs,
        args,
        persona_count,
        task_pool_count=task_pool_count,
        matchable_task_count=matchable_task_count,
    )
    print(f"tasks paired: {len(pairs)}")
    print(f"tasks selected: {len(tasks)}/{task_pool_count}")
    print(f"tasks below match threshold: {task_pool_count - matchable_task_count}")
    print(f"matchable tasks not selected: {matchable_task_count - len(tasks)}")
    print(f"tasks dropped during persona assignment: {task_count - len(pairs)}")
    print(f"personas scanned: {persona_count}")
    print(f"wrote {args.out_prefix.with_suffix('.json').relative_to(REPO_TOP)}")
    print(f"wrote {args.out_prefix.with_suffix('.md').relative_to(REPO_TOP)}")
    print(f"wrote {args.out_prefix.with_suffix('.csv').relative_to(REPO_TOP)}")
    diversity_path = args.out_prefix.with_name(args.out_prefix.name + "_diversity").with_suffix(
        ".json"
    )
    print(f"wrote {diversity_path.relative_to(REPO_TOP)}")
    for idx, pair in enumerate(pairs[:10], 1):
        task = pair["task"]
        selected = pair.get("selected_persona") or pair.get("best_persona")
        persona = selected["persona"] if selected else {}
        print(
            idx,
            task["task_id"],
            "->",
            persona.get("persona_id"),
            persona.get("role_family"),
            "match",
            selected.get("match_score") if selected else None,
            "pair",
            pair.get("selected_pair_score", pair["pair_score"]),
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
