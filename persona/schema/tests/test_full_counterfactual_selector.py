from src.scripts.select_full_persona_counterfactuals import (
    PREFERENCE_DISTANCE_FIELDS,
    TECHNICAL_CONTROL_FIELDS,
    hamming_distance,
    select_counterfactual,
)


def _candidate(
    persona_id: str,
    score: int,
    *,
    testing: str = "require-tests",
    trust: str = "low",
    role: str = "backend-engineering",
) -> dict:
    persona = {
        "persona_id": persona_id,
        "role_family": role,
        "primary_domain": "web-services",
        "primary_ecosystem": "python-web",
        "preferred_language": "python",
        "coding_expertise": "high",
        "testing_preference": testing,
        "documentation_preference": "required",
        "performance_sensitivity": "low",
        "dependency_preference": "minimal-deps",
        "trust_in_agent": trust,
        "explanation_demand": "wants-explanation",
        "review_granularity": "line-by-line",
        "command_confirmation": "confirm-each",
        "terminal_output_verbosity": "verbose",
    }
    assert all(persona[field] for field in TECHNICAL_CONTROL_FIELDS)
    assert all(persona[field] for field in PREFERENCE_DISTANCE_FIELDS)
    return {"match_score": score, "persona": persona}


def test_hamming_distance_counts_only_configured_preferences():
    baseline = _candidate("baseline", 100)["persona"]
    counterfactual = _candidate(
        "counterfactual",
        100,
        testing="skip-tests",
        trust="high",
    )["persona"]
    counterfactual["role_family"] = "systems-engineering"

    assert hamming_distance(baseline, counterfactual) == 2


def test_counterfactual_selection_reproduces_objective_and_tie_break():
    baseline = _candidate("baseline", 100)
    higher_score_shorter_distance = _candidate("higher-score", 100, trust="high")
    lexical_later = _candidate(
        "persona-z",
        96,
        testing="skip-tests",
        trust="high",
    )
    lexical_first = _candidate(
        "persona-a",
        96,
        testing="skip-tests",
        trust="high",
    )
    wrong_technical_profile = _candidate(
        "wrong-role",
        99,
        testing="skip-tests",
        trust="high",
        role="systems-engineering",
    )
    pair = {
        "task": {"task_id": "task-a"},
        "selected_persona": baseline,
        "top_personas": [
            baseline,
            higher_score_shorter_distance,
            lexical_later,
            lexical_first,
            wrong_technical_profile,
        ],
    }

    selected, distance = select_counterfactual(
        pair,
        baseline_ids={"baseline"},
        used_counterfactual_ids=set(),
        minimum_match_score=40,
        maximum_score_drop=25,
    )

    assert selected["persona"]["persona_id"] == "persona-a"
    assert distance == 2


def test_counterfactual_selection_enforces_global_uniqueness_and_score_window():
    baseline = _candidate("baseline", 100)
    already_used = _candidate(
        "already-used",
        100,
        testing="skip-tests",
        trust="high",
    )
    outside_window = _candidate(
        "outside-window",
        70,
        testing="skip-tests",
        trust="high",
    )
    fallback = _candidate("fallback", 98, testing="skip-tests")
    pair = {
        "task": {"task_id": "task-a"},
        "selected_persona": baseline,
        "top_personas": [baseline, already_used, outside_window, fallback],
    }

    selected, distance = select_counterfactual(
        pair,
        baseline_ids={"baseline"},
        used_counterfactual_ids={"already-used"},
        minimum_match_score=40,
        maximum_score_drop=25,
    )

    assert selected["persona"]["persona_id"] == "fallback"
    assert distance == 1
