from __future__ import annotations

import csv
import json
import os
from dataclasses import asdict, dataclass, replace
from math import isfinite
from pathlib import Path
from time import perf_counter
from typing import Iterable, Mapping

from .algorithms import GeneticAlgorithmConfig, solve_genetic, solve_nearest_neighbor
from .configuration import ExperimentProtocol
from .integrity import validated_scenario_paths
from .objective import ObjectiveConfig, ObjectiveMetric
from .progress import ProgressCallback, ProgressTracker
from .reproducibility import comparable_snapshot, create_snapshot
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
    "fitness_evaluation_requests",
    "unique_chromosomes_evaluated",
    "early_stopped",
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
    limit_reached: bool = False


def _durable_flush(handle) -> None:
    handle.flush()
    os.fsync(handle.fileno())


def _stable_instance_seed(name: str) -> int:
    value = 0
    for character in name.encode("utf-8"):
        value = (value * 131 + character) % 1_000_000
    return value


def _completed_rows(
    output_csv: Path,
) -> tuple[set[tuple[str, str, str, int]], list[float]]:
    if not output_csv.exists():
        return set(), []
    with output_csv.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != RESULT_FIELDS:
            raise ValueError(
                "Istniejący plik wyników ma inny schemat. Wybierz nowy katalog "
                "albo świadomie usuń stary plik."
            )
        completed: set[tuple[str, str, str, int]] = set()
        runtimes: list[float] = []
        for line_number, row in enumerate(reader, start=2):
            try:
                key = (
                    row["scenario"],
                    row["objective_metric"],
                    row["algorithm"],
                    int(row["repetition"]),
                )
                runtime = float(row["runtime_sec"])
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError(
                    f"{output_csv}: niepoprawny wiersz {line_number}: {error}"
                ) from error
            if key in completed:
                raise ValueError(
                    f"{output_csv}: zduplikowany klucz w wierszu {line_number}: "
                    f"{key}"
                )
            if not isfinite(runtime) or runtime < 0:
                raise ValueError(
                    f"{output_csv}: niepoprawny runtime_sec w wierszu "
                    f"{line_number}: {runtime!r}"
                )
            completed.add(key)
            runtimes.append(runtime)
        return completed, runtimes


def _objective_dict(objective: ObjectiveConfig) -> dict[str, object]:
    return {
        "metric": objective.normalized_metric.value,
        "unassigned_delivery_penalty": objective.unassigned_delivery_penalty,
        "constraint_violation_penalty": objective.constraint_violation_penalty,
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
    fitness_evaluation_requests: int,
    unique_chromosomes_evaluated: int,
    early_stopped: bool,
    ga_config: GeneticAlgorithmConfig | None,
    objective: ObjectiveConfig,
) -> dict[str, object]:
    metadata = scenario.metadata
    relative_path = scenario_path.resolve().relative_to(
        scenario_root.resolve()
    ).as_posix()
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
        "fitness_evaluation_requests": fitness_evaluation_requests,
        "unique_chromosomes_evaluated": unique_chromosomes_evaluated,
        "early_stopped": early_stopped,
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


