from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .algorithms import GeneticAlgorithmConfig
from .objective import ObjectiveConfig, ObjectiveMetric


@dataclass(frozen=True, slots=True)
class ApplicationConfig:
    objective: ObjectiveConfig
    genetic_algorithm: GeneticAlgorithmConfig

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["objective"]["metric"] = self.objective.normalized_metric.value
        return data


@dataclass(frozen=True, slots=True)
class ExperimentProtocol:
    protocol_version: str
    sizes: tuple[int, ...]
    spatial_distributions: tuple[str, ...]
    constraint_profiles: tuple[str, ...]
    test_replicas: int
    tuning_replicas: int
    split_seed_bases: dict[str, int]
    objectives: tuple[str, ...]
    ga_repetitions: int
    ga_seed_base: int
    generator_version: str
    generator: dict[str, Any] = field(default_factory=dict)
    tuning_repetitions: int = 5
    tuning_grid: tuple[dict[str, Any], ...] = ()

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ExperimentProtocol":
        protocol = cls(
            protocol_version=str(data["protocol_version"]),
            sizes=tuple(int(value) for value in data["sizes"]),
            spatial_distributions=tuple(data["spatial_distributions"]),
            constraint_profiles=tuple(data["constraint_profiles"]),
            test_replicas=int(data["test_replicas"]),
            tuning_replicas=int(data["tuning_replicas"]),
            split_seed_bases={
                str(key): int(value)
                for key, value in data["split_seed_bases"].items()
            },
            objectives=tuple(data["objectives"]),
            ga_repetitions=int(data["ga_repetitions"]),
            ga_seed_base=int(data["ga_seed_base"]),
            generator_version=str(data["generator_version"]),
            generator=dict(data["generator"]),
            tuning_repetitions=int(data.get("tuning_repetitions", 5)),
            tuning_grid=tuple(dict(item) for item in data.get("tuning_grid", ())),
        )
        protocol.validate()
        return protocol

    def validate(self) -> None:
        if not self.protocol_version or not self.generator_version:
            raise ValueError("Wersje protokołu i generatora nie mogą być puste.")
        if not self.sizes or any(size < 1 for size in self.sizes):
            raise ValueError("Rozmiary instancji muszą być dodatnie.")
        if set(self.spatial_distributions) != {"uniform", "clustered"}:
            raise ValueError("Protokół musi zawierać rozkłady uniform i clustered.")
        if set(self.constraint_profiles) != {"normal", "tight"}:
            raise ValueError("Protokół musi zawierać profile normal i tight.")
        if self.test_replicas < 1 or self.tuning_replicas < 1:
            raise ValueError("Każdy split musi zawierać co najmniej jedną replikę.")
        if self.ga_repetitions < 1 or self.tuning_repetitions < 1:
            raise ValueError("Liczba uruchomień GA musi być dodatnia.")
        if set(self.split_seed_bases) != {"tuning", "test"}:
            raise ValueError("Wymagane są rozłączne bazy seedów tuning i test.")
        if self.split_seed_bases["tuning"] == self.split_seed_bases["test"]:
            raise ValueError("Zbiory tuning i test muszą używać różnych seedów.")
        normalized = {ObjectiveMetric(value).value for value in self.objectives}
        if normalized != {metric.value for metric in ObjectiveMetric}:
            raise ValueError("Protokół musi obejmować total_distance i makespan.")

        required_generator_keys = {
            "map_half_width_km",
            "cluster_count",
            "cluster_std_fraction",
            "delivery",
            "fleet_size_by_delivery_count",
            "drone_profiles",
        }
        missing = required_generator_keys - set(self.generator)
        if missing:
            raise ValueError(
                "Brak pól generatora: " + ", ".join(sorted(missing))
            )
        for profile in self.constraint_profiles:
            if profile not in self.generator["map_half_width_km"]:
                raise ValueError(f"Brak szerokości mapy dla profilu {profile}.")
            if profile not in self.generator["drone_profiles"]:
                raise ValueError(f"Brak parametrów dronów dla profilu {profile}.")
        missing_sizes = set(self.sizes) - {
            int(key) for key in self.generator["fleet_size_by_delivery_count"]
        }
        if missing_sizes:
            raise ValueError(
                "Brak liczebności floty dla rozmiarów: "
                + ", ".join(str(value) for value in sorted(missing_sizes))
            )

    def to_dict(self) -> dict[str, Any]:
        return json.loads(json.dumps(asdict(self), ensure_ascii=False))

    def instance_count(self, split: str) -> int:
        replicas = self.test_replicas if split == "test" else self.tuning_replicas
        return (
            len(self.sizes)
            * len(self.spatial_distributions)
            * len(self.constraint_profiles)
            * replicas
        )


def _load_json(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Główny element konfiguracji musi być obiektem JSON.")
    return data


def load_application_config(path: str | Path) -> ApplicationConfig:
    data = _load_json(path)
    objective = ObjectiveConfig(**data["objective"])
    genetic = GeneticAlgorithmConfig(**data["genetic_algorithm"])
    objective.validate()
    genetic.validate()
    return ApplicationConfig(objective=objective, genetic_algorithm=genetic)


def load_experiment_protocol(path: str | Path) -> ExperimentProtocol:
    return ExperimentProtocol.from_dict(_load_json(path))
