from __future__ import annotations

import csv
import json
from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from math import isfinite
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np

from .algorithms import GeneticAlgorithmConfig, solve_genetic
from .configuration import ExperimentProtocol
from .experiments import _stable_instance_seed
from .integrity import BenchmarkValidationReport, sha256_file, validated_scenario_paths
from .models import Scenario
from .objective import ObjectiveConfig
from .progress import ProgressCallback, ProgressTracker
from .reproducibility import (
    comparable_snapshot,
    create_snapshot,
    git_commit_exists,
)
from .scenario_io import load_scenario


TUNING_FIELDS = (
    "candidate_id",
    "scenario",
    "objective_metric",
    "repetition",
    "algorithm_seed",
    "runtime_sec",
    "feasible",
    "objective_value",
    "generations_executed",
    "fitness_evaluation_requests",
    "unique_chromosomes_evaluated",
    "early_stopped",
    "nominal_evaluation_budget",
    "config_json",
)

FINAL_TUNING_FILES = (
    "tuning_summary.json",
    "selected_ga_config.json",
    "tuning_candidates.csv",
    "tuning_sensitivity.png",
    "tuning_runtime.png",
    "tuning_validation.json",
)


class TuningValidationError(ValueError):
    """Wyniki strojenia są niespójne, uszkodzone albo niekompletne."""


@dataclass(frozen=True, slots=True)
class TuningSummary:
    output_csv: Path
    summary_json: Path
    selected_config_json: Path
    candidates_csv: Path
    sensitivity_png: Path
    runtime_png: Path
    validation_json: Path
    scenario_count: int
    expected_rows: int
    existing_rows: int
    new_rows: int


@dataclass(frozen=True, slots=True)
class TuningValidationResult:
    validation_json: Path
    expected_rows: int
    actual_rows: int
    scenario_count: int
    objective_count: int
    candidate_count: int
    repetitions_per_combination: int
    report: dict[str, Any]


@dataclass(slots=True)
class _TuningContext:
    scenario_root: Path
    validation: BenchmarkValidationReport
    scenario_paths: list[Path]
    scenarios: dict[str, Scenario]
    candidates: list[tuple[str, GeneticAlgorithmConfig]]
    snapshot_configuration: dict[str, Any]
    expected_rows: int


@dataclass(slots=True)
class _ValidatedRows:
    rows: list[dict[str, str]]
    completed: set[tuple[str, str, str, int]]
    runtimes: list[float]


def _objective_dict(objective: ObjectiveConfig) -> dict[str, object]:
    return {
        "metric": objective.normalized_metric.value,
        "unassigned_delivery_penalty": objective.unassigned_delivery_penalty,
        "constraint_violation_penalty": objective.constraint_violation_penalty,
    }


def _candidate_configs(
    protocol: ExperimentProtocol,
    base_config: GeneticAlgorithmConfig,
) -> list[tuple[str, GeneticAlgorithmConfig]]:
    if not protocol.tuning_grid:
        raise ValueError("Pole tuning_grid nie może być puste.")
    allowed = set(asdict(base_config)) - {"seed"}
    candidates: list[tuple[str, GeneticAlgorithmConfig]] = []
    for index, overrides in enumerate(protocol.tuning_grid, start=1):
        unknown = set(overrides) - allowed
        if unknown:
            raise ValueError(
                "Nieznane parametry siatki strojenia: "
                + ", ".join(sorted(unknown))
            )
        config = replace(base_config, **overrides)
        config.validate()
        candidates.append((f"candidate_{index:02d}", config))
    return candidates


def _tuning_seed(
    protocol: ExperimentProtocol,
    *,
    instance_seed: int,
    candidate_index: int,
    repetition: int,
) -> int:
    return (
        protocol.ga_seed_base
        + 50_000_000
        + instance_seed * 1000
        + candidate_index * 100
        + repetition
    )


