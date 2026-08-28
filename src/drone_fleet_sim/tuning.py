from __future__ import annotations

import csv
import json
from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from time import perf_counter

import numpy as np

from .algorithms import GeneticAlgorithmConfig, solve_genetic
from .configuration import ExperimentProtocol
from .experiments import _scenario_paths, _stable_instance_seed
from .objective import ObjectiveConfig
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
    "config_json",
)


@dataclass(frozen=True, slots=True)
class TuningSummary:
    output_csv: Path
    summary_json: Path
    selected_config_json: Path
    scenario_count: int
    expected_rows: int
    new_rows: int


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
        for candidate_id, _ in candidates:
            candidate_rows = [
                row for row in objective_rows if row["candidate_id"] == candidate_id
            ]
            by_scenario: dict[str, list[float]] = defaultdict(list)
            for row in candidate_rows:
                if row["feasible"].lower() == "true":
                    by_scenario[row["scenario"]].append(float(row["objective_value"]))
            for scenario, values in by_scenario.items():
                scenario_values[candidate_id][scenario] = float(np.median(values))
            candidate_summaries.append(
                {
                    "candidate_id": candidate_id,
                    "feasible_runs": sum(
                        row["feasible"].lower() == "true" for row in candidate_rows
                    ),
                    "total_runs": len(candidate_rows),
                    "feasibility_rate": (
                        sum(row["feasible"].lower() == "true" for row in candidate_rows)
                        / len(candidate_rows)
                        if candidate_rows
                        else 0.0
                    ),
                    "median_runtime_sec": (
                        float(np.median([float(row["runtime_sec"]) for row in candidate_rows]))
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
                str(item["candidate_id"]),
            ),
        )
        selected_id = str(ranked[0]["candidate_id"])
        summary[objective] = {
            "selection_rule": (
                "highest run feasibility, then lowest median relative excess "
                "computed from per-scenario medians"
            ),
            "selected_candidate_id": selected_id,
            "candidates": candidate_summaries,
        }
        selected[objective] = asdict(configs[selected_id])
    return summary, selected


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
    scenario_paths = _scenario_paths(scenario_root, "tuning")
    if not scenario_paths:
        raise ValueError("Nie znaleziono scenariuszy ze splitu tuning.")

    output_root = Path(output_directory)
    output_root.mkdir(parents=True, exist_ok=True)
    output_csv = output_root / "tuning_raw_results.csv"
    snapshot_path = output_root / "tuning_snapshot.json"
    run_configuration = {
        "protocol_version": protocol.protocol_version,
        "generator_version": protocol.generator_version,
        "objectives": list(protocol.objectives),
        "repetitions": protocol.tuning_repetitions,
        "base_config": asdict(base_config),
        "tuning_grid": list(protocol.tuning_grid),
    }
    if snapshot_path.exists() and resume:
        previous = json.loads(snapshot_path.read_text(encoding="utf-8"))
        if previous != run_configuration:
            raise ValueError("Konfiguracja strojenia różni się od snapshotu.")
    else:
        with snapshot_path.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(run_configuration, handle, ensure_ascii=False, indent=2)
            handle.write("\n")

    completed: set[tuple[str, str, str, int]] = set()
    if output_csv.exists():
        if not resume:
            raise FileExistsError("Wyniki strojenia już istnieją.")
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
        scenario_count=len(scenario_paths),
        expected_rows=expected_rows,
        new_rows=new_rows,
    )
