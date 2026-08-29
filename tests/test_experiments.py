import csv
import json
from dataclasses import replace

import pytest

from drone_fleet_sim.algorithms import GeneticAlgorithmConfig
from drone_fleet_sim.analysis import analyze_results
from drone_fleet_sim.experiments import RESULT_FIELDS, run_benchmark
from drone_fleet_sim.generation import generate_benchmark
from drone_fleet_sim.objective import ObjectiveConfig
from drone_fleet_sim.tuning import run_tuning
from test_generation import tiny_protocol


def test_runner_resume_and_scenario_level_analysis(tmp_path) -> None:
    protocol = tiny_protocol()
    scenarios = tmp_path / "scenarios"
    results = tmp_path / "results"
    generate_benchmark(protocol, scenarios)
    config = GeneticAlgorithmConfig(
        population_size=6,
        generations=3,
        tournament_size=2,
        elite_size=1,
        stagnation_generations=3,
        seed=1,
    )

    progress = []
    first = run_benchmark(
        scenarios,
        results,
        protocol,
        base_config=config,
        split="test",
        progress_callback=progress.append,
    )
    resume_progress = []
    second = run_benchmark(
        scenarios,
        results,
        protocol,
        base_config=config,
        split="test",
        progress_callback=resume_progress.append,
    )

    assert first.scenario_count == 4
    assert first.expected_rows == 24
    assert first.new_rows == 24
    assert second.new_rows == 0
    assert progress[0].phase == "start"
    assert progress[0].existing_rows == 0
    assert progress[0].is_resume is False
    assert progress[-1].completed_rows == 24
    assert resume_progress[0].phase == "start"
    assert resume_progress[0].existing_rows == 24
    assert resume_progress[0].is_resume is True
    assert len(resume_progress) == 1
    with first.output_csv.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 24
    assert tuple(rows[0]) == RESULT_FIELDS
    assert {row["ga_initialization"] for row in rows if row["algorithm"] == "genetic_algorithm"} == {"random"}
    assert all(row["runtime_sec"] for row in rows)

    summary = analyze_results(
        first.output_csv,
        tmp_path / "analysis",
        bootstrap_samples=200,
        allow_incomplete=True,
    )
    assert summary["paired_scenarios"] == 8
    assert summary["pseudoreplication_avoided"] is True
    assert (tmp_path / "analysis" / "paired_scenario_results.csv").exists()
    assert (tmp_path / "analysis" / "statistical_summary.json").exists()
    assert (tmp_path / "analysis" / "analysis_report.md").exists()
    assert (tmp_path / "analysis" / "improvement_overall.png").exists()


def test_tuning_uses_only_tuning_split_and_selects_per_objective(tmp_path) -> None:
    protocol = replace(
        tiny_protocol(),
        tuning_repetitions=1,
        tuning_grid=(
            {"population_size": 6, "generations": 2, "elite_size": 1},
            {"population_size": 8, "generations": 3, "elite_size": 1},
        ),
    )
    scenarios = tmp_path / "scenarios"
    generate_benchmark(protocol, scenarios)
    base = GeneticAlgorithmConfig(
        population_size=6,
        generations=2,
        tournament_size=2,
        elite_size=1,
        stagnation_generations=2,
    )

    result = run_tuning(
        scenarios,
        tmp_path / "tuning",
        protocol,
        base,
        ObjectiveConfig(),
    )

    assert result.scenario_count == 4
    assert result.expected_rows == 16
    selected = json.loads(result.selected_config_json.read_text(encoding="utf-8"))
    assert set(selected) == {"total_distance", "makespan"}
    assert result.candidates_csv.exists()
    assert result.sensitivity_png.exists()
    assert result.runtime_png.exists()
    snapshot = json.loads(
        (tmp_path / "tuning" / "tuning_snapshot.json").read_text(encoding="utf-8")
    )
    assert snapshot["configuration"]["data_split"] == "tuning"
    assert all(
        path.startswith("tuning/")
        for path in snapshot["data"]["scenario_sha256"]
    )


def test_runner_resume_rejects_changed_configuration(tmp_path) -> None:
    protocol = tiny_protocol()
    scenarios = tmp_path / "scenarios"
    results = tmp_path / "results"
    generate_benchmark(protocol, scenarios)
    first_config = GeneticAlgorithmConfig(
        population_size=6,
        generations=2,
        tournament_size=2,
        elite_size=1,
        stagnation_generations=2,
    )
    run_benchmark(
        scenarios,
        results,
        protocol,
        base_config=first_config,
        split="test",
        repetitions=1,
    )

    with pytest.raises(ValueError, match="Snapshot"):
        run_benchmark(
            scenarios,
            results,
            protocol,
            base_config=replace(first_config, mutation_rate=0.3),
            split="test",
            repetitions=1,
        )


def test_runner_resume_rejects_changed_manifest(tmp_path) -> None:
    protocol = tiny_protocol()
    scenarios = tmp_path / "scenarios"
    results = tmp_path / "results"
    generate_benchmark(protocol, scenarios)
    config = GeneticAlgorithmConfig(
        population_size=6,
        generations=2,
        tournament_size=2,
        elite_size=1,
        stagnation_generations=2,
    )
    run_benchmark(
        scenarios,
        results,
        protocol,
        base_config=config,
        split="test",
        repetitions=1,
    )
    manifest_path = scenarios / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["instances"] = list(reversed(manifest["instances"]))
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    with pytest.raises(ValueError, match="Snapshot"):
        run_benchmark(
            scenarios,
            results,
            protocol,
            base_config=config,
            split="test",
            repetitions=1,
        )


def test_runner_resume_rejects_duplicate_key(tmp_path) -> None:
    protocol = tiny_protocol()
    scenarios = tmp_path / "scenarios"
    results = tmp_path / "results"
    generate_benchmark(protocol, scenarios)
    config = GeneticAlgorithmConfig(
        population_size=6,
        generations=2,
        tournament_size=2,
        elite_size=1,
        stagnation_generations=2,
    )
    summary = run_benchmark(
        scenarios,
        results,
        protocol,
        base_config=config,
        split="test",
        repetitions=1,
    )
    with summary.output_csv.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    with summary.output_csv.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=RESULT_FIELDS, lineterminator="\n"
        )
        writer.writerow(rows[0])

    with pytest.raises(ValueError, match="zduplikowany klucz"):
        run_benchmark(
            scenarios,
            results,
            protocol,
            base_config=config,
            split="test",
            repetitions=1,
        )
