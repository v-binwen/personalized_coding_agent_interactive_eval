import json
from collections import Counter

import pytest

from src.personas import DEFAULT_SCHEMA, SCHEMA_VERSION, Distribution, Persona, PersonaGenerator


def test_generate_one_covers_full_schema():
    persona = PersonaGenerator(seed=0).generate_one(index=3)

    assert set(persona.professional_background) == set(DEFAULT_SCHEMA.professional_background)
    assert set(persona.preference) == set(DEFAULT_SCHEMA.preference)
    assert set(persona.coding_concrete) == set(DEFAULT_SCHEMA.coding_concrete)
    assert set(persona.coding_abstract) == set(DEFAULT_SCHEMA.coding_abstract)
    assert set(persona.scenario_specific) == set(DEFAULT_SCHEMA.scenario_specific)

    # Every chosen value is a legal candidate from the schema.
    specs = DEFAULT_SCHEMA.categorical_specs()
    for group in (
        persona.professional_background,
        persona.preference,
        persona.coding_concrete,
        persona.coding_abstract,
    ):
        for name, value in group.items():
            assert value in specs[name].values
    for scen in persona.scenario_specific.values():
        for name, value in scen.items():
            assert value in specs[name].values

    bi = persona.basic_information
    assert bi["id"] == "persona-00003"
    assert 19 <= bi["age"] <= 65


def test_seed_is_deterministic():
    a = PersonaGenerator(seed=42).generate_database(5)
    b = PersonaGenerator(seed=42).generate_database(5)
    assert [p.to_dict() for p in a] == [p.to_dict() for p in b]


def test_unique_ids():
    personas = PersonaGenerator(seed=1).generate_database(20)
    ids = [p.id for p in personas]
    assert len(set(ids)) == len(ids)


def test_distribution_skews_sampling():
    dist = Distribution(weights={"trait": {"extroverted": 1.0, "introverted": 0.0}})
    personas = PersonaGenerator(distribution=dist, seed=7).generate_database(50)
    traits = Counter(p.preference["trait"] for p in personas)
    assert traits["introverted"] == 0
    assert traits["extroverted"] == 50


def test_distribution_validation_rejects_unknown_attribute():
    with pytest.raises(ValueError):
        PersonaGenerator(distribution=Distribution(weights={"nope": {"x": 1.0}}))


def test_distribution_validation_rejects_unknown_value():
    with pytest.raises(ValueError):
        PersonaGenerator(distribution=Distribution(weights={"trait": {"loud": 1.0}}))


def test_save_and_load_roundtrip(tmp_path):
    gen = PersonaGenerator(seed=0)
    personas = gen.generate_database(8)
    path = gen.save_database(personas, tmp_path / "db" / "personas.json")

    assert path.exists()
    raw = json.loads(path.read_text())
    assert raw["metadata"]["schema_version"] == SCHEMA_VERSION
    assert raw["metadata"]["count"] == 8
    assert len(raw["personas"]) == 8

    loaded = PersonaGenerator.load_database(path)
    assert [p.to_dict() for p in loaded] == [p.to_dict() for p in personas]


def test_persona_dict_roundtrip():
    persona = PersonaGenerator(seed=3).generate_one()
    assert Persona.from_dict(persona.to_dict()).to_dict() == persona.to_dict()


def test_v0_persona_without_professional_background_still_loads():
    persona = PersonaGenerator(seed=3).generate_one().to_dict()
    persona.pop("professional_background")

    loaded = Persona.from_dict(persona)

    assert loaded.professional_background == {}
