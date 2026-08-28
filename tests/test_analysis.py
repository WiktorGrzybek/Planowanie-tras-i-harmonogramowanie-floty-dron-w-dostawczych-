import csv
import json

import pytest
from scipy import stats

from drone_fleet_sim.analysis import (
    AnalysisValidationError,
    analyze_results,
    holm_adjust,
    wilcoxon_signed_rank,
)
from drone_fleet_sim.experiments import RESULT_FIELDS


def _row(**updates):
    row = {field: "" for field in RESULT_FIELDS}
    row.update(
        {
            "scenario": "s1",
            "scenario_path": "test/s1.json",
            "split": "test",
            "size": "10",
            "spatial_distribution": "uniform",
            "constraint_profile": "normal",
            "replica": "1",
            "instance_seed": "10001",
            "runtime_sec": "0.01",
            "feasible": "True",
            "objective_value": "100",
            "distance_km": "100",
            "empty_distance_km": "10",
            "makespan_min": "50",
            "total_duration_min": "80",
            "trip_count": "4",
            "unassigned": "0",
            "generations_executed": "0",
            "fitness_evaluation_requests": "0",
            "unique_chromosomes_evaluated": "0",
            "early_stopped": "False",
            "objective_unassigned_penalty": "1000000",
            "objective_constraint_penalty": "1000000",
        }
    )
    row.update({key: str(value) for key, value in updates.items()})
    return row


def _synthetic_rows(repetitions=30, ga_values=None):
    rows = []
    ga_values = ga_values or [90.0] * repetitions
    for objective in ("total_distance", "makespan"):
        rows.append(
            _row(
                algorithm="nearest_neighbor",
                objective_metric=objective,
                repetition=0,
                objective_value=100,
            )
        )
        for repetition in range(1, repetitions + 1):
            seed = 500_000 + repetition
            config = {
                "population_size": 80,
                "generations": 150,
                "crossover_rate": 0.9,
                "mutation_rate": 0.15,
                "tournament_size": 3,
                "elite_size": 4,
                "stagnation_generations": 45,
                "seed": seed,
                "initialization": "random",
            }
            rows.append(
                _row(
                    algorithm="genetic_algorithm",
                    objective_metric=objective,
                    repetition=repetition,
                    algorithm_seed=seed,
                    runtime_sec=1.0 + repetition / 100,
                    objective_value=ga_values[repetition - 1],
                    empty_distance_km=8,
                    trip_count=3,
                    generations_executed=100,
                    fitness_evaluation_requests=8000,
                    unique_chromosomes_evaluated=7000,
                    early_stopped=True,
                    algorithm_config_json=json.dumps(
                        config, sort_keys=True, separators=(",", ":")
                    ),
                )
            )
    return rows


