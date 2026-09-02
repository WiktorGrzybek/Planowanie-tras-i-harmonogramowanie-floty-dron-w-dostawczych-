from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass, replace
from math import isfinite
from pathlib import Path
from typing import Any, Mapping

from .algorithms import GeneticAlgorithmConfig
from .configuration import ExperimentProtocol
from .integrity import sha256_file, validated_scenario_paths
from .objective import ObjectiveConfig
from .reproducibility import (
    comparable_snapshot,
    create_snapshot,
    git_commit_exists,
)
from .scenario_io import load_scenario


class ResultValidationError(ValueError):
    """Surowe wyniki benchmarku są niespójne lub niekompletne."""


@dataclass(frozen=True, slots=True)
class ResultValidation:
    expected_rows: int
    actual_rows: int
    completed_keys: set[tuple[str, str, str, int]]
    runtimes: list[float]
    report_path: Path | None
    report: dict[str, Any] | None
    source_commit_exists: bool | None = None


def _objective_dict(objective: ObjectiveConfig) -> dict[str, object]:
    return {
        "metric": objective.normalized_metric.value,
        "unassigned_delivery_penalty": objective.unassigned_delivery_penalty,
        "constraint_violation_penalty": objective.constraint_violation_penalty,
    }


def _as_int(row: dict[str, str], field: str, path: Path, line: int) -> int:
    try:
        return int(row[field])
    except (KeyError, TypeError, ValueError) as error:
        raise ResultValidationError(
            f"{path}: wiersz {line}, pole {field}: wymagana liczba całkowita."
        ) from error


def _as_float(row: dict[str, str], field: str, path: Path, line: int) -> float:
    try:
        value = float(row[field])
    except (KeyError, TypeError, ValueError) as error:
        raise ResultValidationError(
            f"{path}: wiersz {line}, pole {field}: wymagana liczba."
        ) from error
    if not isfinite(value) or value < 0:
        raise ResultValidationError(
            f"{path}: wiersz {line}, pole {field}: wartość musi być "
            "skończona i nieujemna."
        )
    return value


def _boolean(row: dict[str, str], field: str, path: Path, line: int) -> bool:
    value = row.get(field, "").lower()
    if value not in {"true", "false"}:
        raise ResultValidationError(
            f"{path}: wiersz {line}, pole {field}: oczekiwano true/false."
        )
    return value == "true"


def _as_nonnegative_int(
    row: dict[str, str], field: str, path: Path, line: int
) -> int:
    value = _as_int(row, field, path, line)
    if value < 0:
        raise ResultValidationError(
            f"{path}: wiersz {line}, pole {field}: wartość musi być nieujemna."
        )
    return value


def _validate_historical_snapshot(
    snapshot: dict[str, Any],
    snapshot_path: Path,
    *,
    expected_configuration: dict[str, Any],
    manifest_sha256: str,
    scenario_paths: list[Path],
    scenario_root: Path,
) -> bool | None:
    configuration = snapshot.get("configuration")
    data = snapshot.get("data")
    environment = snapshot.get("environment")
    if not all(
        isinstance(value, dict)
        for value in (configuration, data, environment)
    ):
        raise ResultValidationError(f"{snapshot_path}: niepełny snapshot.")
    if configuration != expected_configuration:
        raise ResultValidationError(
            f"{snapshot_path}: konfiguracja historyczna nie zgadza się "
            "z protokołem i zamrożonym GA."
        )
    expected_hashes = {
        path.relative_to(scenario_root).as_posix(): sha256_file(path)
        for path in scenario_paths
    }
    if data.get("manifest_sha256") != manifest_sha256:
        raise ResultValidationError(
            f"{snapshot_path}: niezgodny hash manifestu."
        )
    if data.get("scenario_sha256") != dict(sorted(expected_hashes.items())):
        raise ResultValidationError(
            f"{snapshot_path}: niezgodne hashe scenariuszy testowych."
        )
    source_sha = environment.get("git_sha")
    if not isinstance(source_sha, str) or not source_sha:
        raise ResultValidationError(f"{snapshot_path}: brak source Git SHA.")
    if environment.get("git_tracked_dirty") is not False:
        raise ResultValidationError(
            f"{snapshot_path}: source_git_tracked_dirty musi być false."
        )
    commit_exists = git_commit_exists(source_sha)
    if commit_exists is False:
        raise ResultValidationError(
            f"{snapshot_path}: commit źródłowy {source_sha} nie istnieje."
        )
    return commit_exists