def _prepare_context(
    scenario_directory: str | Path,
    protocol: ExperimentProtocol,
    base_config: GeneticAlgorithmConfig,
    base_objective: ObjectiveConfig,
) -> _TuningContext:
    protocol.validate()
    base_config.validate()
    base_objective.validate()
    candidates = _candidate_configs(protocol, base_config)
    scenario_root = Path(scenario_directory)
    validation, scenario_paths = validated_scenario_paths(
        scenario_root, protocol, "tuning"
    )
    scenarios = {path.stem: load_scenario(path) for path in scenario_paths}
    if (
        not validation.tuning_isolated
        or any(not relative.startswith("tuning/") for relative in validation.paths_by_split["tuning"])
        or any(
            scenario.metadata.get("split") != "tuning"
            for scenario in scenarios.values()
        )
    ):
        raise TuningValidationError(
            "Strojenie może odczytywać wyłącznie split tuning."
        )
    snapshot_configuration = {
        "protocol": protocol.to_dict(),
        "data_split": "tuning",
        "objectives": list(protocol.objectives),
        "objective_by_metric": {
            metric: _objective_dict(replace(base_objective, metric=metric))
            for metric in protocol.objectives
        },
        "repetitions": protocol.tuning_repetitions,
        "base_config": asdict(base_config),
        "candidate_configs": {
            candidate_id: asdict(config)
            for candidate_id, config in candidates
        },
    }
    expected_rows = (
        len(scenario_paths)
        * len(protocol.objectives)
        * len(candidates)
        * protocol.tuning_repetitions
    )
    return _TuningContext(
        scenario_root=scenario_root,
        validation=validation,
        scenario_paths=scenario_paths,
        scenarios=scenarios,
        candidates=candidates,
        snapshot_configuration=snapshot_configuration,
        expected_rows=expected_rows,
    )


def _current_snapshot(context: _TuningContext) -> dict[str, Any]:
    return create_snapshot(
        configuration=context.snapshot_configuration,
        report=context.validation,
        scenario_paths=context.scenario_paths,
    )


def _read_snapshot(
    snapshot_path: Path,
    expected_snapshot: dict[str, Any],
) -> dict[str, Any]:
    if not snapshot_path.is_file():
        raise TuningValidationError(
            f"{snapshot_path}: brak snapshotu wymaganego do walidacji i resume."
        )
    try:
        snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise TuningValidationError(
            f"{snapshot_path}: niepoprawny snapshot JSON: {error}"
        ) from error
    if not isinstance(snapshot, dict):
        raise TuningValidationError(f"{snapshot_path}: snapshot musi być obiektem.")
    snapshot_data = snapshot.get("data")
    snapshot_configuration = snapshot.get("configuration")
    if not isinstance(snapshot_data, dict) or not isinstance(
        snapshot_configuration, dict
    ):
        raise TuningValidationError(
            f"{snapshot_path}: brak poprawnych sekcji data i configuration."
        )
    scenario_hashes = snapshot_data.get("scenario_sha256", {})
    if not isinstance(scenario_hashes, dict) or any(
        str(path).startswith("test/") for path in scenario_hashes
    ):
        raise TuningValidationError(
            f"{snapshot_path}: snapshot strojenia zawiera ścieżkę splitu test."
        )
    if snapshot_configuration.get("data_split") != "tuning":
        raise TuningValidationError(
            f"{snapshot_path}: data_split musi mieć wartość tuning."
        )
    if comparable_snapshot(snapshot) != comparable_snapshot(expected_snapshot):
        raise TuningValidationError(
            "Snapshot strojenia nie zgadza się z manifestem, scenariuszami, "
            "protokołem, konfiguracją albo stanem Git."
        )
    return snapshot


