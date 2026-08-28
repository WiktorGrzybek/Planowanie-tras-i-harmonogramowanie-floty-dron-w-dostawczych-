from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .algorithms import GeneticAlgorithmConfig
from .analysis import analyze_results
from .configuration import ExperimentProtocol
from .experiments import run_benchmark
from .integrity import validate_benchmark
from .objective import ObjectiveConfig
from .scenario_io import load_scenario


def run_preflight(
    *,
    protocol: ExperimentProtocol,
    scenarios: str | Path,
    output: str | Path,
    base_objective: ObjectiveConfig | None = None,
) -> dict[str, Any]:
    """Wykonaj mały, jawnie diagnostyczny przepływ przed długim badaniem."""

    root = Path(scenarios)
    output_root = Path(output)
    output_root.mkdir(parents=True, exist_ok=True)
    validation_before = validate_benchmark(root, protocol)
    candidates = []
    for relative_path in validation_before.paths_by_split["tuning"]:
        scenario = load_scenario(root / relative_path)
        if len(scenario.deliveries) == 10:
            candidates.append(scenario.name)
    if not candidates:
        raise ValueError("Preflight wymaga co najmniej jednej instancji tuning n=10.")
    scenario_name = sorted(candidates)[0]

    short_config = GeneticAlgorithmConfig(
        population_size=8,
        generations=4,
        crossover_rate=0.9,
        mutation_rate=0.25,
        tournament_size=2,
        elite_size=1,
        stagnation_generations=4,
        seed=42,
        initialization="random",
    )
    objective = base_objective or ObjectiveConfig()
    run_output = output_root / "diagnostic_run"
    first = run_benchmark(
        root,
        run_output,
        protocol,
        base_config=short_config,
        base_objective=objective,
        split="tuning",
        repetitions=2,
        objectives=protocol.objectives,
        resume=True,
        scenario_names=(scenario_name,),
    )
    second = run_benchmark(
        root,
        run_output,
        protocol,
        base_config=short_config,
        base_objective=objective,
        split="tuning",
        repetitions=2,
        objectives=protocol.objectives,
        resume=True,
        scenario_names=(scenario_name,),
    )
    if second.new_rows != 0:
        raise RuntimeError("Preflight resume dopisał powtórzone wyniki.")

    analysis_output = output_root / "analysis"
    analysis = analyze_results(
        first.output_csv,
        analysis_output,
        bootstrap_seed=20260828,
        bootstrap_samples=500,
        expected_ga_repetitions=30,
        allow_incomplete=True,
    )
    validation_after = validate_benchmark(root, protocol)
    if validation_after.manifest_sha256 != validation_before.manifest_sha256:
        raise RuntimeError("Preflight zmodyfikował manifest benchmarku.")

    report = {
        "diagnostic_only": True,
        "is_final_result": False,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "scenario": scenario_name,
        "data_split": "tuning",
        "objectives": list(protocol.objectives),
        "ga_runs_per_objective": 2,
        "short_ga_config": asdict(short_config),
        "benchmark_validation": validation_after.to_dict(),
        "first_run": {
            "scenario_count": first.scenario_count,
            "expected_rows": first.expected_rows,
            "existing_rows": first.existing_rows,
            "new_rows": first.new_rows,
            "raw_results": str(first.output_csv),
            "snapshot": str(first.snapshot_json),
        },
        "resume_check": {
            "new_rows": second.new_rows,
            "passed": second.new_rows == 0,
        },
        "analysis_status": analysis["analysis_status"],
        "analysis_artifacts": analysis["artifacts"],
        "warnings": analysis["warnings"],
        "protected_paths_modified": False,
    }
    report_path = output_root / "preflight_report.json"
    with report_path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return report
