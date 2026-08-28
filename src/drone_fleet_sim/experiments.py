from __future__ import annotations

import csv
import json
import platform
import subprocess
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from time import perf_counter
from typing import Iterable, Mapping

import numpy as np

from .algorithms import GeneticAlgorithmConfig, solve_genetic, solve_nearest_neighbor
from .configuration import ExperimentProtocol
from .objective import ObjectiveConfig, ObjectiveMetric
from .scenario_io import load_scenario


RESULT_FIELDS = (
    "scenario",
    "scenario_path",
    "split",
    "size",
    "spatial_distribution",
    "constraint_profile",
    "replica",
    "instance_seed",
    "algorithm",
    "objective_metric",
    "repetition",
    "algorithm_seed",
    "runtime_sec",
    "feasible",
    "objective_value",
    "distance_km",
    "empty_distance_km",
    "makespan_min",
    "total_duration_min",
    "trip_count",
    "unassigned",
    "generations_executed",
    "ga_population_size",
    "ga_generations",
    "ga_crossover_rate",
    "ga_mutation_rate",
    "ga_tournament_size",
    "ga_elite_size",
    "ga_stagnation_generations",
    "ga_initialization",
    "objective_unassigned_penalty",
    "objective_constraint_penalty",
    "algorithm_config_json",
)


@dataclass(frozen=True, slots=True)
class BenchmarkRunSummary:
    output_csv: Path
    snapshot_json: Path
    scenario_count: int
    expected_rows: int
    existing_rows: int
    new_rows: int


def _git_sha() -> str | None:
    project_root = Path(__file__).resolve().parents[2]
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=project_root,
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None


def _package_version() -> str:
    try:
        return version("drone-fleet-sim")
    except PackageNotFoundError:
        return "uninstalled"


def _scenario_paths(directory: Path, split: str | None) -> list[Path]:
    paths: list[Path] = []
    for path in sorted(directory.rglob("*.json")):
        if path.name == "manifest.json":
            continue
        scenario = load_scenario(path)
        scenario_split = str(scenario.metadata.get("split", ""))
        if split is None or scenario_split == split:
            paths.append(path)
    return paths


def _stable_instance_seed(name: str) -> int:
    value = 0
    for character in name.encode("utf-8"):
        value = (value * 131 + character) % 1_000_000
    return value


def _completed_keys(output_csv: Path) -> set[tuple[str, str, str, int]]:
    if not output_csv.exists():
        return set()
    with output_csv.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != RESULT_FIELDS:
            raise ValueError(
                "Istniejący plik wyników ma inny schemat. Wybierz nowy katalog "
                "albo usuń świadomie stary plik."
            )
        return {
            (
                row["scenario"],
                row["objective_metric"],
                row["algorithm"],
                int(row["repetition"]),
            )
            for row in reader
        }


def _solution_row(
    *,
    scenario,
    scenario_path: Path,
    scenario_root: Path,
    repetition: int,
    algorithm_seed: int | None,
    runtime_sec: float,
    solution,
    generations_executed: int,
    ga_config: GeneticAlgorithmConfig | None,
    objective: ObjectiveConfig,
) -> dict[str, object]:
    metadata = scenario.metadata
    relative_path = scenario_path.relative_to(scenario_root).as_posix()
    config_dict = asdict(ga_config) if ga_config is not None else {}
    return {
        "scenario": scenario.name,
        "scenario_path": relative_path,
        "split": metadata.get("split", ""),
        "size": metadata.get("size", len(scenario.deliveries)),
        "spatial_distribution": metadata.get("spatial_distribution", ""),
        "constraint_profile": metadata.get("constraint_profile", ""),
        "replica": metadata.get("replica", ""),
        "instance_seed": metadata.get("instance_seed", ""),
        "algorithm": solution.algorithm,
        "objective_metric": solution.objective_metric,
        "repetition": repetition,
        "algorithm_seed": "" if algorithm_seed is None else algorithm_seed,
        "runtime_sec": f"{runtime_sec:.9f}",
        "feasible": solution.feasible,
        "objective_value": f"{solution.objective_value:.12g}",
        "distance_km": f"{solution.total_distance_km:.12g}",
        "empty_distance_km": f"{solution.empty_distance_km:.12g}",
        "makespan_min": f"{solution.makespan_min:.12g}",
        "total_duration_min": f"{solution.total_duration_min:.12g}",
        "trip_count": solution.trip_count,
        "unassigned": len(solution.unassigned_delivery_ids),
        "generations_executed": generations_executed,
        "ga_population_size": "" if ga_config is None else ga_config.population_size,
        "ga_generations": "" if ga_config is None else ga_config.generations,
        "ga_crossover_rate": "" if ga_config is None else ga_config.crossover_rate,
        "ga_mutation_rate": "" if ga_config is None else ga_config.mutation_rate,
        "ga_tournament_size": "" if ga_config is None else ga_config.tournament_size,
        "ga_elite_size": "" if ga_config is None else ga_config.elite_size,
        "ga_stagnation_generations": (
            "" if ga_config is None else ga_config.stagnation_generations
        ),
        "ga_initialization": "" if ga_config is None else ga_config.initialization,
        "objective_unassigned_penalty": objective.unassigned_delivery_penalty,
        "objective_constraint_penalty": objective.constraint_violation_penalty,
        "algorithm_config_json": json.dumps(
            config_dict, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ),
    }