def _read_historical_snapshot(
    snapshot_path: Path,
    context: _TuningContext,
) -> dict[str, Any]:
    if not snapshot_path.is_file():
        raise TuningValidationError(f"{snapshot_path}: brak snapshotu.")
    try:
        snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise TuningValidationError(f"{snapshot_path}: niepoprawny JSON.") from error
    configuration = snapshot.get("configuration")
    data = snapshot.get("data")
    environment = snapshot.get("environment")
    if not all(isinstance(value, dict) for value in (configuration, data, environment)):
        raise TuningValidationError(f"{snapshot_path}: niepełny snapshot.")
    if configuration != context.snapshot_configuration:
        raise TuningValidationError(
            f"{snapshot_path}: konfiguracja historyczna nie zgadza się z protokołem."
        )
    expected_hashes = {
        path.relative_to(context.validation.root).as_posix(): sha256_file(path)
        for path in context.scenario_paths
    }
    if data.get("manifest_sha256") != context.validation.manifest_sha256:
        raise TuningValidationError(f"{snapshot_path}: błędny hash manifestu.")
    snapshot_hashes = data.get("scenario_sha256")
    if not isinstance(snapshot_hashes, dict) or any(
        not str(path).startswith("tuning/") for path in snapshot_hashes
    ):
        raise TuningValidationError(
            f"{snapshot_path}: odwołanie do splitu test lub ścieżka spoza "
            "splitu tuning."
        )
    if snapshot_hashes != dict(sorted(expected_hashes.items())):
        raise TuningValidationError(
            f"{snapshot_path}: hashe scenariuszy tuningowych są niezgodne."
        )
    source_sha = environment.get("git_sha")
    if not isinstance(source_sha, str) or not source_sha:
        raise TuningValidationError(f"{snapshot_path}: brak source Git SHA.")
    if environment.get("git_tracked_dirty") is not False:
        raise TuningValidationError(
            f"{snapshot_path}: source_git_tracked_dirty musi być false."
        )
    commit_exists = git_commit_exists(source_sha)
    if commit_exists is False:
        raise TuningValidationError(
            f"{snapshot_path}: commit źródłowy {source_sha} nie istnieje."
        )
    return snapshot


def _parse_int(
    row: dict[str, str],
    field: str,
    *,
    path: Path,
    line_number: int,
) -> int:
    try:
        return int(row[field])
    except (KeyError, TypeError, ValueError) as error:
        raise TuningValidationError(
            f"{path}: wiersz {line_number}, pole {field}: wymagana liczba całkowita."
        ) from error


def _parse_nonnegative_float(
    row: dict[str, str],
    field: str,
    *,
    path: Path,
    line_number: int,
) -> float:
    try:
        value = float(row[field])
    except (KeyError, TypeError, ValueError) as error:
        raise TuningValidationError(
            f"{path}: wiersz {line_number}, pole {field}: wymagana liczba."
        ) from error
    if not isfinite(value) or value < 0:
        raise TuningValidationError(
            f"{path}: wiersz {line_number}, pole {field}: "
            "wartość musi być skończona i nieujemna."
        )
    return value


def _validate_boolean(
    row: dict[str, str],
    field: str,
    *,
    path: Path,
    line_number: int,
) -> None:
    if row.get(field, "").lower() not in {"true", "false"}:
        raise TuningValidationError(
            f"{path}: wiersz {line_number}, pole {field}: "
            "oczekiwano true albo false."
        )


