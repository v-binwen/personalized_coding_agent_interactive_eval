import json
from pathlib import Path

from src.personas import ConflictRuleSet, PersonaGenerator


ROOT = Path(__file__).resolve().parents[2]
RULES = ROOT / "persona_data" / "conflict_rules" / "conflict_rules.json"


def test_conflict_rules_match_direct_contradiction():
    record = PersonaGenerator(seed=0).generate_one().to_dict()
    record["coding_specific"]["concrete"].update({
        "task_type_preference": "testing",
        "testing_preference": "skip-tests",
    })

    match = ConflictRuleSet.load(RULES).first_match(record)

    assert match is not None
    assert match.severity == "hard_reject"
    assert match.rule_id == "H013_testing_task_preference_but_skip_tests"


def test_missing_rule_field_does_not_match():
    payload = {
        "rule_set_version": "test",
        "hard_reject": [{
            "id": "missing",
            "description": "missing field",
            "when": {"path": "professional_background.role_family", "op": "eq", "value": "research"},
        }],
        "highly_unlikely_reject": [],
    }

    assert ConflictRuleSet(payload).first_match({}) is None


def test_rule_ids_are_unique():
    payload = json.loads(RULES.read_text())
    ids = [rule["id"] for section in ("hard_reject", "highly_unlikely_reject") for rule in payload[section]]

    assert len(ids) == len(set(ids))