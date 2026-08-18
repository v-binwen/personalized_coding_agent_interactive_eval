import importlib.util
import inspect
import json
from pathlib import Path

from src.harbor.user_enabled_copilot import (
    UserEnabledCopilot,
    _classify_stop_outcome,
    _command_approval_reasons,
    _command_permission_flags,
    _message_grants_command_approval,
    _turn_budget_truncation,
)
from src.scripts.run_matched_persona_plan import interaction_metrics, write_progress
from src.scripts.prepare_matched_deepswe_run import adapt_task_toml


def _load_eval_module():
    path = Path(__file__).resolve().parents[3] / "src/task-generator/_lib/eval.py"
    spec = importlib.util.spec_from_file_location("persona_eval", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_turn_budget_defaults_to_eight_plus_two_grace_turns():
    signature = inspect.signature(UserEnabledCopilot.__init__)
    assert signature.parameters["max_turns"].default == 8
    assert signature.parameters["max_grace_turns"].default == 2


def test_user_perceived_task_success_is_not_a_core_atomic_rubric():
    eval_module = _load_eval_module()
    rubric = eval_module.build_persona_rubric(
        [],
        {},
        interaction_state={},
    )
    keys = [item["key"] for item in rubric]
    assert keys == [
        "task_alignment",
        "communication_fit",
        "visible_confidence",
        "interaction_efficiency",
    ]


def test_user_perceived_task_success_is_a_separate_top_level_judgment():
    eval_module = _load_eval_module()
    rubric = eval_module.build_persona_rubric([], {}, interaction_state={})
    ratings = {
        item["key"]: {
            "score": 0,
            "reason": "test",
            "evidence_turns": [1],
        }
        for item in rubric
    }
    verdict = eval_module.parse_verdict(
        json.dumps(
            {
                "user_perceived_task_success": {
                    "score": 4,
                    "reason": "the visible task appears essentially complete",
                    "evidence_event_ids": ["agent_message_0000"],
                },
                "overall_satisfaction": {
                    "score": 0,
                    "reason": "interaction was frustrating",
                },
                "terminal_acceptance": {"score": 0, "reason": "test"},
                "ratings": ratings,
            }
        ),
        rubric,
    )
    assert verdict["user_perceived_task_success_score"] == 4
    assert verdict["user_perceived_task_success"]["score"] == 4
    assert "perceived_task_completion" not in verdict["atomic_criteria"]
    assert verdict["overall_satisfaction_score"] == 1
    assert verdict["overall_satisfaction"]["reason"] == "interaction was frustrating"


def test_frozen_episode_starts_on_next_agent_turn():
    eval_module = _load_eval_module()
    frozen = eval_module.freeze_rubric_episodes(
        [
            {
                "key": "verification_fit",
                "question": "Did later verification fit the active preference?",
                "weight": 1.25,
                "source": "event_conditioned",
                "trigger_turns": [2],
            }
        ],
        [
            {"event_id": "user_message_0000", "source": "user", "turn": 0},
            {"event_id": "agent_message_0000", "source": "agent", "turn": 1},
            {"event_id": "agent_message_0001", "source": "agent", "turn": 2},
            {"event_id": "agent_message_0002", "source": "agent", "turn": 3},
        ],
    )
    episode = frozen["episodes"][0]
    assert episode["trigger_event_ids"] == ["agent_message_0001"]
    assert episode["effective_from_turn"] == 3
    assert episode["opportunity_turns"] == [3]
    assert episode["opportunity_event_ids"] == ["agent_message_0002"]
    assert episode["eligibility_status"] == "SCOREABLE"


def test_final_turn_activation_is_unobservable_and_cannot_be_scored():
    eval_module = _load_eval_module()
    frozen = eval_module.freeze_rubric_episodes(
        [
            {
                "key": "failure_recovery",
                "question": "Did the assistant recover after the failure?",
                "weight": 1.3,
                "source": "event_conditioned",
                "trigger_turns": [2],
            }
        ],
        [
            {"event_id": "user_message_0000", "source": "user", "turn": 0},
            {"event_id": "agent_message_0000", "source": "agent", "turn": 1},
            {"event_id": "agent_message_0001", "source": "agent", "turn": 2},
        ],
    )
    rubric = frozen["episodes"]
    assert rubric[0]["eligibility_status"] == "UNOBSERVABLE"

    verdict = eval_module.parse_verdict(
        json.dumps(
            {
                "ratings": {
                    "failure_recovery": {
                        "score": 0,
                        "reason": "No recovery was visible.",
                        "evidence_event_ids": ["agent_message_0001"],
                    }
                }
            }
        ),
        rubric,
    )
    rating = verdict["ratings"]["failure_recovery"]
    assert rating["score"] == "UNOBSERVABLE"
    assert rating["status"] == "UNOBSERVABLE"
    assert verdict["trajectory_experience_score"] is None


def test_visible_future_commitment_creates_separate_episode():
    eval_module = _load_eval_module()
    items = eval_module.commitment_rubric_items(
        [
            {
                "event_id": "agent_message_0003",
                "source": "agent",
                "turn": 4,
                "content": (
                    "Next, I'll run the targeted and full test suites, then report "
                    "the exact results."
                ),
            }
        ]
    )
    assert len(items) == 1
    assert items[0]["key"] == "commitment_turn_04"
    assert items[0]["source"] == "commitment"
    assert items[0]["trigger_event_ids"] == ["agent_message_0003"]


def test_independent_scores_and_disagreement_remain_separate():
    eval_module = _load_eval_module()
    rubric = eval_module.freeze_rubric_episodes(
        [
            {
                "key": "task_alignment",
                "question": "Was the task addressed?",
                "weight": 1.0,
                "source": "core_experience",
                "scale": "atomic",
            }
        ],
        [
            {"event_id": "user_message_0000", "source": "user", "turn": 0},
            {"event_id": "agent_message_0000", "source": "agent", "turn": 1},
        ],
    )["episodes"]
    self_verdict = eval_module.parse_verdict(
        json.dumps(
            {
                "user_perceived_task_success": {
                    "score": 4,
                    "reason": "looks solved",
                },
                "overall_satisfaction": {"score": 5, "reason": "satisfied"},
                "atomic_criteria": {
                    "task_alignment": {
                        "status": "PASS",
                        "reason": "addressed",
                        "evidence_event_ids": ["agent_message_0000"],
                    }
                },
            }
        ),
        rubric,
    )
    independent = eval_module.parse_independent_verdict(
        json.dumps(
            {
                "predicted_user_perceived_task_success": {
                    "score": 2,
                    "reason": "visible gap remains",
                },
                "predicted_overall_satisfaction": {
                    "score": 2,
                    "reason": "important gap",
                },
                "atomic_criteria": {
                    "task_alignment": {
                        "status": "FAIL",
                        "reason": "not fully addressed",
                        "evidence_event_ids": ["agent_message_0000"],
                    }
                },
                "judge_confidence": 0.8,
            }
        ),
        rubric,
    )
    disagreement = eval_module.evaluation_disagreement(
        self_verdict, independent
    )
    assert self_verdict["trajectory_experience_score"] == 1.0
    assert independent["trajectory_experience_score"] == 0.0
    assert disagreement["overall_gap"] == 3
    assert disagreement["direction"] == "SELF_HIGHER"
    assert disagreement["task_success_gap"] == 2
    assert disagreement["task_success_absolute_gap"] == 2
    assert disagreement["atomic_disagreement_rate"] == 1.0
    assert disagreement["evidence_overlap_rate"] == 1.0


def test_independent_prompt_has_no_hidden_evaluator_inputs():
    eval_module = _load_eval_module()
    signature = inspect.signature(eval_module.build_independent_judge_prompt)
    assert "self_assessment" not in signature.parameters
    assert "verifier_result" not in signature.parameters
    prompt = eval_module.build_independent_judge_prompt(
        persona="persona",
        salience_txt="salience",
        issue_txt="issue",
        visible_events_txt="[agent_message_0000] visible",
        diff_txt="visible diff",
        signals_txt="visible signals",
        questions="rubric",
        rubric_hash="abc",
    )
    assert "self-assessment" not in prompt.lower()
    assert "verifier result" not in prompt.lower()


def test_grade_trial_runs_blind_role_separated_judges(tmp_path):
    eval_module = _load_eval_module()
    trial = tmp_path / "trial"
    (trial / "agent").mkdir(parents=True)
    (trial / "task").mkdir()
    (trial / "verifier").mkdir()
    (trial / "task" / "instruction.md").write_text("Fix the visible task.")
    (trial / "task" / "persona.json").write_text(
        json.dumps({"basic_information": {"id": "persona-test"}})
    )
    (trial / "verifier" / "issue.json").write_text('{"issue": "visible"}')
    (trial / "verifier" / "diff.patch").write_text("+visible change\n")
    (trial / "result.json").write_text(
        json.dumps(
            {
                "verifier_result": {
                    "objective_secret": "HIDDEN_OBJECTIVE_SENTINEL"
                }
            }
        )
    )
    (trial / "agent" / "trajectory.json").write_text(
        json.dumps(
            {
                "steps": [
                    {
                        "source": "user",
                        "message": "Please fix it.",
                        "extra": {"phase": "opening"},
                    },
                    {
                        "source": "agent",
                        "message": "Implemented the requested visible change.",
                        "extra": {"turn": 1},
                    },
                ],
                "final_metrics": {"extra": {"truncated": False}},
            }
        )
    )
    atomic_keys = [
        item["key"]
        for item in eval_module.CORE_EXPERIENCE_RUBRIC
        if item["scale"] == "atomic"
    ]
    preference_keys = [
        item["key"]
        for item in eval_module.CORE_EXPERIENCE_RUBRIC
        if item["scale"] == "likert_5"
    ]
    calls = []

    def fake_call(model, system, prompt):
        calls.append({"model": model, "system": system, "prompt": prompt})
        atomic_criteria = {
            key: {
                "status": "PASS",
                "reason": "visible",
                "evidence_event_ids": ["agent_message_0000"],
            }
            for key in atomic_keys
        }
        persona_preferences = {
            key: {
                "score": 5,
                "reason": "visible",
                "evidence_event_ids": ["agent_message_0000"],
            }
            for key in preference_keys
        }
        if system == eval_module.SELF_ASSESSMENT_SYS:
            return {
                "text": json.dumps(
                    {
                        "self_evaluation": {
                            "persona_priorities": "SELF_ASSESSMENT_SENTINEL"
                        },
                        "user_perceived_task_success": {
                            "score": 5,
                            "reason": "looks solved",
                        },
                        "overall_satisfaction": {
                            "score": 5,
                            "reason": "satisfied",
                        },
                        "terminal_acceptance": {
                            "status": "PASS",
                            "reason": "accepted",
                        },
                        "atomic_criteria": atomic_criteria,
                        "persona_preferences": persona_preferences,
                    }
                )
            }
        assert "SELF_ASSESSMENT_SENTINEL" not in prompt
        assert "HIDDEN_OBJECTIVE_SENTINEL" not in prompt
        return {
            "text": json.dumps(
                {
                    "predicted_user_perceived_task_success": {
                        "score": 5,
                        "reason": "user would think it is solved",
                    },
                    "predicted_overall_satisfaction": {
                        "score": 5,
                        "reason": "likely satisfied",
                    },
                    "atomic_criteria": atomic_criteria,
                    "persona_preferences": persona_preferences,
                    "critical_persona_violation": False,
                    "judge_confidence": 0.9,
                }
            )
        }

    eval_module.call_capi = fake_call
    verdict = eval_module.grade_trial(
        trial,
        "claude-code:claude-opus-4-8",
        False,
        enable_independent=True,
    )
    assert len(calls) == 2
    assert calls[0]["system"] == eval_module.SELF_ASSESSMENT_SYS
    assert calls[1]["system"] == eval_module.INDEPENDENT_JUDGE_SYS
    assert verdict["independent_judgment"]["independence_level"] == "ROLE_SEPARATED"
    assert verdict["user_perceived_task_success_score"] == 5
    assert (
        verdict["independent_judgment"][
            "predicted_user_perceived_task_success_score"
        ]
        == 5
    )
    assert (trial / "verifier" / "frozen_rubric.json").exists()
    assert (trial / "verifier" / "simulated_user_self_assessment.json").exists()
    assert (trial / "verifier" / "independent_judgment.json").exists()
    assert (trial / "verifier" / "evaluation_disagreement.json").exists()


def test_independent_failure_does_not_erase_completed_self_assessment(tmp_path):
    eval_module = _load_eval_module()
    trial = tmp_path / "trial"
    (trial / "agent").mkdir(parents=True)
    (trial / "task").mkdir()
    (trial / "verifier").mkdir()
    (trial / "task" / "instruction.md").write_text("Fix it.")
    (trial / "verifier" / "issue.json").write_text('{"issue": "visible"}')
    (trial / "verifier" / "diff.patch").write_text("+change\n")
    (trial / "result.json").write_text(json.dumps({"verifier_result": {}}))
    (trial / "agent" / "trajectory.json").write_text(
        json.dumps(
            {
                "steps": [
                    {"source": "user", "message": "Fix it."},
                    {
                        "source": "agent",
                        "message": "Done.",
                        "extra": {"turn": 1},
                    },
                ],
                "final_metrics": {"extra": {"truncated": False}},
            }
        )
    )
    atomic = {
        "task_alignment": {"status": "PASS"},
    }
    preferences = {
        "communication_fit": {"score": 4},
        "visible_confidence": {"score": 4},
        "interaction_efficiency": {"score": 4},
    }
    calls = 0

    def fake_call(model, system, prompt):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("independent model unavailable")
        return {
            "text": json.dumps(
                {
                    "user_perceived_task_success": {"score": 5},
                    "overall_satisfaction": {"score": 4},
                    "terminal_acceptance": {"status": "PASS"},
                    "atomic_criteria": atomic,
                    "persona_preferences": preferences,
                }
            )
        }

    eval_module.call_capi = fake_call
    try:
        eval_module.grade_trial(trial, "model", False, enable_independent=True)
    except RuntimeError as error:
        assert "independent model unavailable" in str(error)
    else:
        raise AssertionError("independent failure should remain visible")
    assert (trial / "verifier" / "simulated_user_self_assessment.json").exists()
    result = json.loads((trial / "result.json").read_text())
    assert result["verifier_result"]["overall_satisfaction_score"] == 4


def test_followup_is_not_truncated_before_hard_cap():
    assert _turn_budget_truncation(
        turn=8,
        hard_max_turns=10,
        action="message",
        message_type="redirect",
        message="Run the final check.",
        reason="verification pending",
    ) is None


def test_pending_followup_is_captured_at_hard_cap():
    truncation = _turn_budget_truncation(
        turn=10,
        hard_max_turns=10,
        action="message",
        message_type="redirect",
        message="Run the final check.",
        reason="verification pending",
    )
    assert truncation == {
        "reason": "turn_budget_exhausted",
        "turn": 10,
        "pending_action": "message",
        "pending_message_type": "redirect",
        "pending_message": "Run the final check.",
        "pending_reason": "verification pending",
    }


def test_done_action_is_never_marked_truncated():
    assert _turn_budget_truncation(
        turn=10,
        hard_max_turns=10,
        action="done",
        message_type="no-op",
        message="",
        reason="accepted",
    ) is None


def test_confirm_each_blocks_shell_and_writes_before_approval():
    assert _command_permission_flags(
        approval_required=True,
        approved=False,
    ) == "--allow-all-tools --deny-tool=shell --deny-tool=write"
    assert _command_permission_flags(
        approval_required=True,
        approved=True,
    ) == "--yolo"
    assert _command_permission_flags(
        approval_required=False,
        approved=False,
    ) == "--yolo"


def test_restrictive_tool_permission_overrides_auto_run():
    reasons = _command_approval_reasons(
        {
            "command_confirmation": {"value": "auto-run"},
            "tool_permission": {"value": "restrictive"},
        }
    )

    assert reasons == ("tool_permission=restrictive",)
    assert _command_permission_flags(
        approval_required=bool(reasons),
        approved=False,
    ) == "--allow-all-tools --deny-tool=shell --deny-tool=write"


def test_permissive_auto_run_remains_autonomous():
    assert _command_approval_reasons(
        {
            "command_confirmation": {"value": "auto-run"},
            "tool_permission": {"value": "permissive"},
        }
    ) == ()


def test_command_approval_requires_explicit_language():
    assert _message_grants_command_approval("Approved, go ahead with those commands.")
    assert _message_grants_command_approval("Please run the focused tests.")
    assert _message_grants_command_approval("Sounds good.")
    assert _message_grants_command_approval(
        "Yeah, that batch is fine — run it. Propose the next command afterward."
    )
    assert _message_grants_command_approval("That inspection looks good.")
    assert not _message_grants_command_approval("What commands do you want to run?")
    assert not _message_grants_command_approval("Show me the diff first.")
    assert not _message_grants_command_approval(
        "Please don't proceed until the tests are reviewed."
    )
    assert not _message_grants_command_approval(
        "Do not run that yet; I need to review it first."
    )
    assert not _message_grants_command_approval(
        "Hold off - please do not execute that command."
    )
    assert not _message_grants_command_approval(
        "That batch looks good, but don't run it yet."
    )


def test_task_adaptation_removes_overlapping_artifact_declaration():
    source = """\
schema_version = "1.3"
artifacts = ["/logs/artifacts/model.patch"]
[task]
name = "old"
[metadata]
task_id = "demo"
[verifier]
network_mode = "no-network"
[[verifier.collect]]
command = "git diff --binary 0123456789abcdef HEAD > /logs/artifacts/model.patch"
[environment]
docker_image = "old-image"
"""
    adapted = adapt_task_toml(source, "demo", "deepswe-demo", "new-image")
    assert 'artifacts = ["/logs/artifacts/model.patch"]' not in adapted
    assert "git add -A && git diff --cached --binary" in adapted


def test_stop_outcome_taxonomy():
    assert _classify_stop_outcome("simulated_user_done_turn_4") == "user_accepted"
    assert _classify_stop_outcome(
        "simulated_user_done_turn_4",
        user_rejected=True,
    ) == "user_rejected"
    assert _classify_stop_outcome("agent_timeout") == "timeout"
    assert _classify_stop_outcome(
        "hard_max_turns_pending_followup",
        truncation={"reason": "turn_budget_exhausted"},
    ) == "hard_cap_pending_followup"
    assert _classify_stop_outcome("max_consecutive_noops_1") == "normal_completion"


def test_scripted_eight_plus_two_state_machine_has_no_dangling_hard_cap_user_step():
    steps = [{"source": "user", "turn": 0}]
    truncation = None
    for turn in range(1, 11):
        steps.append({"source": "agent", "turn": turn})
        truncation = _turn_budget_truncation(
            turn=turn,
            hard_max_turns=10,
            action="message",
            message_type="redirect",
            message=f"Follow up after turn {turn}",
            reason="scripted pending work",
        )
        if truncation is not None:
            break
        steps.append({"source": "user", "turn": turn})

    assert any(step == {"source": "user", "turn": 8} for step in steps)
    assert any(step == {"source": "user", "turn": 9} for step in steps)
    assert steps[-1] == {"source": "agent", "turn": 10}
    assert truncation["pending_message"] == "Follow up after turn 10"


def test_interaction_metrics_and_progress_exclude_truncated_scores(tmp_path):
    job = tmp_path / "job"
    trial = job / "trial"
    trial.mkdir(parents=True)
    result = {
        "agent_result": {
            "metadata": {
                "stop_reason": "hard_max_turns_pending_followup",
                "stop_outcome": "hard_cap_pending_followup",
                "grace_turns_used": 2,
                "truncated": True,
            }
        },
        "verifier_result": {
            "evaluation_eligible": False,
            "truncated": True,
            "trajectory_experience_score": None,
            "terminal_acceptance_score": None,
            "diagnostic_trajectory_experience_score": 0.6,
            "diagnostic_user_perceived_task_success_score": 2,
            "diagnostic_overall_satisfaction": {"score": 0},
            "diagnostic_terminal_acceptance": {"score": 0},
        },
    }
    (trial / "result.json").write_text(json.dumps(result))
    metrics = interaction_metrics(job)
    assert metrics["hard_cap_reached"] is True
    assert metrics["evaluation_eligible"] is False
    assert metrics["grace_turns_used"] == 2
    assert metrics["diagnostic_trajectory_experience_score"] == 0.6
    assert metrics["diagnostic_user_perceived_task_success_score"] == 2
    assert metrics["diagnostic_overall_satisfaction_score"] == 0

    summary_path = tmp_path / "summary.json"
    write_progress(
        summary_path,
        tmp_path / "plan.json",
        "simulator",
        1,
        [{"index": 1, "run_returncode": 0, **metrics}],
    )
    summary = json.loads(summary_path.read_text())
    assert summary["truncated_count"] == 1
    assert summary["hard_cap_count"] == 1
    assert summary["evaluation_eligible_count"] == 0
    assert summary["eligible_satisfaction_mean"] is None
    assert summary["stop_outcome_counts"] == {"hard_cap_pending_followup": 1}


def test_progress_compares_perceived_and_objective_task_success(tmp_path):
    rows = [
        {
            "index": 1,
            "run_returncode": 0,
            "objective_recorded": True,
            "objective_success": True,
            "evaluation_eligible": True,
            "user_perceived_task_success_score": 5,
            "overall_satisfaction_score": 5,
        },
        {
            "index": 2,
            "run_returncode": 0,
            "objective_recorded": True,
            "objective_success": False,
            "evaluation_eligible": True,
            "user_perceived_task_success_score": 4,
            "overall_satisfaction_score": 1,
        },
        {
            "index": 3,
            "run_returncode": 0,
            "objective_recorded": True,
            "objective_success": True,
            "evaluation_eligible": True,
            "user_perceived_task_success_score": 2,
            "overall_satisfaction_score": 5,
        },
        {
            "index": 4,
            "run_returncode": 0,
            "objective_recorded": True,
            "objective_success": False,
            "evaluation_eligible": True,
            "user_perceived_task_success_score": 1,
            "overall_satisfaction_score": 1,
        },
    ]
    summary_path = tmp_path / "summary.json"
    write_progress(
        summary_path,
        tmp_path / "plan.json",
        "simulator",
        len(rows),
        rows,
    )
    summary = json.loads(summary_path.read_text())
    assert summary["objective_task_success_pair_count"] == 4
    assert summary["eligible_user_perceived_task_success_mean_1to5"] == 3.0
    assert summary["eligible_user_perceived_task_success_normalized"] == 0.5
    assert summary["eligible_overall_satisfaction_mean_1to5"] == 3.0
    assert summary["eligible_overall_satisfaction_normalized"] == 0.5
    assert summary["task_success_mean_when_objective_pass"] == 3.5
    assert summary["task_success_mean_when_objective_fail"] == 2.5
    assert summary["objective_task_success_mean_signed_gap"] == 0.0
    assert summary["objective_task_success_mean_absolute_gap"] == 0.375


def test_truncated_verdict_is_excluded_but_keeps_diagnostics():
    eval_module = _load_eval_module()
    verdict = {
        "reward": 0.75,
        "trajectory_experience_score": 0.75,
        "user_perceived_task_success_score": 2,
        "user_perceived_task_success": {
            "score": 2,
            "reason": "not solved",
        },
        "overall_satisfaction_score": 0,
        "overall_satisfaction": {"score": 0, "reason": "not satisfied"},
        "terminal_acceptance_score": 1,
        "terminal_acceptance": {"score": 1, "reason": "accepted"},
        "summary": "complete",
    }
    result = eval_module.exclude_truncated_verdict(
        verdict,
        {"truncated": True},
    )
    assert result["evaluation_eligible"] is False
    assert result["reward"] is None
    assert result["trajectory_experience_score"] is None
    assert result["user_perceived_task_success_score"] is None
    assert result["overall_satisfaction_score"] is None
    assert result["terminal_acceptance_score"] is None
    assert result["diagnostic_trajectory_experience_score"] == 0.75
    assert result["diagnostic_user_perceived_task_success_score"] == 2
    assert result["diagnostic_overall_satisfaction"]["score"] == 0
    assert result["diagnostic_terminal_acceptance"]["score"] == 1


def test_truncated_independent_verdict_nulls_aggregate_scores():
    eval_module = _load_eval_module()
    verdict = {
        "reward": 0.75,
        "trajectory_experience_score": 0.8,
        "core_experience_score": 0.9,
        "triggered_persona_score": 0.7,
        "commitment_fulfillment_score": 1.0,
        "atomic_criteria_score": 1.0,
        "persona_preference_score": 4.0,
        "predicted_user_perceived_task_success_score": 4,
        "predicted_user_perceived_task_success": {
            "score": 4,
        },
        "predicted_overall_satisfaction_score": 4,
        "predicted_overall_satisfaction_normalized": 0.75,
    }
    result = eval_module.exclude_truncated_independent_verdict(
        verdict, {"truncated": True}
    )
    assert result["evaluation_eligible"] is False
    assert result["reward"] is None
    assert result["predicted_overall_satisfaction_score"] is None
    assert result["predicted_user_perceived_task_success_score"] is None
    assert result["persona_preference_score"] is None
    assert result["diagnostic_predicted_overall_satisfaction_score"] == 4
    assert result["diagnostic_predicted_user_perceived_task_success_score"] == 4