def _validate_tuning_csv(
    output_csv: Path,
    context: _TuningContext,
    protocol: ExperimentProtocol,
    *,
    require_complete: bool,
) -> _ValidatedRows:
    if not output_csv.is_file():
        raise TuningValidationError(f"{output_csv}: brak pliku wyników strojenia.")
    candidate_lookup = {
        candidate_id: (index, config)
        for index, (candidate_id, config) in enumerate(context.candidates)
    }
    expected_keys = {
        (scenario_name, objective, candidate_id, repetition)
        for scenario_name in context.scenarios
        for objective in protocol.objectives
        for candidate_id, _ in context.candidates
        for repetition in range(1, protocol.tuning_repetitions + 1)
    }
    rows: list[dict[str, str]] = []
    completed: set[tuple[str, str, str, int]] = set()
    runtimes: list[float] = []
    with output_csv.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != TUNING_FIELDS:
            raise TuningValidationError(
                f"{output_csv}: niepoprawny schemat CSV; oczekiwano {TUNING_FIELDS}."
            )
        for line_number, row in enumerate(reader, start=2):
            candidate_id = row.get("candidate_id", "")
            scenario_name = row.get("scenario", "")
            objective = row.get("objective_metric", "")
            repetition = _parse_int(
                row, "repetition", path=output_csv, line_number=line_number
            )
            key = (scenario_name, objective, candidate_id, repetition)
            if key in completed:
                raise TuningValidationError(
                    f"{output_csv}: zduplikowany klucz w wierszu {line_number}: {key}."
                )
            if key not in expected_keys:
                raise TuningValidationError(
                    f"{output_csv}: wiersz {line_number} nie należy do protokołu "
                    f"tuning: {key}."
                )
            scenario = context.scenarios[scenario_name]
            if scenario.metadata.get("split") != "tuning":
                raise TuningValidationError(
                    f"{output_csv}: wiersz {line_number} odwołuje się do splitu test."
                )
            candidate_index, candidate = candidate_lookup[candidate_id]
            instance_seed = int(
                scenario.metadata.get(
                    "instance_seed", _stable_instance_seed(scenario.name)
                )
            )
            expected_seed = _tuning_seed(
                protocol,
                instance_seed=instance_seed,
                candidate_index=candidate_index,
                repetition=repetition,
            )
            actual_seed = _parse_int(
                row, "algorithm_seed", path=output_csv, line_number=line_number
            )
            if actual_seed != expected_seed:
                raise TuningValidationError(
                    f"{output_csv}: wiersz {line_number}, algorithm_seed: "
                    f"oczekiwano {expected_seed}, otrzymano {actual_seed}."
                )
            config = replace(candidate, seed=expected_seed)
            try:
                raw_config = json.loads(row["config_json"])
            except (KeyError, TypeError, json.JSONDecodeError) as error:
                raise TuningValidationError(
                    f"{output_csv}: wiersz {line_number}, config_json: "
                    "niepoprawny JSON."
                ) from error
            canonical_config = json.dumps(
                raw_config, sort_keys=True, separators=(",", ":")
            )
            expected_config = json.dumps(
                asdict(config), sort_keys=True, separators=(",", ":")
            )
            if canonical_config != expected_config:
                raise TuningValidationError(
                    f"{output_csv}: wiersz {line_number}, config_json nie zgadza "
                    f"się z {candidate_id}."
                )
            budget = _parse_int(
                row,
                "nominal_evaluation_budget",
                path=output_csv,
                line_number=line_number,
            )
            expected_budget = config.population_size * config.generations
            if budget != expected_budget:
                raise TuningValidationError(
                    f"{output_csv}: wiersz {line_number}, nominal_evaluation_budget: "
                    f"oczekiwano {expected_budget}, otrzymano {budget}."
                )
            runtime = _parse_nonnegative_float(
                row, "runtime_sec", path=output_csv, line_number=line_number
            )
            _parse_nonnegative_float(
                row, "objective_value", path=output_csv, line_number=line_number
            )
            generations = _parse_int(
                row,
                "generations_executed",
                path=output_csv,
                line_number=line_number,
            )
            requests = _parse_int(
                row,
                "fitness_evaluation_requests",
                path=output_csv,
                line_number=line_number,
            )
            unique = _parse_int(
                row,
                "unique_chromosomes_evaluated",
                path=output_csv,
                line_number=line_number,
            )
            if not 1 <= generations <= config.generations:
                raise TuningValidationError(
                    f"{output_csv}: wiersz {line_number}, generations_executed "
                    f"poza zakresem 1..{config.generations}."
                )
            expected_requests = config.population_size * generations
            if (
                requests != expected_requests
                or unique < 0
                or unique > requests
            ):
                raise TuningValidationError(
                    f"{output_csv}: wiersz {line_number}: niepoprawne liczniki "
                    f"fitness; oczekiwano {expected_requests} żądań."
                )
            _validate_boolean(
                row, "feasible", path=output_csv, line_number=line_number
            )
            _validate_boolean(
                row, "early_stopped", path=output_csv, line_number=line_number
            )
            completed.add(key)
            runtimes.append(runtime)
            rows.append(row)

    if len(rows) > context.expected_rows:
        raise TuningValidationError(
            f"{output_csv}: zbyt wiele wierszy: {len(rows)}/{context.expected_rows}."
        )
    if require_complete and len(rows) != context.expected_rows:
        missing = sorted(expected_keys - completed)
        example = missing[0] if missing else None
        raise TuningValidationError(
            f"Strojenie niekompletne: {len(rows)}/{context.expected_rows}; "
            f"brakuje {context.expected_rows - len(rows)} wierszy, "
            f"pierwszy brakujący klucz: {example}."
        )
    return _ValidatedRows(rows=rows, completed=completed, runtimes=runtimes)


