from __future__ import annotations

import csv
from dataclasses import replace
from pathlib import Path

from .algorithms import GeneticAlgorithmConfig, solve_genetic, solve_nearest_neighbor
from .objective import ObjectiveWeights
from .scenario_io import load_scenario


def run_experiment_directory(
    scenario_directory: str | Path,
    output_csv: str | Path,
    repetitions: int = 5,
    base_config: GeneticAlgorithmConfig | None = None,
    weights: ObjectiveWeights | None = None,
) -> None:
    if repetitions < 1:
        raise ValueError("Liczba powtórzeń musi być dodatnia.")
    base_config = base_config or GeneticAlgorithmConfig()
    weights = weights or ObjectiveWeights()
    rows: list[dict[str, object]] = []

    for scenario_path in sorted(Path(scenario_directory).glob("*.json")):
        scenario = load_scenario(scenario_path)
        nn = solve_nearest_neighbor(scenario, weights)
        rows.append(_row(scenario.name, 0, nn))
        for repetition in range(repetitions):
            config = replace(base_config, seed=base_config.seed + repetition)
            ga = solve_genetic(scenario, config, weights).solution
            rows.append(_row(scenario.name, repetition + 1, ga))

    output = Path(output_csv)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()) if rows else [])
        if rows:
            writer.writeheader()
            writer.writerows(rows)


def _row(scenario_name: str, repetition: int, solution) -> dict[str, object]:
    return {
        "scenario": scenario_name,
        "algorithm": solution.algorithm,
        "repetition": repetition,
        "feasible": solution.feasible,
        "objective": solution.objective_value,
        "distance_km": solution.total_distance_km,
        "empty_distance_km": solution.empty_distance_km,
        "makespan_min": solution.makespan_min,
        "unassigned": len(solution.unassigned_delivery_ids),
    }
