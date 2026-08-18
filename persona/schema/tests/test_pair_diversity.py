from argparse import Namespace

import pytest

from src.scripts.select_task_persona_pairs import (
    TaskProfile,
    assign_selected_personas,
    build_counterfactual_candidates,
    build_diversity_report,
    select_diverse_tasks,
    select_diverse_matchable_pairs,
)


def _task(
    task_id: str,
    source: str,
    repo: str,
    language: str,
    task_kind: str,
    score: int = 90,
) -> TaskProfile:
    return TaskProfile(
        task_id=task_id,
        source=source,
        repo=repo,
        language=language,
        category="framework" if language == "python" else "tooling",
        selection_score=score,
        ux_gap_score=8,
        feasibility_score=8,
        infra_risk_score=0,
        instruction_preview="test",
        raw_path=f"/{task_id}",
        tags={language, task_kind},
        task_kind=task_kind,
        task_reasons=[],
    )


def _candidate(
    persona_id: str,
    score: int,
    *,
    role: str,
    domain: str,
    ecosystem: str,
    seniority: str = "senior",
    trust: str = "medium",
    testing: str = "require-tests",
) -> dict:
    persona = {
        "persona_id": persona_id,
        "role_family": role,
        "primary_domain": domain,
        "primary_ecosystem": ecosystem,
        "seniority": seniority,
        "preferred_language": "python",
        "coding_expertise": "advanced",
        "testing_preference": testing,
        "trust_in_agent": trust,
        "explanation_demand": "medium",
        "review_granularity": "summary",
        "command_confirmation": "confirm-risky",
        "terminal_output_verbosity": "concise",
    }
    return {"match_score": score, "persona": persona}


def _pair(task_id: str, candidates: list[dict]) -> dict:
    return {
        "task": {
            "task_id": task_id,
            "source": "DeepSWE",
            "repo": task_id,
            "language": "python",
            "task_kind": "bug_fix",
            "category": "framework",
            "selection_score": 90,
        },
        "top_personas": candidates,
        "best_persona": candidates[0],
        "pair_score": 90 + candidates[0]["match_score"],
    }


def test_select_diverse_tasks_respects_source_quotas_and_repo_cap():
    tasks = [
        _task("d1", "DeepSWE", "repo-a", "python", "feature"),
        _task("d2", "DeepSWE", "repo-a", "python", "feature", 89),
        _task("d3", "DeepSWE", "repo-b", "go", "bug_fix", 88),
        _task("s1", "SWE-bench Verified", "repo-c", "python", "bug_fix"),
        _task("s2", "SWE-bench Verified", "repo-c", "python", "feature", 89),
        _task("s3", "SWE-bench Verified", "repo-d", "rust", "enhancement", 88),
    ]

    selected = select_diverse_tasks(
        tasks,
        4,
        max_per_repo=1,
        source_quotas={"DeepSWE": 2, "SWE-bench Verified": 2},
    )

    assert [task.task_id for task in selected] == [
        task.task_id
        for task in select_diverse_tasks(
            tasks,
            4,
            max_per_repo=1,
            source_quotas={"DeepSWE": 2, "SWE-bench Verified": 2},
        )
    ]
    assert {source: sum(task.source == source for task in selected) for source in {
        "DeepSWE",
        "SWE-bench Verified",
    }} == {"DeepSWE": 2, "SWE-bench Verified": 2}
    assert max(sum(task.repo == repo for task in selected) for repo in {t.repo for t in tasks}) == 1


def test_task_source_quotas_cannot_exceed_target():
    with pytest.raises(ValueError, match="exceed"):
        select_diverse_tasks(
            [_task("d1", "DeepSWE", "repo-a", "python", "feature")],
            1,
            source_quotas={"DeepSWE": 2},
        )