def _select_configs(
    rows: list[dict[str, str]],
    candidates: list[tuple[str, GeneticAlgorithmConfig]],
) -> tuple[dict[str, object], dict[str, dict[str, object]]]:
    configs = {candidate_id: config for candidate_id, config in candidates}
    summary: dict[str, object] = {}
    selected: dict[str, dict[str, object]] = {}
    objectives = sorted({row["objective_metric"] for row in rows})
    for objective in objectives:
        objective_rows = [
            row for row in rows if row["objective_metric"] == objective
        ]
        scenario_values: dict[str, dict[str, float]] = defaultdict(dict)
        candidate_summaries: list[dict[str, object]] = []
        for candidate_id, config in candidates:
            candidate_rows = [
                row for row in objective_rows if row["candidate_id"] == candidate_id
            ]
            by_scenario: dict[str, list[float]] = defaultdict(list)
            for row in candidate_rows:
                by_scenario[row["scenario"]].append(float(row["objective_value"]))
            for scenario, values in by_scenario.items():
                scenario_values[candidate_id][scenario] = float(np.median(values))
            feasible_runs = sum(
                row["feasible"].lower() == "true" for row in candidate_rows
            )
            candidate_summaries.append(
                {
                    "candidate_id": candidate_id,
                    "population_size": config.population_size,
                    "generations": config.generations,
                    "mutation_rate": config.mutation_rate,
                    "nominal_evaluation_budget": (
                        config.population_size * config.generations
                    ),
                    "feasible_runs": feasible_runs,
                    "total_runs": len(candidate_rows),
                    "feasibility_rate": feasible_runs / len(candidate_rows),
                    "median_runtime_sec": float(
                        np.median(
                            [float(row["runtime_sec"]) for row in candidate_rows]
                        )
                    ),
                }
            )

        all_scenarios = sorted(
            {
                scenario
                for values in scenario_values.values()
                for scenario in values
            }
        )
        best_by_scenario = {
            scenario: min(values[scenario] for values in scenario_values.values())
            for scenario in all_scenarios
        }
        for candidate_summary in candidate_summaries:
            candidate_id = str(candidate_summary["candidate_id"])
            relative_excess = []
            for scenario, value in scenario_values[candidate_id].items():
                best = best_by_scenario[scenario]
                relative_excess.append(
                    (value - best) / best if best else value - best
                )
            candidate_summary["scenario_medians_available"] = len(relative_excess)
            candidate_summary["median_relative_excess"] = float(
                np.median(relative_excess)
            )

        ranked = sorted(
            candidate_summaries,
            key=lambda item: (
                -float(item["feasibility_rate"]),
                float(item["median_relative_excess"]),
                float(item["median_runtime_sec"]),
                str(item["candidate_id"]),
            ),
        )
        selected_id = str(ranked[0]["candidate_id"])
        summary[objective] = {
            "selection_rule": (
                "highest feasibility, lowest median relative excess from "
                "scenario medians, lower median runtime, stable candidate_id"
            ),
            "selected_candidate_id": selected_id,
            "candidates": candidate_summaries,
        }
        selected[objective] = asdict(configs[selected_id])
    return summary, selected