def _snapshot_configuration(
    *,
    protocol: ExperimentProtocol,
    configs_by_objective: Mapping[str, GeneticAlgorithmConfig],
    objectives: tuple[str, ...],
    repetitions: int,
    split: str | None,
) -> dict[str, object]:
    run_configuration = {
        "protocol": protocol.to_dict(),
        "genetic_algorithm_by_objective": {
            metric: asdict(config)
            for metric, config in sorted(configs_by_objective.items())
        },
        "objectives": list(objectives),
        "repetitions": repetitions,
        "split": split,
    }
    return {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "run_configuration": run_configuration,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "numpy": np.__version__,
            "package": _package_version(),
            "git_sha": _git_sha(),
        },
    }


def run_benchmark(
    scenario_directory: str | Path,
    output_directory: str | Path,
    protocol: ExperimentProtocol,
    base_config: GeneticAlgorithmConfig | None = None,
    base_objective: ObjectiveConfig | None = None,
    configs_by_objective: Mapping[str, GeneticAlgorithmConfig] | None = None,
    *,
    split: str | None = "test",
    repetitions: int | None = None,
    objectives: Iterable[str] | None = None,
    resume: bool = True,
) -> BenchmarkRunSummary:
    protocol.validate()
    base_config = base_config or GeneticAlgorithmConfig()
    base_config.validate()
    base_objective = base_objective or ObjectiveConfig()
    base_objective.validate()
    repetitions = protocol.ga_repetitions if repetitions is None else repetitions
    if repetitions < 1:
        raise ValueError("Liczba powtórzeń GA musi być dodatnia.")
    objective_values = tuple(objectives or protocol.objectives)
    for value in objective_values:
        ObjectiveMetric(value)
    selected_configs = {
        metric: (configs_by_objective or {}).get(metric, base_config)
        for metric in objective_values
    }
    for config in selected_configs.values():
        config.validate()

    scenario_root = Path(scenario_directory)
    scenario_paths = _scenario_paths(scenario_root, split)
    if not scenario_paths:
        raise ValueError("Nie znaleziono scenariuszy pasujących do wybranego splitu.")

    output_root = Path(output_directory)
    output_root.mkdir(parents=True, exist_ok=True)
    output_csv = output_root / "raw_results.csv"
    snapshot_path = output_root / "run_snapshot.json"
    snapshot = _snapshot_configuration(
        protocol=protocol,
        configs_by_objective=selected_configs,
        objectives=objective_values,
        repetitions=repetitions,
        split=split,
    )
    if snapshot_path.exists() and resume:
        previous = json.loads(snapshot_path.read_text(encoding="utf-8"))
        if previous.get("run_configuration") != snapshot["run_configuration"]:
            raise ValueError(
                "Konfiguracja nie zgadza się z istniejącym snapshotem; wznowienie "
                "mogłoby zmieszać różne eksperymenty."
            )
    else:
        with snapshot_path.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(snapshot, handle, ensure_ascii=False, indent=2)
            handle.write("\n")

    completed = _completed_keys(output_csv) if resume else set()
    if output_csv.exists() and not resume:
        raise FileExistsError(
            "Plik raw_results.csv już istnieje. Użyj resume albo nowego katalogu."
        )
    existing_rows = len(completed)
    needs_header = not output_csv.exists()
    new_rows = 0

    with output_csv.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=RESULT_FIELDS, lineterminator="\n"
        )
        if needs_header:
            writer.writeheader()
            handle.flush()

        for scenario_path in scenario_paths:
            scenario = load_scenario(scenario_path)
            raw_instance_seed = scenario.metadata.get("instance_seed")
            instance_seed = (
                int(raw_instance_seed)
                if raw_instance_seed not in {None, ""}
                else _stable_instance_seed(scenario.name)
            )
            for metric in objective_values:
                objective = replace(base_objective, metric=metric)
                metric_config = selected_configs[metric]
                nn_key = (scenario.name, metric, "nearest_neighbor", 0)
                if nn_key not in completed:
                    started = perf_counter()
                    nn = solve_nearest_neighbor(scenario, objective)
                    runtime = perf_counter() - started
                    writer.writerow(
                        _solution_row(
                            scenario=scenario,
                            scenario_path=scenario_path,
                            scenario_root=scenario_root,
                            repetition=0,
                            algorithm_seed=None,
                            runtime_sec=runtime,
                            solution=nn,
                            generations_executed=0,
                            ga_config=None,
                            objective=objective,
                        )
                    )
                    handle.flush()
                    completed.add(nn_key)
                    new_rows += 1

                for repetition in range(1, repetitions + 1):
                    ga_key = (scenario.name, metric, "genetic_algorithm", repetition)
                    if ga_key in completed:
                        continue
                    algorithm_seed = (
                        protocol.ga_seed_base + instance_seed * 100 + repetition
                    )
                    config = replace(metric_config, seed=algorithm_seed)
                    started = perf_counter()
                    result = solve_genetic(scenario, config, objective)
                    runtime = perf_counter() - started
                    writer.writerow(
                        _solution_row(
                            scenario=scenario,
                            scenario_path=scenario_path,
                            scenario_root=scenario_root,
                            repetition=repetition,
                            algorithm_seed=algorithm_seed,
                            runtime_sec=runtime,
                            solution=result.solution,
                            generations_executed=result.generations_executed,
                            ga_config=config,
                            objective=objective,
                        )
                    )
                    handle.flush()
                    completed.add(ga_key)
                    new_rows += 1

    expected_rows = len(scenario_paths) * len(objective_values) * (1 + repetitions)
    return BenchmarkRunSummary(
        output_csv=output_csv,
        snapshot_json=snapshot_path,
        scenario_count=len(scenario_paths),
        expected_rows=expected_rows,
        existing_rows=existing_rows,
        new_rows=new_rows,
    )
