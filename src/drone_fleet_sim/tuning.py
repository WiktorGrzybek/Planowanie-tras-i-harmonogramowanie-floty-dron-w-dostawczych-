from __future__ import annotations

import csv
import json
from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from time import perf_counter

import matplotlib.pyplot as plt
import numpy as np

from .algorithms import GeneticAlgorithmConfig, solve_genetic
from .configuration import ExperimentProtocol
from .experiments import _stable_instance_seed
from .integrity import validated_scenario_paths
from .objective import ObjectiveConfig
from .reproducibility import comparable_snapshot, create_snapshot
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


@dataclass(frozen=True, slots=True)
class TuningSummary:
    output_csv: Path
    summary_json: Path
    selected_config_json: Path
    candidates_csv: Path
    sensitivity_png: Path
    runtime_png: Path
    scenario_count: int
    expected_rows: int
    new_rows: int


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


def _select_configs(
    rows: list[dict[str, str]],
    candidates: list[tuple[str, GeneticAlgorithmConfig]],
) -> tuple[dict[str, object], dict[str, dict[str, object]]]:
    configs = {candidate_id: config for candidate_id, config in candidates}
    summary: dict[str, object] = {}
    selected: dict[str, dict[str, object]] = {}
    objectives = sorted({row["objective_metric"] for row in rows})
    for objective in objectives:
        objective_rows = [row for row in rows if row["objective_metric"] == objective]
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
                    "feasibility_rate": (
                        feasible_runs / len(candidate_rows) if candidate_rows else 0.0
                    ),
                    "median_runtime_sec": (
                        float(
                            np.median(
                                [float(row["runtime_sec"]) for row in candidate_rows]
                            )
                        )
                        if candidate_rows
                        else None
                    ),
                }
            )

        all_scenarios = sorted(
            {scenario for values in scenario_values.values() for scenario in values}
        )
        best_by_scenario = {
            scenario: min(
                values[scenario]
                for values in scenario_values.values()
                if scenario in values
            )
            for scenario in all_scenarios
        }
        for candidate_summary in candidate_summaries:
            candidate_id = str(candidate_summary["candidate_id"])
            relative_excess = []
            for scenario, value in scenario_values[candidate_id].items():
                best = best_by_scenario[scenario]
                relative_excess.append((value - best) / best if best else value - best)
            candidate_summary["scenario_medians_available"] = len(relative_excess)
            candidate_summary["median_relative_excess"] = (
                float(np.median(relative_excess)) if relative_excess else None
            )

        ranked = sorted(
            candidate_summaries,
            key=lambda item: (
                -float(item["feasibility_rate"]),
                (
                    float(item["median_relative_excess"])
                    if item["median_relative_excess"] is not None
                    else float("inf")
                ),
                (
                    float(item["median_runtime_sec"])
                    if item["median_runtime_sec"] is not None
                    else float("inf")
                ),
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
            100.0 * float(item["median_relative_excess"] or 0.0)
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
        values = [float(item["median_runtime_sec"] or 0.0) for item in candidates]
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


def run_tuning(
    scenario_directory: str | Path,
    output_directory: str | Path,
    protocol: ExperimentProtocol,
    base_config: GeneticAlgorithmConfig,
    base_objective: ObjectiveConfig,
    *,
    resume: bool = True,
) -> TuningSummary:
    protocol.validate()
    base_config.validate()
    base_objective.validate()
    candidates = _candidate_configs(protocol, base_config)
    scenario_root = Path(scenario_directory)
    validation, scenario_paths = validated_scenario_paths(
        scenario_root, protocol, "tuning"
    )
    if not validation.tuning_isolated or any(
        load_scenario(path).metadata.get("split") != "tuning"
        for path in scenario_paths
    ):
        raise ValueError("Strojenie może odczytywać wyłącznie split tuning.")

    output_root = Path(output_directory)
    output_root.mkdir(parents=True, exist_ok=True)
    output_csv = output_root / "tuning_raw_results.csv"
    snapshot_path = output_root / "tuning_snapshot.json"
    if output_csv.exists() and not resume:
        raise FileExistsError("Wyniki strojenia już istnieją.")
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
            candidate_id: asdict(config) for candidate_id, config in candidates
        },
    }
    snapshot = create_snapshot(
        configuration=snapshot_configuration,
        report=validation,
        scenario_paths=scenario_paths,
    )
    if snapshot_path.exists() and resume:
        previous = json.loads(snapshot_path.read_text(encoding="utf-8"))
        if comparable_snapshot(previous) != comparable_snapshot(snapshot):
            raise ValueError(
                "Snapshot danych, konfiguracji lub środowiska strojenia uległ zmianie."
            )
    else:
        with snapshot_path.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(snapshot, handle, ensure_ascii=False, indent=2)
            handle.write("\n")

    completed: set[tuple[str, str, str, int]] = set()
    if output_csv.exists():
        with output_csv.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if tuple(reader.fieldnames or ()) != TUNING_FIELDS:
                raise ValueError("Istniejący plik strojenia ma inny schemat.")
            completed = {
                (
                    row["candidate_id"],
                    row["scenario"],
                    row["objective_metric"],
                    int(row["repetition"]),
                )
                for row in reader
            }

    new_rows = 0
    needs_header = not output_csv.exists()
    with output_csv.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=TUNING_FIELDS, lineterminator="\n"
        )
        if needs_header:
            writer.writeheader()
        for scenario_path in scenario_paths:
            scenario = load_scenario(scenario_path)
            if scenario.metadata.get("split") != "tuning":
                raise ValueError(f"{scenario_path}: strojenie odczytało split test.")
            instance_seed = int(
                scenario.metadata.get(
                    "instance_seed", _stable_instance_seed(scenario.name)
                )
            )
            for objective_metric in protocol.objectives:
                objective = replace(base_objective, metric=objective_metric)
                for candidate_index, (candidate_id, candidate) in enumerate(candidates):
                    for repetition in range(1, protocol.tuning_repetitions + 1):
                        key = (
                            candidate_id,
                            scenario.name,
                            objective_metric,
                            repetition,
                        )
                        if key in completed:
                            continue
                        seed = (
                            protocol.ga_seed_base
                            + 50_000_000
                            + instance_seed * 1000
                            + candidate_index * 100
                            + repetition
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
                                "objective_value": f"{result.solution.objective_value:.12g}",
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

    with output_csv.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    summary, selected = _select_configs(rows, candidates)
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

    expected_rows = (
        len(scenario_paths)
        * len(protocol.objectives)
        * len(candidates)
        * protocol.tuning_repetitions
    )
    return TuningSummary(
        output_csv=output_csv,
        summary_json=summary_path,
        selected_config_json=selected_path,
        candidates_csv=candidates_path,
        sensitivity_png=sensitivity_path,
        runtime_png=runtime_path,
        scenario_count=len(scenario_paths),
        expected_rows=expected_rows,
        new_rows=new_rows,
    )