def validate_benchmark_results(
    output_directory: str | Path,
    scenario_directory: str | Path,
    protocol: ExperimentProtocol,
    configs_by_objective: Mapping[str, GeneticAlgorithmConfig],
    base_objective: ObjectiveConfig,
    *,
    selected_config_path: str | Path | None,
    require_complete: bool,
    write_report: bool = True,
    historical: bool = False,
) -> ResultValidation:
    from .experiments import RESULT_FIELDS

    output_root = Path(output_directory)
    csv_path = output_root / "raw_results.csv"
    snapshot_path = output_root / "run_snapshot.json"
    validation, scenario_paths = validated_scenario_paths(
        scenario_directory, protocol, "test"
    )
    scenarios = {path.stem: load_scenario(path) for path in scenario_paths}
    expected_rows = len(scenarios) * len(protocol.objectives) * (
        1 + protocol.ga_repetitions
    )
    if set(configs_by_objective) != set(protocol.objectives):
        raise ResultValidationError("Brak zamrożonej konfiguracji dla obu celów.")
    if selected_config_path is None:
        raise ResultValidationError("Brak ścieżki selected_ga_config.json.")
    selected_path = Path(selected_config_path)
    try:
        selected_data = json.loads(selected_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ResultValidationError(
            f"{selected_path}: niepoprawny selected_ga_config.json."
        ) from error
    expected_selected = {
        metric: asdict(config)
        for metric, config in sorted(configs_by_objective.items())
    }
    if selected_data != expected_selected:
        raise ResultValidationError(
            f"{selected_path}: konfiguracje nie zgadzają się z benchmarkiem."
        )
    if not csv_path.is_file() or not snapshot_path.is_file():
        raise ResultValidationError("Brak raw_results.csv lub run_snapshot.json.")
    try:
        snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ResultValidationError(
            f"{snapshot_path}: niepoprawny JSON snapshotu."
        ) from error
    expected_configuration = {
        "protocol": protocol.to_dict(),
        "split": "test",
        "scenario_names": [path.stem for path in scenario_paths],
        "objectives": list(protocol.objectives),
        "objective_by_metric": {
            metric: _objective_dict(replace(base_objective, metric=metric))
            for metric in protocol.objectives
        },
        "genetic_algorithm_by_objective": {
            metric: asdict(config)
            for metric, config in sorted(configs_by_objective.items())
        },
        "repetitions": protocol.ga_repetitions,
    }
    source_commit_exists = None
    if historical:
        source_commit_exists = _validate_historical_snapshot(
            snapshot,
            snapshot_path,
            expected_configuration=expected_configuration,
            manifest_sha256=validation.manifest_sha256,
            scenario_paths=scenario_paths,
            scenario_root=validation.root,
        )
    else:
        expected_snapshot = create_snapshot(
            configuration=expected_configuration,
            report=validation,
            scenario_paths=scenario_paths,
        )
        if comparable_snapshot(snapshot) != comparable_snapshot(expected_snapshot):
            raise ResultValidationError(
                "run_snapshot.json nie zgadza się z protokołem, danymi, "
                "konfiguracją, commitem albo środowiskiem."
            )
        if snapshot.get("environment", {}).get("git_tracked_dirty") is not False:
            raise ResultValidationError(
                "Finalny benchmark wymaga source_git_tracked_dirty=false."
            )
    hashes = snapshot.get("data", {}).get("scenario_sha256", {})
    if len(hashes) != len(scenarios) or any(
        not str(path).startswith("test/") for path in hashes
    ):
        raise ResultValidationError("Snapshot nie zawiera pełnego splitu test.")

    completed: set[tuple[str, str, str, int]] = set()
    runtimes: list[float] = []
    nn_rows = 0
    ga_rows = 0
    seeds_by_group: dict[tuple[str, str], set[int]] = {}
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != RESULT_FIELDS:
            raise ResultValidationError(f"{csv_path}: niepoprawny schemat CSV.")
        for line, row in enumerate(reader, start=2):
            scenario_name = row.get("scenario", "")
            objective = row.get("objective_metric", "")
            algorithm = row.get("algorithm", "")
            repetition = _as_int(row, "repetition", csv_path, line)
            if scenario_name not in scenarios or objective not in protocol.objectives:
                raise ResultValidationError(
                    f"{csv_path}: wiersz {line}: obcy scenariusz lub cel."
                )
            scenario = scenarios[scenario_name]
            relative = next(
                path.relative_to(validation.root).as_posix()
                for path in scenario_paths
                if path.stem == scenario_name
            )
            metadata = scenario.metadata
            expected_metadata = {
                "scenario_path": relative,
                "split": "test",
                "size": str(metadata["size"]),
                "spatial_distribution": str(metadata["spatial_distribution"]),
                "constraint_profile": str(metadata["constraint_profile"]),
                "replica": str(metadata["replica"]),
                "instance_seed": str(metadata["instance_seed"]),
            }
            for field, expected in expected_metadata.items():
                if row.get(field) != expected:
                    raise ResultValidationError(
                        f"{csv_path}: wiersz {line}, pole {field}: "
                        f"oczekiwano {expected!r}."
                    )
            key = (scenario_name, objective, algorithm, repetition)
            if key in completed:
                raise ResultValidationError(
                    f"{csv_path}: zduplikowany klucz w wierszu {line}: {key}."
                )
            completed.add(key)
            runtime = _as_float(row, "runtime_sec", csv_path, line)
            runtimes.append(runtime)
            values = {
                field: _as_float(row, field, csv_path, line)
                for field in (
                    "objective_value",
                    "distance_km",
                    "empty_distance_km",
                    "makespan_min",
                    "total_duration_min",
                )
            }
            feasible = _boolean(row, "feasible", csv_path, line)
            early = _boolean(row, "early_stopped", csv_path, line)
            unassigned = _as_nonnegative_int(row, "unassigned", csv_path, line)
            _as_nonnegative_int(row, "trip_count", csv_path, line)
            if feasible and unassigned != 0:
                raise ResultValidationError(
                    f"{csv_path}: wiersz {line}: feasible=true wymaga unassigned=0."
                )
            target = (
                values["distance_km"]
                if objective == "total_distance"
                else values["makespan_min"]
            )
            if abs(values["objective_value"] - target) > 1e-8:
                raise ResultValidationError(
                    f"{csv_path}: wiersz {line}: objective_value nie zgadza się z celem."
                )
            expected_objective = replace(base_objective, metric=objective)
            unassigned_penalty = _as_float(
                row, "objective_unassigned_penalty", csv_path, line
            )
            constraint_penalty = _as_float(
                row, "objective_constraint_penalty", csv_path, line
            )
            if (
                unassigned_penalty
                != expected_objective.unassigned_delivery_penalty
                or constraint_penalty
                != expected_objective.constraint_violation_penalty
            ):
                raise ResultValidationError(
                    f"{csv_path}: wiersz {line}: niezgodne kary funkcji celu."
                )

            if algorithm == "nearest_neighbor":
                nn_rows += 1
                if repetition != 0 or row.get("algorithm_seed") not in {"", None}:
                    raise ResultValidationError(
                        f"{csv_path}: wiersz {line}: NN wymaga repetition=0 i pustego seeda."
                    )
                empty_fields = (
                    "ga_population_size", "ga_generations", "ga_crossover_rate",
                    "ga_mutation_rate", "ga_tournament_size", "ga_elite_size",
                    "ga_stagnation_generations", "ga_initialization",
                )
                if row.get("algorithm_config_json") != "{}" or any(
                    row.get(field) not in {"", None} for field in empty_fields
                ):
                    raise ResultValidationError(
                        f"{csv_path}: wiersz {line}: NN ma niedozwoloną konfigurację GA."
                    )
                if any(
                    _as_nonnegative_int(row, field, csv_path, line) != 0
                    for field in (
                        "generations_executed",
                        "fitness_evaluation_requests",
                        "unique_chromosomes_evaluated",
                    )
                ) or early:
                    raise ResultValidationError(
                        f"{csv_path}: wiersz {line}: niepoprawne liczniki NN."
                    )
            elif algorithm == "genetic_algorithm":
                ga_rows += 1
                if not 1 <= repetition <= protocol.ga_repetitions:
                    raise ResultValidationError(
                        f"{csv_path}: wiersz {line}: błędne powtórzenie GA."
                    )
                instance_seed = int(metadata["instance_seed"])
                expected_seed = (
                    protocol.ga_seed_base + instance_seed * 100 + repetition
                )
                seed = _as_int(row, "algorithm_seed", csv_path, line)
                group_seeds = seeds_by_group.setdefault(
                    (scenario_name, objective), set()
                )
                if seed in group_seeds:
                    raise ResultValidationError(
                        f"{csv_path}: wiersz {line}: zduplikowany seed."
                    )
                if seed != expected_seed:
                    raise ResultValidationError(
                        f"{csv_path}: wiersz {line}: błędny algorithm_seed."
                    )
                group_seeds.add(seed)
                config = replace(configs_by_objective[objective], seed=seed)
                expected_json = json.dumps(
                    asdict(config), sort_keys=True, separators=(",", ":")
                )
                try:
                    actual_json = json.dumps(
                        json.loads(row["algorithm_config_json"]),
                        sort_keys=True,
                        separators=(",", ":"),
                    )
                except (KeyError, TypeError, json.JSONDecodeError) as error:
                    raise ResultValidationError(
                        f"{csv_path}: wiersz {line}: błędny algorithm_config_json."
                    ) from error
                if actual_json != expected_json:
                    raise ResultValidationError(
                        f"{csv_path}: wiersz {line}: niewłaściwa konfiguracja GA."
                    )
                explicit = {
                    "ga_population_size": config.population_size,
                    "ga_generations": config.generations,
                    "ga_crossover_rate": config.crossover_rate,
                    "ga_mutation_rate": config.mutation_rate,
                    "ga_tournament_size": config.tournament_size,
                    "ga_elite_size": config.elite_size,
                    "ga_stagnation_generations": config.stagnation_generations,
                    "ga_initialization": config.initialization,
                }
                if any(str(row.get(field)) != str(value) for field, value in explicit.items()):
                    raise ResultValidationError(
                        f"{csv_path}: wiersz {line}: jawne kolumny GA nie zgadzają się z JSON."
                    )
                generations = _as_nonnegative_int(
                    row, "generations_executed", csv_path, line
                )
                requests = _as_nonnegative_int(
                    row, "fitness_evaluation_requests", csv_path, line
                )
                unique = _as_nonnegative_int(
                    row, "unique_chromosomes_evaluated", csv_path, line
                )
                if (
                    not 1 <= generations <= config.generations
                    or requests != config.population_size * generations
                    or not 0 <= unique <= requests
                    or early != (generations < config.generations)
                ):
                    raise ResultValidationError(
                        f"{csv_path}: wiersz {line}: niespójne liczniki GA."
                    )
            else:
                raise ResultValidationError(
                    f"{csv_path}: wiersz {line}: nieznany algorytm {algorithm!r}."
                )

    actual_rows = len(completed)
    if actual_rows > expected_rows:
        raise ResultValidationError(
            f"Benchmark ma zbyt wiele wierszy: {actual_rows}/{expected_rows}."
        )
    if require_complete:
        if actual_rows != expected_rows:
            raise ResultValidationError(
                f"Benchmark niekompletny: {actual_rows}/{expected_rows}."
            )
        if nn_rows != len(scenarios) * len(protocol.objectives):
            raise ResultValidationError("Niepoprawna liczba wierszy NN.")
        if ga_rows != len(scenarios) * len(protocol.objectives) * protocol.ga_repetitions:
            raise ResultValidationError("Niepoprawna liczba wierszy GA.")

    report_path = None
    report = None
    if require_complete:
        report = {
            "status": "complete",
            "expected_rows": expected_rows,
            "actual_rows": actual_rows,
            "scenarios": len(scenarios),
            "objectives": len(protocol.objectives),
            "nn_rows": nn_rows,
            "ga_rows": ga_rows,
            "ga_repetitions": protocol.ga_repetitions,
            "manifest_sha256": validation.manifest_sha256,
            "raw_results_sha256": sha256_file(csv_path),
            "run_snapshot_sha256": sha256_file(snapshot_path),
            "selected_ga_config_sha256": sha256_file(selected_path),
            "source_git_sha": snapshot["environment"]["git_sha"],
            "source_git_tracked_dirty": snapshot["environment"]["git_tracked_dirty"],
        }
        report_path = output_root / "benchmark_validation.json"
        if report_path.is_file():
            try:
                stored_report = json.loads(report_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as error:
                raise ResultValidationError(
                    f"{report_path}: niepoprawny raport walidacji."
                ) from error
            if stored_report != report:
                raise ResultValidationError(
                    f"{report_path}: zapisane hashe lub liczebności są niezgodne."
                )
        elif write_report:
            with report_path.open("w", encoding="utf-8", newline="\n") as handle:
                json.dump(report, handle, ensure_ascii=False, indent=2, sort_keys=True)
                handle.write("\n")
        else:
            raise ResultValidationError(
                f"{report_path}: brak raportu kompletnego benchmarku."
            )
    return ResultValidation(
        expected_rows,
        actual_rows,
        completed,
        runtimes,
        report_path,
        report,
        source_commit_exists,
    )


def require_complete_validation_for_analysis(raw_results: Path) -> None:
    validation_path = raw_results.parent / "benchmark_validation.json"
    if not validation_path.is_file():
        raise ResultValidationError(
            "Analiza końcowa wymaga benchmark_validation.json obok raw_results.csv."
        )
    try:
        report = json.loads(validation_path.read_text(encoding="utf-8"))
        raw_hash = sha256_file(raw_results)
    except (OSError, json.JSONDecodeError) as error:
        raise ResultValidationError(
            "Nie można odczytać raw_results.csv lub benchmark_validation.json."
        ) from error
    if (
        report.get("status") != "complete"
        or report.get("expected_rows") != 3720
        or report.get("actual_rows") != 3720
        or report.get("raw_results_sha256") != raw_hash
    ):
        raise ResultValidationError(
            "benchmark_validation.json nie potwierdza kompletnych 3720/3720."
        )