def run_benchmark(
    scenario_directory: str | Path,
    output_directory: str | Path,
    protocol: ExperimentProtocol,
    base_config: GeneticAlgorithmConfig | None = None,
    base_objective: ObjectiveConfig | None = None,
    configs_by_objective: Mapping[str, GeneticAlgorithmConfig] | None = None,
    *,
    split: str = "test",
    repetitions: int | None = None,
    objectives: Iterable[str] | None = None,
    resume: bool = True,
    scenario_names: Iterable[str] | None = None,
    progress_callback: ProgressCallback | None = None,
    max_new_rows: int | None = None,
    selected_config_path: str | Path | None = None,
) -> BenchmarkRunSummary:
    protocol.validate()
    if split not in {"tuning", "test"}:
        raise ValueError("split musi mieć wartość 'tuning' albo 'test'.")
    base_config = base_config or GeneticAlgorithmConfig()
    base_config.validate()
    base_objective = base_objective or ObjectiveConfig()
    base_objective.validate()
    repetitions = protocol.ga_repetitions if repetitions is None else repetitions
    if repetitions < 1:
        raise ValueError("Liczba powtórzeń GA musi być dodatnia.")
    if max_new_rows is not None and max_new_rows < 1:
        raise ValueError("max_new_rows musi być dodatnie.")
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
    validation, scenario_paths = validated_scenario_paths(
        scenario_root, protocol, split
    )
    if scenario_names is not None:
        requested = set(scenario_names)
        scenario_paths = [
            path for path in scenario_paths if path.stem in requested
        ]
        found = {path.stem for path in scenario_paths}
        if found != requested:
            raise ValueError(
                "Nie znaleziono żądanych scenariuszy: "
                + ", ".join(sorted(requested - found))
            )
    if not scenario_paths:
        raise ValueError("Nie znaleziono scenariuszy pasujących do uruchomienia.")

    output_root = Path(output_directory)
    output_root.mkdir(parents=True, exist_ok=True)
    output_csv = output_root / "raw_results.csv"
    snapshot_path = output_root / "run_snapshot.json"
    if output_csv.exists() and not resume:
        raise FileExistsError(
            "Plik raw_results.csv już istnieje. Użyj resume albo nowego katalogu."
        )

    snapshot_configuration = {
        "protocol": protocol.to_dict(),
        "split": split,
        "scenario_names": [path.stem for path in scenario_paths],
        "objectives": list(objective_values),
        "objective_by_metric": {
            metric: _objective_dict(replace(base_objective, metric=metric))
            for metric in objective_values
        },
        "genetic_algorithm_by_objective": {
            metric: asdict(config)
            for metric, config in sorted(selected_configs.items())
        },
        "repetitions": repetitions,
    }
    snapshot = create_snapshot(
        configuration=snapshot_configuration,
        report=validation,
        scenario_paths=scenario_paths,
    )
    if snapshot_path.exists() and resume:
        try:
            previous = json.loads(snapshot_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(
                f"{snapshot_path}: niepoprawny run_snapshot.json; "
                "wznowienie jest zabronione."
            ) from error
        if not isinstance(previous, dict):
            raise ValueError(
                f"{snapshot_path}: run_snapshot.json musi zawierać obiekt."
            )
        if comparable_snapshot(previous) != comparable_snapshot(snapshot):
            raise ValueError(
                "Snapshot danych, konfiguracji lub środowiska uległ zmianie; "
                "wznowienie mogłoby zmieszać różne eksperymenty."
            )
    elif output_csv.exists() and resume:
        raise ValueError(
            "Istnieje raw_results.csv bez run_snapshot.json; wznowienie jest "
            "zabronione."
        )
    else:
        with snapshot_path.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(snapshot, handle, ensure_ascii=False, indent=2)
            handle.write("\n")

    was_existing_run = output_csv.exists()
    if (
        resume
        and output_csv.exists()
        and split == "test"
        and selected_config_path is not None
    ):
        from .benchmark_validation import validate_benchmark_results

        partial = validate_benchmark_results(
            output_root,
            scenario_root,
            protocol,
            selected_configs,
            base_objective,
            selected_config_path=selected_config_path,
            require_complete=False,
            write_report=False,
        )
        completed, previous_runtimes = (
            partial.completed_keys,
            partial.runtimes,
        )
    elif resume:
        completed, previous_runtimes = _completed_rows(output_csv)
    else:
        completed, previous_runtimes = set(), []
    existing_rows = len(completed)
    needs_header = not output_csv.exists()
    new_rows = 0
    expected_rows = len(scenario_paths) * len(objective_values) * (1 + repetitions)
    progress = ProgressTracker(
        operation="benchmark",
        expected_rows=expected_rows,
        existing_rows=existing_rows,
        is_resume=was_existing_run,
        callback=progress_callback,
        previous_runtimes=previous_runtimes,
    )
    progress.start()

    with output_csv.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=RESULT_FIELDS, lineterminator="\n"
        )
        if needs_header:
            writer.writeheader()
            _durable_flush(handle)

        stop_requested = False
        for scenario_path in scenario_paths:
            if stop_requested:
                break
            scenario = load_scenario(scenario_path)
            raw_instance_seed = scenario.metadata.get("instance_seed")
            instance_seed = (
                int(raw_instance_seed)
                if raw_instance_seed not in {None, ""}
                else _stable_instance_seed(scenario.name)
            )
            for metric in objective_values:
                if stop_requested:
                    break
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
                            fitness_evaluation_requests=0,
                            unique_chromosomes_evaluated=0,
                            early_stopped=False,
                            ga_config=None,
                            objective=objective,
                        )
                    )
                    _durable_flush(handle)
                    completed.add(nn_key)
                    new_rows += 1
                    progress.complete(
                        runtime_sec=runtime,
                        context={
                            "scenariusz": scenario.name,
                            "cel": metric,
                            "algorytm": "NN",
                            "powtórzenie": 0,
                        },
                    )
                    if max_new_rows is not None and new_rows >= max_new_rows:
                        stop_requested = True
                        break

                for repetition in range(1, repetitions + 1):
                    if stop_requested:
                        break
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
                            fitness_evaluation_requests=(
                                result.fitness_evaluation_requests
                            ),
                            unique_chromosomes_evaluated=(
                                result.unique_chromosomes_evaluated
                            ),
                            early_stopped=result.early_stopped,
                            ga_config=config,
                            objective=objective,
                        )
                    )
                    _durable_flush(handle)
                    completed.add(ga_key)
                    new_rows += 1
                    progress.complete(
                        runtime_sec=runtime,
                        context={
                            "scenariusz": scenario.name,
                            "cel": metric,
                            "algorytm": "GA",
                            "powtórzenie": repetition,
                        },
                    )
                    if max_new_rows is not None and new_rows >= max_new_rows:
                        stop_requested = True
                        break

    if (
        split == "test"
        and selected_config_path is not None
        and len(completed) == expected_rows
    ):
        from .benchmark_validation import validate_benchmark_results

        validate_benchmark_results(
            output_root,
            scenario_root,
            protocol,
            selected_configs,
            base_objective,
            selected_config_path=selected_config_path,
            require_complete=True,
        )

    return BenchmarkRunSummary(
        output_csv=output_csv,
        snapshot_json=snapshot_path,
        scenario_count=len(scenario_paths),
        expected_rows=expected_rows,
        existing_rows=existing_rows,
        new_rows=new_rows,
        limit_reached=(
            max_new_rows is not None
            and new_rows >= max_new_rows
            and len(completed) < expected_rows
        ),
    )