def _write_rows(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=RESULT_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def test_wilcoxon_matches_scipy_direct_call() -> None:
    values = [1.0, 2.0, -3.0, 0.0, 2.0, -1.0]
    expected = stats.wilcoxon(
        values,
        zero_method="wilcox",
        correction=False,
        alternative="two-sided",
        method="auto",
    )

    result = wilcoxon_signed_rank(values)

    assert result["statistic"] == pytest.approx(expected.statistic)
    assert result["p_value_two_sided"] == pytest.approx(expected.pvalue)


def test_wilcoxon_handles_ties_and_zeros() -> None:
    result = wilcoxon_signed_rank([0.0, 1.0, 1.0, -1.0, -1.0])

    assert result["n_nonzero"] == 4
    assert result["p_value_two_sided"] == pytest.approx(1.0)
    assert result["rank_biserial"] == pytest.approx(0.0)


def test_wilcoxon_effect_direction_is_positive_when_ga_is_better() -> None:
    result = wilcoxon_signed_rank([1.0, 2.0, 3.0, 4.0])

    assert result["n_nonzero"] == 4
    assert result["rank_biserial"] == 1.0
    assert 0.0 <= result["p_value_two_sided"] <= 1.0


def test_wilcoxon_handles_all_zero_differences() -> None:
    result = wilcoxon_signed_rank([0.0, 0.0])

    assert result["n_nonzero"] == 0
    assert result["p_value_two_sided"] == 1.0


def test_holm_adjustment_is_monotonic_in_sorted_p_values() -> None:
    assert holm_adjust([0.01, 0.04, 0.02]) == pytest.approx(
        [0.03, 0.04, 0.04]
    )


def test_final_analysis_rejects_incomplete_30_repetitions(tmp_path) -> None:
    path = tmp_path / "raw.csv"
    _write_rows(path, _synthetic_rows(repetitions=2))

    with pytest.raises(AnalysisValidationError, match="oczekiwano 30"):
        analyze_results(path, tmp_path / "analysis", bootstrap_samples=100)


def test_analysis_rejects_duplicate_seed(tmp_path) -> None:
    rows = _synthetic_rows(repetitions=3)
    ga_rows = [row for row in rows if row["algorithm"] == "genetic_algorithm"]
    duplicated_seed = ga_rows[0]["algorithm_seed"]
    config = json.loads(ga_rows[1]["algorithm_config_json"])
    config["seed"] = int(duplicated_seed)
    ga_rows[1]["algorithm_seed"] = duplicated_seed
    ga_rows[1]["algorithm_config_json"] = json.dumps(
        config, sort_keys=True, separators=(",", ":")
    )
    path = tmp_path / "raw.csv"
    _write_rows(path, rows)

    with pytest.raises(AnalysisValidationError, match="zduplikowany seed"):
        analyze_results(
            path,
            tmp_path / "analysis",
            expected_ga_repetitions=3,
            bootstrap_samples=100,
        )


def test_analysis_rejects_mixed_ga_configurations(tmp_path) -> None:
    rows = _synthetic_rows(repetitions=3)
    target = next(row for row in rows if row["algorithm"] == "genetic_algorithm")
    config = json.loads(target["algorithm_config_json"])
    config["mutation_rate"] = 0.3
    target["algorithm_config_json"] = json.dumps(
        config, sort_keys=True, separators=(",", ":")
    )
    path = tmp_path / "raw.csv"
    _write_rows(path, rows)

    with pytest.raises(AnalysisValidationError, match="różne konfiguracje"):
        analyze_results(
            path,
            tmp_path / "analysis",
            expected_ga_repetitions=3,
            bootstrap_samples=100,
        )


def test_ga_is_aggregated_by_median_before_pairing(tmp_path) -> None:
    path = tmp_path / "raw.csv"
    _write_rows(path, _synthetic_rows(repetitions=3, ga_values=[10, 20, 90]))

    summary = analyze_results(
        path,
        tmp_path / "analysis",
        expected_ga_repetitions=3,
        bootstrap_samples=100,
    )

    with (tmp_path / "analysis" / "paired_scenario_results.csv").open(
        "r", encoding="utf-8", newline=""
    ) as handle:
        paired = list(csv.DictReader(handle))
    assert {float(row["ga_median_value"]) for row in paired} == {20.0}
    assert summary["paired_scenarios"] == 2
    assert summary["is_final_analysis"] is True


def test_analysis_generates_all_tables_and_plots(tmp_path) -> None:
    path = tmp_path / "raw.csv"
    _write_rows(path, _synthetic_rows(repetitions=30))

    summary = analyze_results(
        path,
        tmp_path / "analysis",
        bootstrap_samples=100,
    )

    expected = {
        "analysis_report.md",
        "paired_scenario_results.csv",
        "statistical_summary.json",
        "overall_comparison.csv",
        "factor_comparisons.csv",
        "runtime_summary.csv",
        "feasibility_summary.csv",
        "improvement_overall.png",
        "improvement_by_size.png",
        "improvement_by_distribution.png",
        "improvement_by_constraints.png",
        "runtime_by_size.png",
        "feasibility_rates.png",
    }
    assert expected <= {path.name for path in (tmp_path / "analysis").iterdir()}
    assert summary["is_final_analysis"] is True
    assert all((tmp_path / "analysis" / name).stat().st_size > 0 for name in expected)
