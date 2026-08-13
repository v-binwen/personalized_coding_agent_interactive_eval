"""Persona generator.

Samples :class:`Persona` instances from the schema according to a configurable
distribution and writes a persona database to JSON.

The distribution is per-attribute and categorical: for each categorical
attribute you may supply relative weights over its candidate values. Attributes
without an explicit weight default to uniform sampling.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Union

from .persona import Persona
from .schema import DEFAULT_SCHEMA, SCHEMA_VERSION, AttributeSpec, PersonaSchema


@dataclass
class Distribution:
    """Per-attribute categorical sampling weights.

    ``weights[attribute_name]`` maps a candidate value to a non-negative relative
    weight. Values present in the schema but absent from the mapping receive a
    weight of 0; if the mapping is omitted entirely for an attribute, that
    attribute is sampled uniformly.
    """

    weights: Dict[str, Dict[str, float]] = field(default_factory=dict)

    def validate(self, schema: PersonaSchema) -> None:
        """Raise ``ValueError`` if any weight references an unknown attribute/value."""
        specs = schema.categorical_specs()
        for attr, value_weights in self.weights.items():
            if attr not in specs:
                raise ValueError(f"distribution references unknown attribute {attr!r}")
            allowed = set(specs[attr].values)
            for value in value_weights:
                if value not in allowed:
                    raise ValueError(
                        f"distribution for {attr!r} references unknown value {value!r}; "
                        f"allowed: {sorted(allowed)}"
                    )
            if value_weights and all(w == 0 for w in value_weights.values()):
                raise ValueError(f"distribution for {attr!r} has all-zero weights")
            if any(w < 0 for w in value_weights.values()):
                raise ValueError(f"distribution for {attr!r} has negative weights")


class PersonaGenerator:
    """Generate personas and persona databases from a schema + distribution."""

    def __init__(
        self,
        schema: PersonaSchema = DEFAULT_SCHEMA,
        distribution: Optional[Distribution] = None,
        seed: Optional[int] = None,
    ) -> None:
        self.schema = schema
        self.distribution = distribution or Distribution()
        self.distribution.validate(schema)
        self._rng = random.Random(seed)

    # ----- sampling helpers ------------------------------------------------
    def _sample_value(self, spec: AttributeSpec) -> str:
        value_weights = self.distribution.weights.get(spec.name)
        if value_weights:
            # Preserve schema value order; absent values get weight 0.
            weights = [value_weights.get(v, 0.0) for v in spec.values]
            return self._rng.choices(spec.values, weights=weights, k=1)[0]
        return self._rng.choice(spec.values)

    def _sample_group(self, group: Dict[str, AttributeSpec]) -> Dict[str, str]:
        return {name: self._sample_value(spec) for name, spec in group.items()}

    def _sample_basic_information(self, index: int) -> Dict[str, object]:
        pools = self.schema.basic_information_pools
        first = self._rng.choice(pools["first_names"])
        last = self._rng.choice(pools["last_names"])
        lo, hi = pools["age_range"]
        return {
            "id": f"persona-{index:05d}",
            "name": f"{first} {last}",
            "age": self._rng.randint(lo, hi),
            "sex": self._rng.choice(pools["sex"]),
            "education": self._rng.choice(pools["education"]),
            "occupation": self._rng.choice(pools["occupation"]),
            "region": self._rng.choice(pools["region"]),
        }

    # ----- public API ------------------------------------------------------
    def generate_one(self, index: int = 0) -> Persona:
        """Sample a single fully-instantiated persona."""
        return Persona(
            basic_information=self._sample_basic_information(index),
            professional_background=self._sample_group(self.schema.professional_background),
            preference=self._sample_group(self.schema.preference),
            coding_concrete=self._sample_group(self.schema.coding_concrete),
            coding_abstract=self._sample_group(self.schema.coding_abstract),
            scenario_specific={
                scen: self._sample_group(group)
                for scen, group in self.schema.scenario_specific.items()
            },
        )

    def generate_database(self, n: int) -> List[Persona]:
        """Sample ``n`` personas."""
        if n < 0:
            raise ValueError("n must be non-negative")
        return [self.generate_one(i) for i in range(n)]

    def save_database(
        self,
        personas: List[Persona],
        path: Union[str, Path],
        *,
        include_metadata: bool = True,
    ) -> Path:
        """Write personas to a JSON database and return the path.

        The database is an object with optional ``metadata`` and a ``personas``
        list, so consumers can read it back with :meth:`load_database`.
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload: Dict[str, object] = {}
        if include_metadata:
            payload["metadata"] = {
                "schema_version": SCHEMA_VERSION,
                "count": len(personas),
                "distribution": self.distribution.weights,
            }
        payload["personas"] = [p.to_dict() for p in personas]
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return path

    @staticmethod
    def load_database(path: Union[str, Path]) -> List[Persona]:
        """Read a persona database written by :meth:`save_database`."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        records = data["personas"] if isinstance(data, dict) else data
        return [Persona.from_dict(r) for r in records]
