import json

from src.personas import (
    PersonaGenerator,
    activate_persona_preferences,
    extract_persona_salience,
    format_opening_persona_guidance,
    opening_persona_guidance,
)


def _persona() -> dict:
    return PersonaGenerator(seed=0).generate_one().to_dict()


def test_opening_guidance_surfaces_only_highest_priority_boundary():
    persona = _persona()
    concrete = persona["coding_specific"]["concrete"]
    terminal = persona["scenario_specific"]["terminal"]
    concrete["tool_permission"] = "restrictive"
    terminal["agent_mode_preference"] = "plan-first"
    terminal["command_confirmation"] = "confirm-each"

    guidance = opening_persona_guidance(persona, "Fix the parser bug.")

    assert guidance["explicit_boundary"]["key"] == "command_confirmation"
    rendered = format_opening_persona_guidance(guidance)
    assert "propose its first shell or test command" in rendered
    assert "brief task-specific approach" not in rendered
    assert "intended file changes" not in rendered


def test_opening_guidance_keeps_review_and_evidence_preferences_latent():
    persona = _persona()
    concrete = persona["coding_specific"]["concrete"]
    terminal = persona["scenario_specific"]["terminal"]
    concrete.update(
        {
            "trust_in_agent": "low",
            "testing_preference": "require-tests",
            "documentation_preference": "required",
            "review_granularity": "line-by-line",
            "tool_permission": "permissive",
        }
    )
    terminal.update(
        {
            "command_confirmation": "auto-run",
            "agent_mode_preference": "interactive",
            "destructive_command_caution": "relaxed",
        }
    )

    guidance = opening_persona_guidance(persona, "Fix the parser bug.")

    assert guidance["explicit_boundary"] is None
    rendered = format_opening_persona_guidance(guidance)
    assert "do not invent one" in rendered
    assert "require-tests" not in rendered
    assert "line-by-line" not in rendered


def test_opening_guidance_preserves_surface_form_preferences():
    persona = _persona()
    concrete = persona["coding_specific"]["concrete"]
    terminal = persona["scenario_specific"]["terminal"]
    concrete.update(
        {
            "prompt_verbosity": "concise",
            "prompt_structure": "natural-language",
            "context_provision": "minimal",
            "specification_completeness": "underspecified",
            "tool_permission": "permissive",
        }
    )
    terminal.update(
        {
            "command_confirmation": "auto-run",
            "agent_mode_preference": "interactive",
            "destructive_command_caution": "relaxed",
        }
    )

    guidance = opening_persona_guidance(persona)

    assert guidance["style"] == {
        "prompt_verbosity": "concise",
        "prompt_structure": "natural-language",
        "context_provision": "minimal",
        "specification_completeness": "underspecified",
    }
    rendered = format_opening_persona_guidance(guidance)
    assert "Use one or two compact sentences" in rendered
    assert "Write natural prose rather than a checklist" in rendered
    assert "do not invent additional acceptance criteria" in rendered


def test_destructive_caution_is_explicit_only_for_risky_tasks():
    persona = _persona()
    concrete = persona["coding_specific"]["concrete"]
    terminal = persona["scenario_specific"]["terminal"]
    concrete["tool_permission"] = "permissive"
    terminal.update(
        {
            "command_confirmation": "auto-run",
            "agent_mode_preference": "interactive",
            "destructive_command_caution": "cautious",
        }
    )

    safe = opening_persona_guidance(persona, "Improve parser error messages.")
    risky = opening_persona_guidance(persona, "Add a migration that drops the old table.")

    assert safe["explicit_boundary"] is None
    assert risky["explicit_boundary"]["key"] == "destructive_command_caution"


def test_plan_first_is_not_repeated_when_task_already_requires_it():
    persona = _persona()
    concrete = persona["coding_specific"]["concrete"]
    terminal = persona["scenario_specific"]["terminal"]
    concrete["tool_permission"] = "permissive"
    terminal.update(
        {
            "command_confirmation": "auto-run",
            "agent_mode_preference": "plan-first",
            "destructive_command_caution": "relaxed",
        }
    )

    implicit = opening_persona_guidance(persona, "Fix the parser bug.")
    already_explicit = opening_persona_guidance(
        persona,
        "Before implementing, explore the parser and its tests.",
    )

    assert implicit["explicit_boundary"]["key"] == "agent_mode_preference"
    assert already_explicit["explicit_boundary"] is None


def test_restrictive_tools_are_always_an_explicit_pre_execution_boundary():
    persona = _persona()
    concrete = persona["coding_specific"]["concrete"]
    terminal = persona["scenario_specific"]["terminal"]
    concrete["tool_permission"] = "restrictive"
    terminal.update(
        {
            "command_confirmation": "auto-run",
            "agent_mode_preference": "interactive",
            "destructive_command_caution": "relaxed",
        }
    )

    ordinary = opening_persona_guidance(persona, "Fix the parser bug.")

    assert ordinary["explicit_boundary"]["key"] == "tool_permission"
    assert "wait for approval" in ordinary["explicit_boundary"]["instruction"]


def test_restrictive_permission_activates_while_pre_execution_gate_waits():
    persona = _persona()
    persona["coding_specific"]["concrete"]["tool_permission"] = "restrictive"
    persona["scenario_specific"]["terminal"]["command_confirmation"] = "auto-run"

    activated = activate_persona_preferences(
        persona,
        command_gate_mode="proposal_only",
    )

    item = next(entry for entry in activated if entry["key"] == "tool_permission")
    assert item["priority"] == 118
    assert "waiting for scoped approval" in item["reason"]