def _write_tuning_artifacts(
    summary: dict[str, object],
    output_root: Path,
) -> tuple[Path, Path, Path]:
    # Sama weryfikacja wyników nie wymaga ładowania biblioteki wykresów.
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    candidates_path = output_root / "tuning_candidates.csv"
    fields = (
        "objective_metric",
        "candidate_id",
        "selected",
        "population_size",
        "generations",
        "mutation_rate",
        "nominal_evaluation_budget",
        "feasible_runs",
        "total_runs",
        "feasibility_rate",
        "scenario_medians_available",
        "median_relative_excess",
        "median_runtime_sec",
    )
    rows: list[dict[str, object]] = []
    for objective, raw_data in sorted(summary.items()):
        data = dict(raw_data)
        selected_id = data["selected_candidate_id"]
        for raw_candidate in data["candidates"]:
            candidate = dict(raw_candidate)
            rows.append(
                {
                    "objective_metric": objective,
                    "selected": candidate["candidate_id"] == selected_id,
                    **candidate,
                }
            )
    with candidates_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    objectives = sorted(summary)
    sensitivity_path = output_root / "tuning_sensitivity.png"
    runtime_path = output_root / "tuning_runtime.png"
    fig, axes = plt.subplots(
        1, len(objectives), figsize=(7 * len(objectives), 5), squeeze=False
    )
    for axis, objective in zip(axes[0], objectives):
        data = dict(summary[objective])
        candidates = [dict(item) for item in data["candidates"]]
        labels = [
            f"P={item['population_size']}, G={item['generations']}\n"
            f"mut={item['mutation_rate']}"
            for item in candidates
        ]
        values = [
            100.0 * float(item["median_relative_excess"])
            for item in candidates
        ]
        axis.bar(range(len(values)), values, color="#4472C4")
        axis.set_xticks(range(len(labels)), labels, rotation=25, ha="right")
        axis.set_ylabel("mediana względnego nadmiaru celu [%]")
        axis.set_title(f"Cel: {objective}")
        axis.grid(True, axis="y", alpha=0.3)
    fig.suptitle(
        "Strojenie GA: mutation_rate i kompromis populacja–pokolenia\n"
        "przy budżecie około 12 000 nominalnych ocen"
    )
    fig.tight_layout()
    fig.savefig(sensitivity_path, dpi=240)
    plt.close(fig)

    fig, axes = plt.subplots(
        1, len(objectives), figsize=(7 * len(objectives), 5), squeeze=False
    )
    for axis, objective in zip(axes[0], objectives):
        data = dict(summary[objective])
        candidates = [dict(item) for item in data["candidates"]]
        labels = [str(item["candidate_id"]) for item in candidates]
        values = [float(item["median_runtime_sec"]) for item in candidates]
        axis.bar(range(len(values)), values, color="#70AD47")
        axis.set_xticks(range(len(labels)), labels, rotation=25, ha="right")
        axis.set_ylabel("mediana czasu obliczeń [s]")
        axis.set_title(f"Cel: {objective}")
        axis.grid(True, axis="y", alpha=0.3)
    fig.suptitle("Czas strojenia kandydatów GA")
    fig.tight_layout()
    fig.savefig(runtime_path, dpi=240)
    plt.close(fig)
    return candidates_path, sensitivity_path, runtime_path


def _validation_report(
    *,
    output_root: Path,
    context: _TuningContext,
    protocol: ExperimentProtocol,
    rows: list[dict[str, str]],
    snapshot: dict[str, Any],
    selected_ids: dict[str, str],
) -> dict[str, Any]:
    output_csv = output_root / "tuning_raw_results.csv"
    snapshot_path = output_root / "tuning_snapshot.json"
    artifact_names = (
        "selected_ga_config.json",
        "tuning_summary.json",
        "tuning_candidates.csv",
        "tuning_runtime.png",
        "tuning_sensitivity.png",
        "tuning_raw_results.csv",
        "tuning_snapshot.json",
    )
    artifact_hashes = {
        name: sha256_file(output_root / name) for name in artifact_names
    }
    artifact_hashes["manifest.json"] = context.validation.manifest_sha256
    return {
        "status": "complete",
        "expected_rows": context.expected_rows,
        "actual_rows": len(rows),
        "counts": {
            "scenarios": len({row["scenario"] for row in rows}),
            "objectives": len({row["objective_metric"] for row in rows}),
            "candidates": len({row["candidate_id"] for row in rows}),
            "repetitions_per_combination": protocol.tuning_repetitions,
        },
        "sha256": artifact_hashes,
        "source_git_sha": snapshot.get("environment", {}).get("git_sha"),
        "source_git_tracked_dirty": snapshot.get("environment", {}).get(
            "git_tracked_dirty"
        ),
        "selected_candidate_ids": dict(sorted(selected_ids.items())),
    }


