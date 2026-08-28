from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

import numpy as np

from .configuration import ExperimentProtocol
from .geometry import euclidean_distance
from .models import Delivery, Drone, Scenario
from .scenario_io import save_scenario


@dataclass(frozen=True, slots=True)
class InstanceSpec:
    split: str
    size: int
    spatial_distribution: str
    constraint_profile: str
    replica: int
    seed: int

    @property
    def name(self) -> str:
        return (
            f"{self.split}_n{self.size}_{self.spatial_distribution}_"
            f"{self.constraint_profile}_r{self.replica:02d}"
        )


def iter_instance_specs(
    protocol: ExperimentProtocol, split: str
) -> Iterator[InstanceSpec]:
    if split not in {"tuning", "test"}:
        raise ValueError("split musi mieć wartość 'tuning' albo 'test'.")
    replicas = protocol.tuning_replicas if split == "tuning" else protocol.test_replicas
    base = protocol.split_seed_bases[split]
    for size_index, size in enumerate(protocol.sizes):
        for distribution_index, distribution in enumerate(
            protocol.spatial_distributions
        ):
            for profile_index, profile in enumerate(protocol.constraint_profiles):
                for replica in range(1, replicas + 1):
                    seed = (
                        base
                        + size_index * 1000
                        + distribution_index * 100
                        + profile_index * 10
                        + replica
                    )
                    yield InstanceSpec(
                        split=split,
                        size=size,
                        spatial_distribution=distribution,
                        constraint_profile=profile,
                        replica=replica,
                        seed=seed,
                    )


def _sample_range(
    rng: np.random.Generator, bounds: list[float] | tuple[float, float]
) -> float:
    low, high = (float(bounds[0]), float(bounds[1]))
    return float(rng.uniform(low, high))


def _delivery_points(
    rng: np.random.Generator,
    size: int,
    distribution: str,
    half_width: float,
    cluster_count: int,
    cluster_std_fraction: float,
) -> np.ndarray:
    if distribution == "uniform":
        return rng.uniform(-half_width, half_width, size=(size, 2))
    if distribution != "clustered":
        raise ValueError(f"Nieznany rozkład przestrzenny: {distribution}")
    centers = rng.uniform(
        -0.65 * half_width,
        0.65 * half_width,
        size=(cluster_count, 2),
    )
    assignments = rng.integers(0, cluster_count, size=size)
    points = centers[assignments] + rng.normal(
        0.0,
        half_width * cluster_std_fraction,
        size=(size, 2),
    )
    return np.clip(points, -half_width, half_width)


def generate_scenario(
    protocol: ExperimentProtocol,
    spec: InstanceSpec,
) -> Scenario:
    protocol.validate()
    rng = np.random.default_rng(spec.seed)
    generator = protocol.generator
    profile = generator["drone_profiles"][spec.constraint_profile]
    fleet_size = int(
        generator["fleet_size_by_delivery_count"][str(spec.size)]
    )

    drones = tuple(
        Drone(
            id=f"D{index + 1}",
            speed_kmh=round(_sample_range(rng, profile["speed_kmh"]), 6),
            max_range_km=round(_sample_range(rng, profile["max_range_km"]), 6),
            max_payload_kg=round(
                _sample_range(rng, profile["max_payload_kg"]), 6
            ),
            max_deliveries=int(
                rng.integers(
                    int(profile["max_deliveries"][0]),
                    int(profile["max_deliveries"][1]) + 1,
                )
            ),
            available_from_min=round(
                _sample_range(rng, profile["available_from_min"]), 6
            ),
            turnaround_time_min=round(
                _sample_range(rng, profile["turnaround_time_min"]), 6
            ),
        )
        for index in range(fleet_size)
    )

    half_width = float(
        generator["map_half_width_km"][spec.constraint_profile]
    )
    points = _delivery_points(
        rng,
        spec.size,
        spec.spatial_distribution,
        half_width,
        int(generator["cluster_count"]),
        float(generator["cluster_std_fraction"]),
    )
    delivery_profile = generator["delivery"][spec.constraint_profile]
    deliveries = tuple(
        Delivery(
            id=f"C{index + 1:03d}",
            x=round(float(point[0]), 6),
            y=round(float(point[1]), 6),
            demand_kg=round(
                _sample_range(rng, delivery_profile["demand_kg"]), 6
            ),
            service_time_min=round(
                _sample_range(rng, delivery_profile["service_time_min"]), 6
            ),
            priority=1,
        )
        for index, point in enumerate(points)
    )

    max_range = max(drone.max_range_km for drone in drones)
    max_payload = max(drone.max_payload_kg for drone in drones)
    unreachable = [
        delivery.id
        for delivery in deliveries
        if 2.0 * euclidean_distance((0.0, 0.0), (delivery.x, delivery.y))
        > max_range + 1e-9
        or delivery.demand_kg > max_payload + 1e-9
    ]
    if unreachable:
        raise ValueError(
            "Generator utworzył dostawy niewykonalne indywidualnie: "
            + ", ".join(unreachable)
        )

    return Scenario(
        name=spec.name,
        depot_x=0.0,
        depot_y=0.0,
        deliveries=deliveries,
        drones=drones,
        metadata={
            "protocol_version": protocol.protocol_version,
            "generator_version": protocol.generator_version,
            "split": spec.split,
            "size": spec.size,
            "spatial_distribution": spec.spatial_distribution,
            "constraint_profile": spec.constraint_profile,
            "replica": spec.replica,
            "instance_seed": spec.seed,
            "priority_used": False,
        },
    )


def generate_benchmark(
    protocol: ExperimentProtocol,
    output_root: str | Path,
    *,
    overwrite: bool = False,
) -> dict[str, Any]:
    root = Path(output_root)
    planned = [
        (spec, root / spec.split / f"{spec.name}.json")
        for split in ("tuning", "test")
        for spec in iter_instance_specs(protocol, split)
    ]
    existing = [path for _, path in planned if path.exists()]
    if existing and not overwrite:
        raise FileExistsError(
            "Pliki benchmarku już istnieją. Użyj --overwrite, aby odtworzyć "
            "dokładnie te same, deterministyczne instancje."
        )

    entries: list[dict[str, Any]] = []
    for spec, path in planned:
        scenario = generate_scenario(protocol, spec)
        save_scenario(scenario, path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        entries.append(
            {
                "scenario": scenario.name,
                "relative_path": path.relative_to(root).as_posix(),
                **scenario.metadata,
                "sha256": digest,
            }
        )

    manifest = {
        "protocol_version": protocol.protocol_version,
        "generator_version": protocol.generator_version,
        "counts": {
            "tuning": protocol.instance_count("tuning"),
            "test": protocol.instance_count("test"),
            "total": len(entries),
        },
        "instances": entries,
    }
    root.mkdir(parents=True, exist_ok=True)
    with (root / "manifest.json").open(
        "w", encoding="utf-8", newline="\n"
    ) as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return manifest