def test_target_is_an_upper_bound_after_filtering_unmatchable_tasks():
    tasks = [
        _task("unmatched", "DeepSWE", "repo-a", "python", "feature", 100),
        _task("matched-a", "DeepSWE", "repo-b", "go", "bug_fix", 90),
        _task("matched-b", "DeepSWE", "repo-c", "rust", "enhancement", 80),
    ]
    pairs = [
        _pair(
            "unmatched",
            [_candidate("p0", 30, role="backend", domain="web", ecosystem="django")],
        ),
        _pair(
            "matched-a",
            [_candidate("p1", 90, role="systems", domain="tools", ecosystem="go")],
        ),
        _pair(
            "matched-b",
            [_candidate("p2", 80, role="systems", domain="tools", ecosystem="rust")],
        ),
    ]

    selected_tasks, selected_pairs = select_diverse_matchable_pairs(
        tasks,
        pairs,
        3,
        minimum_match_score=40,
        max_per_repo=1,
        diversity_weight=12,
        source_quotas=None,
    )

    assert {task.task_id for task in selected_tasks} == {"matched-a", "matched-b"}
    assert {pair["task"]["task_id"] for pair in selected_pairs} == {
        "matched-a",
        "matched-b",
    }


def test_persona_assignment_uses_near_best_diversity_without_leaving_window():
    pairs = [
        _pair(
            "task-a",
            [
                _candidate("p1", 90, role="backend", domain="web", ecosystem="django"),
                _candidate("p2", 88, role="systems", domain="tools", ecosystem="rust"),
            ],
        ),
        _pair(
            "task-b",
            [
                _candidate("p3", 90, role="backend", domain="web", ecosystem="django"),
                _candidate("p4", 87, role="data", domain="analytics", ecosystem="pandas"),
                _candidate("p5", 50, role="security", domain="security", ecosystem="linux"),
            ],
        ),
    ]

    assigned = assign_selected_personas(
        pairs,
        False,
        5,
        40,
        diversity_weight=4,
        max_per_role=1,
        max_per_domain=1,
        max_per_ecosystem=1,
    )

    selected = {
        pair["task"]["task_id"]: pair["selected_persona"]["persona"]["persona_id"]
        for pair in assigned
    }
    assert set(selected.values()) == {"p1", "p4"}
    assert all(pair["selected_match_score_drop"] <= 5 for pair in assigned)


def test_counterfactual_candidates_hold_technical_profile_constant():
    candidates = [
        _candidate(
            "low-trust",
            90,
            role="backend",
            domain="web",
            ecosystem="django",
            trust="low",
        ),
        _candidate(
            "high-trust",
            88,
            role="backend",
            domain="web",
            ecosystem="django",
            trust="high",
        ),
        _candidate(
            "different-role",
            92,
            role="systems",
            domain="web",
            ecosystem="django",
            trust="high",
        ),
        _candidate(
            "different-testing",
            91,
            role="backend",
            domain="web",
            ecosystem="django",
            trust="high",
            testing="skip-tests",
        ),
    ]

    rows = build_counterfactual_candidates(
        [_pair("task-a", candidates)],
        ["trust_in_agent"],
        score_window=5,
        minimum_match_score=40,
    )

    assert len(rows) == 1
    assert {rows[0]["persona_a_id"], rows[0]["persona_b_id"]} == {
        "low-trust",
        "high-trust",
    }
    assert rows[0]["persona_a_value"] != rows[0]["persona_b_value"]
    assert rows[0]["controlled_interaction_profile"]["testing_preference"] == (
        "require-tests"
    )


def test_diversity_report_exposes_distribution_and_score_loss():
    candidates = [
        _candidate("p1", 90, role="backend", domain="web", ecosystem="django"),
        _candidate("p2", 88, role="systems", domain="tools", ecosystem="rust"),
    ]
    pairs = assign_selected_personas(
        [_pair("task-a", candidates)],
        False,
        5,
        40,
        diversity_weight=3,
    )
    args = Namespace(
        max_personas_per_role=1,
        max_personas_per_domain=1,
        max_personas_per_ecosystem=1,
        counterfactual_attribute=[],
        assignment_score_window=5,
        minimum_match_score=40,
    )

    report = build_diversity_report(pairs, args)

    assert report["pair_count"] == 1
    assert report["unique_persona_count"] == 1
    assert report["task_distributions"]["source"] == {"DeepSWE": 1}
    assert report["mean_match_score_drop"] == 0.0