def _write_validation_report(path: Path, report: dict[str, Any]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")


def validate_tuning_results(
    output_directory: str | Path,
    scenario_directory: str | Path,
    protocol: ExperimentProtocol,
    base_config: GeneticAlgorithmConfig,
    base_objective: ObjectiveConfig | None = None,
) -> TuningValidationResult:
    objective = base_objective or ObjectiveConfig()
    context = _prepare_context(
        scenario_directory, protocol, base_config, objective
    )
    output_root = Path(output_directory)
    snapshot_path = output_root / "tuning_snapshot.json"
    snapshot = _read_historical_snapshot(snapshot_path, context)
    validated = _validate_tuning_csv(
        output_root / "tuning_raw_results.csv",
        context,
        protocol,
        require_complete=True,
    )
    summary, selected = _select_configs(validated.rows, context.candidates)
    summary_path = output_root / "tuning_summary.json"
    selected_path = output_root / "selected_ga_config.json"
    candidates_path = output_root / "tuning_candidates.csv"
    for path in (
        summary_path,
        selected_path,
        candidates_path,
        output_root / "tuning_runtime.png",
        output_root / "tuning_sensitivity.png",
    ):
        if not path.is_file():
            raise TuningValidationError(f"{path}: brak końcowego artefaktu.")
    try:
        stored_summary = json.loads(summary_path.read_text(encoding="utf-8"))
        stored_selected = json.loads(selected_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise TuningValidationError(
            "Nie można odczytać tuning_summary.json lub "
            "selected_ga_config.json."
        ) from error
    if stored_summary != summary:
        raise TuningValidationError(
            "tuning_summary.json nie zgadza się z surowymi wynikami."
        )
    if stored_selected != selected:
        raise TuningValidationError(
            "selected_ga_config.json nie zgadza się z surowymi wynikami."
        )
    expected_candidates: list[dict[str, str]] = []
    for objective_name, raw_data in sorted(summary.items()):
        data = dict(raw_data)
        selected_id = str(data["selected_candidate_id"])
        for raw_candidate in data["candidates"]:
            candidate = dict(raw_candidate)
            expected_candidates.append(
                {
                    "objective_metric": objective_name,
                    "candidate_id": str(candidate["candidate_id"]),
                    "selected": str(candidate["candidate_id"] == selected_id),
                    **{
                        key: str(value)
                        for key, value in candidate.items()
                        if key != "candidate_id"
                    },
                }
            )
    with candidates_path.open("r", encoding="utf-8", newline="") as handle:
        actual_candidates = list(csv.DictReader(handle))
    if actual_candidates != expected_candidates:
        raise TuningValidationError(
            "tuning_candidates.csv nie zgadza się z surowymi wynikami."
        )
    selected_ids = {
        objective_name: str(data["selected_candidate_id"])
        for objective_name, data in summary.items()
    }
    report = _validation_report(
        output_root=output_root,
        context=context,
        protocol=protocol,
        rows=validated.rows,
        snapshot=snapshot,
        selected_ids=selected_ids,
    )
    validation_path = output_root / "tuning_validation.json"
    _write_validation_report(validation_path, report)
    return TuningValidationResult(
        validation_json=validation_path,
        expected_rows=context.expected_rows,
        actual_rows=len(validated.rows),
        scenario_count=report["counts"]["scenarios"],
        objective_count=report["counts"]["objectives"],
        candidate_count=report["counts"]["candidates"],
        repetitions_per_combination=protocol.tuning_repetitions,
        report=report,
    )


def run_tuning(
    scenario_directory: str | Path,
    output_directory: str | Path,
    protocol: ExperimentProtocol,
    base_config: GeneticAlgorithmConfig,
    base_objective: ObjectiveConfig,
    *,
    resume: bool = True,
    progress_callback: ProgressCallback | None = None,
) -> TuningSummary:
    context = _prepare_context(
        scenario_directory, protocol, base_config, base_objective
    )
    output_root = Path(output_directory)
    output_root.mkdir(parents=True, exist_ok=True)
    output_csv = output_root / "tuning_raw_results.csv"
    snapshot_path = output_root / "tuning_snapshot.json"
    was_existing_run = output_csv.exists()
    if output_csv.exists() and not resume:
        raise FileExistsError("Wyniki strojenia już istnieją.")

    current_snapshot = _current_snapshot(context)
    if snapshot_path.exists() and resume:
        snapshot = _read_snapshot(snapshot_path, current_snapshot)
    elif output_csv.exists():
        raise TuningValidationError(
            "Istnieje CSV strojenia bez zgodnego tuning_snapshot.json."
        )
    else:
        snapshot = current_snapshot
        with snapshot_path.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(snapshot, handle, ensure_ascii=False, indent=2)
            handle.write("\n")

    if output_csv.exists():
        validated = _validate_tuning_csv(
            output_csv, context, protocol, require_complete=False
        )
        if len(validated.rows) < context.expected_rows:
            stale = [
                filename
                for filename in FINAL_TUNING_FILES
                if (output_root / filename).exists()
            ]
            if stale:
                raise TuningValidationError(
                    "Niepełny CSV ma końcowe artefakty, których nie wolno uznać "
                    "za zamrożone: " + ", ".join(stale)
                )
    else:
        validated = _ValidatedRows([], set(), [])

    completed = validated.completed
    existing_rows = len(validated.rows)
    progress = ProgressTracker(
        operation="tune",
        expected_rows=context.expected_rows,
        existing_rows=existing_rows,
        is_resume=was_existing_run,
        callback=progress_callback,
        previous_runtimes=validated.runtimes,
    )
    progress.start()
    needs_header = not output_csv.exists()
    new_rows = 0
    with output_csv.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=TUNING_FIELDS, lineterminator="\n"
        )
        if needs_header:
            writer.writeheader()
            handle.flush()
        for scenario_path in context.scenario_paths:
            scenario = context.scenarios[scenario_path.stem]
            if scenario.metadata.get("split") != "tuning":
                raise TuningValidationError(
                    f"{scenario_path}: strojenie odczytało split test."
                )
            instance_seed = int(
                scenario.metadata.get(
                    "instance_seed", _stable_instance_seed(scenario.name)
                )
            )
            for objective_metric in protocol.objectives:
                objective = replace(base_objective, metric=objective_metric)
                for candidate_index, (candidate_id, candidate) in enumerate(
                    context.candidates
                ):
                    for repetition in range(
                        1, protocol.tuning_repetitions + 1
                    ):
                        key = (
                            scenario.name,
                            objective_metric,
                            candidate_id,
                            repetition,
                        )
                        if key in completed:
                            continue
                        seed = _tuning_seed(
                            protocol,
                            instance_seed=instance_seed,
                            candidate_index=candidate_index,
                            repetition=repetition,
                        )
                        config = replace(candidate, seed=seed)
                        started = perf_counter()
                        result = solve_genetic(scenario, config, objective)
                        runtime = perf_counter() - started
                        writer.writerow(
                            {
                                "candidate_id": candidate_id,
                                "scenario": scenario.name,
                                "objective_metric": objective_metric,
                                "repetition": repetition,
                                "algorithm_seed": seed,
                                "runtime_sec": f"{runtime:.9f}",
                                "feasible": result.solution.feasible,
                                "objective_value": (
                                    f"{result.solution.objective_value:.12g}"
                                ),
                                "generations_executed": result.generations_executed,
                                "fitness_evaluation_requests": (
                                    result.fitness_evaluation_requests
                                ),
                                "unique_chromosomes_evaluated": (
                                    result.unique_chromosomes_evaluated
                                ),
                                "early_stopped": result.early_stopped,
                                "nominal_evaluation_budget": (
                                    config.population_size * config.generations
                                ),
                                "config_json": json.dumps(
                                    asdict(config),
                                    sort_keys=True,
                                    separators=(",", ":"),
                                ),
                            }
                        )
                        handle.flush()
                        completed.add(key)
                        new_rows += 1
                        progress.complete(
                            runtime_sec=runtime,
                            context={
                                "scenariusz": scenario.name,
                                "cel": objective_metric,
                                "kandydat": candidate_id,
                                "powtórzenie": repetition,
                            },
                        )

    final_rows = _validate_tuning_csv(
        output_csv, context, protocol, require_complete=True
    ).rows
    summary, selected = _select_configs(final_rows, context.candidates)
    summary_path = output_root / "tuning_summary.json"
    selected_path = output_root / "selected_ga_config.json"
    with summary_path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    with selected_path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(selected, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    candidates_path, sensitivity_path, runtime_path = _write_tuning_artifacts(
        summary, output_root
    )
    selected_ids = {
        objective_name: str(data["selected_candidate_id"])
        for objective_name, data in summary.items()
    }
    validation_report = _validation_report(
        output_root=output_root,
        context=context,
        protocol=protocol,
        rows=final_rows,
        snapshot=snapshot,
        selected_ids=selected_ids,
    )
    validation_path = output_root / "tuning_validation.json"
    _write_validation_report(validation_path, validation_report)
    return TuningSummary(
        output_csv=output_csv,
        summary_json=summary_path,
        selected_config_json=selected_path,
        candidates_csv=candidates_path,
        sensitivity_png=sensitivity_path,
        runtime_png=runtime_path,
        validation_json=validation_path,
        scenario_count=len(context.scenario_paths),
        expected_rows=context.expected_rows,
        existing_rows=existing_rows,
        new_rows=new_rows,
    )
