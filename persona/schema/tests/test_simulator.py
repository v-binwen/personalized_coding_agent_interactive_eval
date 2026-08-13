import pytest

from src.personas import PersonaGenerator, UserSimulator


def make_persona():
    return PersonaGenerator(seed=0).generate_one()


class FakeLLM:
    """Records the calls it receives and returns scripted replies."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        content = self.replies.pop(0)
        return {"choices": [{"message": {"role": "assistant", "content": content}}]}


def test_system_prompt_includes_persona_and_omits_scenarios_by_default():
    persona = make_persona()
    sim = UserSimulator(persona=persona, completion_fn=FakeLLM(["hi"]))
    prompt = sim.system_prompt

    assert persona.basic_information["name"] in prompt
    # General persona: scenario-specific blocks are omitted.
    assert "scenario preferences" not in prompt
    # Coding preferences are present.
    assert "prompt_verbosity" in prompt
    assert "role_family" in prompt


def test_terminal_scenario_includes_only_terminal_attributes():
    persona = make_persona()
    sim = UserSimulator(persona=persona, scenario="terminal", completion_fn=FakeLLM(["x"]))
    prompt = sim.system_prompt
    assert "command_confirmation" in prompt
    assert "edit_application_mode" not in prompt  # vscode attr excluded


def test_unknown_scenario_raises():
    sim = UserSimulator(persona=make_persona(), scenario="emacs", completion_fn=FakeLLM([]))
    with pytest.raises(ValueError):
        _ = sim.system_prompt


def test_step_builds_history_and_passes_system_prompt():
    fake = FakeLLM(["Please add a retry to fetch()."])
    sim = UserSimulator(persona=make_persona(), model="gpt-4o", completion_fn=fake)

    reply = sim.step(observation=None)  # opening user prompt
    assert reply == "Please add a retry to fetch()."

    sent = fake.calls[0]["messages"]
    assert sent[0]["role"] == "system"
    assert sent[0]["content"] == sim.system_prompt
    # First turn has no agent observation, only the produced assistant message in history.
    assert sim.history[-1] == {"role": "assistant", "content": reply}


def test_multi_turn_loop_records_observations():
    fake = FakeLLM(["opening prompt", "looks good, ship it [DONE]"])
    sim = UserSimulator(persona=make_persona(), completion_fn=fake)

    sim.step(None)
    assert not sim.is_done

    sim.step("Here is the diff, I added the retry.")
    assert sim.is_done

    roles = [m["role"] for m in sim.history]
    assert roles == ["assistant", "user", "assistant"]


def test_task_appended_to_prompt():
    sim = UserSimulator(
        persona=make_persona(), task="fix the flaky test", completion_fn=FakeLLM(["ok"])
    )
    assert "fix the flaky test" in sim.system_prompt
    assert "[DONE]" in sim.system_prompt


def test_summary_strategy_uses_summary_verbatim():
    persona = make_persona()
    persona.summary = "You are Dana, a pragmatic engineer who keeps prompts short."
    sim = UserSimulator(
        persona=persona, persona_strategy="summary", completion_fn=FakeLLM(["ok"])
    )
    prompt = sim.system_prompt
    assert prompt == persona.summary
    # Structured attribute names are not rendered in summary mode.
    assert "prompt_verbosity" not in prompt


def test_summary_strategy_still_appends_task():
    persona = make_persona()
    persona.summary = "You are Dana."
    sim = UserSimulator(
        persona=persona,
        persona_strategy="summary",
        task="add retry logic",
        completion_fn=FakeLLM(["ok"]),
    )
    assert sim.system_prompt.startswith("You are Dana.")
    assert "add retry logic" in sim.system_prompt


def test_summary_strategy_requires_a_summary():
    sim = UserSimulator(
        persona=make_persona(), persona_strategy="summary", completion_fn=FakeLLM([])
    )
    with pytest.raises(ValueError):
        _ = sim.system_prompt


def test_auto_strategy_prefers_summary_else_structured():
    structured = make_persona()
    sim_struct = UserSimulator(
        persona=structured, persona_strategy="auto", completion_fn=FakeLLM(["ok"])
    )
    assert "prompt_verbosity" in sim_struct.system_prompt  # fell back to structured

    summarized = make_persona()
    summarized.summary = "You are Dana."
    sim_summary = UserSimulator(
        persona=summarized, persona_strategy="auto", completion_fn=FakeLLM(["ok"])
    )
    assert sim_summary.system_prompt == "You are Dana."


def test_summary_round_trips_through_dict():
    from src.personas import Persona

    persona = make_persona()
    persona.summary = "You are Dana."
    assert Persona.from_dict(persona.to_dict()).summary == "You are Dana."


def test_reset_clears_history_only():
    sim = UserSimulator(persona=make_persona(), completion_fn=FakeLLM(["a", "b"]))
    sim.step(None)
    assert sim.history
    sim.reset()
    assert sim.history == []