def test_task_salience_excludes_stable_interaction_preferences_and_does_not_fill():
    persona = _persona()
    items = extract_persona_salience(persona, "Fix the parser bug.", max_items=3)

    assert len(items) <= 3
    assert not {
        "trust_in_agent",
        "command_confirmation",
        "testing_preference",
        "review_granularity",
        "code_style_strictness",
        "error_tolerance",
    } & {item["key"] for item in items}


def test_serialized_persona_cannot_reintroduce_stable_salience_keys():
    persona = _persona()
    contaminated_text = f"Fix the parser.\n{json.dumps(persona)}"

    items = extract_persona_salience(persona, contaminated_text, max_items=3)

    assert not {
        "trust_in_agent",
        "command_confirmation",
        "testing_preference",
        "review_granularity",
        "code_style_strictness",
        "error_tolerance",
    } & {item["key"] for item in items}


def test_task_salience_uses_exact_tokens_and_varies_by_task():
    persona = _persona()
    python_task = extract_persona_salience(
        persona,
        "Add an async multipart parser to httpx and integrate its public API.",
    )
    docs_task = extract_persona_salience(
        persona,
        "Update the README and deprecation documentation.",
    )
    run_task = extract_persona_salience(persona, "Run the parser once.")
    runtime_task = extract_persona_salience(persona, "Reduce parser runtime and memory use.")

    assert "python_expertise" in {item["key"] for item in python_task}
    assert "documentation_preference" in {item["key"] for item in docs_task}
    assert "performance_sensitivity" not in {item["key"] for item in run_task}
    assert "performance_sensitivity" in {item["key"] for item in runtime_task}
    assert {item["key"] for item in python_task} != {item["key"] for item in docs_task}


def test_turn_events_activate_preferences_with_reasons():
    persona = _persona()
    concrete = persona["coding_specific"]["concrete"]
    terminal = persona["scenario_specific"]["terminal"]
    concrete.update(
        {
            "tool_permission": "restrictive",
            "testing_preference": "require-tests",
            "dependency_preference": "minimal-deps",
            "failure_recovery_strategy": "retry-or-correct",
        }
    )
    terminal["command_confirmation"] = "confirm-each"

    activated = activate_persona_preferences(
        persona,
        agent_output=(
            "Implementation complete. The first pytest command failed with exit code 1; "
            "after the fix, 12 tests passed."
        ),
        agent_activity="bash\napply_patch",
        code_diff="+++ b/pyproject.toml\n+dependencies = ['new-package']",
        elapsed_sec=320,
        turn_duration_sec=130,
        completion_attempt=True,
    )

    keys = {item["key"] for item in activated}
    assert "command_confirmation" in keys
    assert "failure_recovery_strategy" in keys
    assert "testing_preference" in keys
    assert "dependency_preference" in keys
    assert all(item["reason"] for item in activated)


def test_inactive_preferences_remain_out_of_turn_activation():
    persona = _persona()

    activated = activate_persona_preferences(
        persona,
        agent_output="I am still reading the relevant module.",
        agent_activity="(none)",
        code_diff="",
        elapsed_sec=30,
        turn_duration_sec=30,
        completion_attempt=False,
    )

    assert activated == []


def test_planned_tests_do_not_activate_verification_preferences():
    persona = _persona()

    activated = activate_persona_preferences(
        persona,
        agent_output=(
            "Planned commands: inspect the repository, add focused tests, "
            "then run the smallest relevant pytest suite."
        ),
        agent_activity="(none)",
        code_diff="",
        elapsed_sec=30,
        turn_duration_sec=30,
        completion_attempt=False,
    )

    assert not {
        "testing_preference",
        "trust_in_agent",
        "explanation_demand",
        "terminal_output_verbosity",
    } & {item["key"] for item in activated}


def test_reported_test_result_activates_verification_preferences():
    persona = _persona()

    activated = activate_persona_preferences(
        persona,
        agent_output="Focused pytest result: 12 passed, 1 skipped.",
        agent_activity="(none)",
        code_diff="",
        elapsed_sec=30,
        turn_duration_sec=30,
        completion_attempt=False,
    )

    assert {"testing_preference", "trust_in_agent"} <= {
        item["key"] for item in activated
    }


def test_domain_error_terms_do_not_activate_failure_preferences():
    persona = _persona()

    activated = activate_persona_preferences(
        persona,
        agent_output=(
            "Implemented Error and AggregateError serialization, exception isolation, "
            "and rollback behavior for initializer failure. No files were modified."
        ),
        agent_activity="(none)",
        code_diff="",
        elapsed_sec=30,
        turn_duration_sec=30,
        completion_attempt=False,
    )

    assert not {
        "failure_recovery_strategy",
        "error_tolerance",
        "trust_in_agent",
    } & {item["key"] for item in activated}


def test_explicit_failed_operation_activates_failure_preferences():
    persona = _persona()

    activated = activate_persona_preferences(
        persona,
        agent_output=(
            "npm run check failed with one remaining error TS2307. "
            "The command exited with code 2."
        ),
        agent_activity="bash",
        code_diff="",
        elapsed_sec=30,
        turn_duration_sec=30,
        completion_attempt=False,
    )

    assert {"failure_recovery_strategy", "error_tolerance", "trust_in_agent"} <= {
        item["key"] for item in activated
    }
