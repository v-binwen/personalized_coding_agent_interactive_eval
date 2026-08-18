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


def test_perceived_completion_is_a_fixed_core_rubric():
    eval_module = _load_eval_module()
    rubric = eval_module.build_persona_rubric(
        [],
        {},
        interaction_state={},
    )
    keys = [item["key"] for item in rubric]
    assert keys == [
        "task_alignment",
        "perceived_task_completion",
        "communication_fit",
        "visible_confidence",
        "interaction_efficiency",
    ]


def test_perceived_completion_is_promoted_from_judge_rating():
    eval_module = _load_eval_module()
    rubric = eval_module.build_persona_rubric([], {}, interaction_state={})
    ratings = {
        item["key"]: {
            "score": 1 if item["key"] == "perceived_task_completion" else 0,
            "reason": "test",
            "evidence_turns": [1],
        }
        for item in rubric
    }
    verdict = eval_module.parse_verdict(
        json.dumps(
            {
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
    assert verdict["perceived_task_completion_score"] == 1
    assert verdict["overall_satisfaction_score"] == 0
    assert verdict["overall_satisfaction"]["reason"] == "interaction was frustrating"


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
            "diagnostic_perceived_task_completion_score": 0,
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
    assert metrics["diagnostic_perceived_task_completion_score"] == 0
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


def test_progress_compares_perceived_and_objective_completion(tmp_path):
    rows = [
        {
            "index": 1,
            "run_returncode": 0,
            "objective_recorded": True,
            "objective_success": True,
            "evaluation_eligible": True,
            "perceived_task_completion_score": 1,
            "overall_satisfaction_score": 1,
        },
        {
            "index": 2,
            "run_returncode": 0,
            "objective_recorded": True,
            "objective_success": False,
            "evaluation_eligible": True,
            "perceived_task_completion_score": 1,
            "overall_satisfaction_score": 0,
        },
        {
            "index": 3,
            "run_returncode": 0,
            "objective_recorded": True,
            "objective_success": True,
            "evaluation_eligible": True,
            "perceived_task_completion_score": 0,
            "overall_satisfaction_score": 1,
        },
        {
            "index": 4,
            "run_returncode": 0,
            "objective_recorded": True,
            "objective_success": False,
            "evaluation_eligible": True,
            "perceived_task_completion_score": 0,
            "overall_satisfaction_score": 0,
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
    assert summary["objective_perception_pair_count"] == 4
    assert summary["perceived_task_completion_rate"] == 0.5
    assert summary["eligible_overall_satisfaction_rate"] == 0.5
    assert summary["objective_perception_agreement_rate"] == 0.5
    assert summary["objective_perception_matrix"] == {
        "perceived_complete_objective_pass": 1,
        "perceived_complete_objective_fail": 1,
        "perceived_incomplete_objective_pass": 1,
        "perceived_incomplete_objective_fail": 1,
    }


def test_truncated_verdict_is_excluded_but_keeps_diagnostics():
    eval_module = _load_eval_module()
    verdict = {
        "reward": 0.75,
        "trajectory_experience_score": 0.75,
        "perceived_task_completion_score": 0,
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
    assert result["perceived_task_completion_score"] is None
    assert result["overall_satisfaction_score"] is None
    assert result["terminal_acceptance_score"] is None
    assert result["diagnostic_trajectory_experience_score"] == 0.75
    assert result["diagnostic_perceived_task_completion_score"] == 0
    assert result["diagnostic_overall_satisfaction"]["score"] == 0
    assert result["diagnostic_terminal_acceptance"]["score"] == 1
