from __future__ import annotations

import csv
import json
from collections import defaultdict
from math import erfc, sqrt
from pathlib import Path
from typing import Any, Iterable

import numpy as np


PAIRED_FIELDS = (
    "scenario",
    "objective_metric",
    "size",
    "spatial_distribution",
    "constraint_profile",
    "nn_value",
    "ga_median_value",
    "difference_nn_minus_ga",
    "improvement_percent",
    "nn_feasible",
    "ga_feasible_runs",
    "ga_total_runs",
)


def _as_bool(value: str) -> bool:
    return value.strip().lower() in {"true", "1", "yes"}


def _average_ranks(values: np.ndarray) -> np.ndarray:
    order = np.argsort(values, kind="mergesort")
    ranks = np.empty(len(values), dtype=float)
    index = 0
    while index < len(values):
        end = index + 1
        while end < len(values) and values[order[end]] == values[order[index]]:
            end += 1
        average = (index + 1 + end) / 2.0
        ranks[order[index:end]] = average
        index = end
    return ranks


def wilcoxon_signed_rank(differences: Iterable[float]) -> dict[str, float | int]:
    values = np.asarray(tuple(differences), dtype=float)
    values = values[np.abs(values) > 1e-12]
    if len(values) == 0:
        return {
            "n_nonzero": 0,
            "w_plus": 0.0,
            "w_minus": 0.0,
            "statistic": 0.0,
            "z": 0.0,
            "p_value_two_sided": 1.0,
            "rank_biserial": 0.0,
        }
    absolute = np.abs(values)
    ranks = _average_ranks(absolute)
    w_plus = float(ranks[values > 0].sum())
    w_minus = float(ranks[values < 0].sum())
    n = len(values)
    mean = n * (n + 1) / 4.0
    _, tie_counts = np.unique(absolute, return_counts=True)
    tie_correction = float(sum(count**3 - count for count in tie_counts)) / 48.0
    variance = n * (n + 1) * (2 * n + 1) / 24.0 - tie_correction
    if variance <= 0:
        z = 0.0
        p_value = 1.0
    else:
        delta = w_plus - mean
        continuity = 0.5 if delta > 0 else -0.5 if delta < 0 else 0.0
        z = (delta - continuity) / sqrt(variance)
        p_value = erfc(abs(z) / sqrt(2.0))
    rank_total = w_plus + w_minus
    effect = (w_plus - w_minus) / rank_total if rank_total else 0.0
    return {
        "n_nonzero": n,
        "w_plus": w_plus,
        "w_minus": w_minus,
        "statistic": min(w_plus, w_minus),
        "z": z,
        "p_value_two_sided": p_value,
        "rank_biserial": effect,
    }


def _bootstrap_median_ci(
    values: np.ndarray,
    *,
    seed: int,
    samples: int,
) -> tuple[float, float]:
    if len(values) == 0:
        return float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(values), size=(samples, len(values)))
    medians = np.median(values[indices], axis=1)
    low, high = np.quantile(medians, [0.025, 0.975])
    return float(low), float(high)


def _comparison_summary(
    paired_rows: list[dict[str, Any]],
    *,
    label: str,
    seed: int,
    bootstrap_samples: int,
) -> dict[str, Any]:
    differences = np.asarray(
        [float(row["difference_nn_minus_ga"]) for row in paired_rows],
        dtype=float,
    )
    if len(differences) == 0:
        return {"group": label, "n_pairs": 0}
    q1, median, q3 = np.quantile(differences, [0.25, 0.5, 0.75])
    ci_low, ci_high = _bootstrap_median_ci(
        differences, seed=seed, samples=bootstrap_samples
    )
    return {
        "group": label,
        "n_pairs": len(differences),
        "median_difference_nn_minus_ga": float(median),
        "q1_difference": float(q1),
        "q3_difference": float(q3),
        "iqr_difference": float(q3 - q1),
        "median_difference_ci95": [ci_low, ci_high],
        "positive_difference_favors": "genetic_algorithm",
        "wilcoxon": wilcoxon_signed_rank(differences),
    }


def analyze_results(
    raw_results_csv: str | Path,
    output_directory: str | Path,
    *,
    bootstrap_seed: int = 20260828,
    bootstrap_samples: int = 10_000,
) -> dict[str, Any]:
    if bootstrap_samples < 100:
        raise ValueError("Bootstrap wymaga co najmniej 100 próbek.")
    input_path = Path(raw_results_csv)
    with input_path.open("r", encoding="utf-8", newline="") as handle:
        raw_rows = list(csv.DictReader(handle))
    if not raw_rows:
        raise ValueError("Plik wyników jest pusty.")

    grouped: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in raw_rows:
        grouped[(row["scenario"], row["objective_metric"])].append(row)

    paired_rows: list[dict[str, Any]] = []
    skipped_pairs: list[dict[str, str]] = []
    for (scenario, objective), rows in sorted(grouped.items()):
        nn_rows = [row for row in rows if row["algorithm"] == "nearest_neighbor"]
        ga_rows = [row for row in rows if row["algorithm"] == "genetic_algorithm"]
        if len(nn_rows) != 1 or not ga_rows:
            skipped_pairs.append(
                {
                    "scenario": scenario,
                    "objective_metric": objective,
                    "reason": "wymagany dokładnie jeden NN i co najmniej jeden GA",
                }
            )
            continue
        nn_row = nn_rows[0]
        feasible_ga = [row for row in ga_rows if _as_bool(row["feasible"])]
        if not _as_bool(nn_row["feasible"]) or not feasible_ga:
            skipped_pairs.append(
                {
                    "scenario": scenario,
                    "objective_metric": objective,
                    "reason": "brak wykonalnej pary do porównania celu",
                }
            )
            continue
        nn_value = float(nn_row["objective_value"])
        ga_median = float(
            np.median([float(row["objective_value"]) for row in feasible_ga])
        )
        difference = nn_value - ga_median
        improvement = difference / nn_value * 100.0 if nn_value != 0 else 0.0
        paired_rows.append(
            {
                "scenario": scenario,
                "objective_metric": objective,
                "size": nn_row["size"],
                "spatial_distribution": nn_row["spatial_distribution"],
                "constraint_profile": nn_row["constraint_profile"],
                "nn_value": nn_value,
                "ga_median_value": ga_median,
                "difference_nn_minus_ga": difference,
                "improvement_percent": improvement,
                "nn_feasible": True,
                "ga_feasible_runs": len(feasible_ga),
                "ga_total_runs": len(ga_rows),
            }
        )

    output_root = Path(output_directory)
    output_root.mkdir(parents=True, exist_ok=True)
    paired_path = output_root / "paired_scenario_results.csv"
    with paired_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=PAIRED_FIELDS, lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(paired_rows)

    feasibility_counts: dict[tuple[str, str], list[bool]] = defaultdict(list)
    for row in raw_rows:
        feasibility_counts[(row["objective_metric"], row["algorithm"])].append(
            _as_bool(row["feasible"])
        )
    feasibility = [
        {
            "objective_metric": objective,
            "algorithm": algorithm,
            "feasible_runs": sum(values),
            "total_runs": len(values),
            "feasibility_rate": sum(values) / len(values),
        }
        for (objective, algorithm), values in sorted(feasibility_counts.items())
    ]

    comparisons: list[dict[str, Any]] = []
    for objective in sorted({row["objective_metric"] for row in paired_rows}):
        objective_rows = [
            row for row in paired_rows if row["objective_metric"] == objective
        ]
        comparisons.append(
            _comparison_summary(
                objective_rows,
                label=f"{objective}:overall",
                seed=bootstrap_seed,
                bootstrap_samples=bootstrap_samples,
            )
        )
        for factor in ("size", "spatial_distribution", "constraint_profile"):
            values = sorted({str(row[factor]) for row in objective_rows})
            for value in values:
                subset = [row for row in objective_rows if str(row[factor]) == value]
                comparisons.append(
                    _comparison_summary(
                        subset,
                        label=f"{objective}:{factor}={value}",
                        seed=bootstrap_seed,
                        bootstrap_samples=bootstrap_samples,
                    )
                )

    summary = {
        "analysis_unit": "scenario",
        "ga_aggregation_before_pairing": "median of feasible independent runs",
        "pseudoreplication_avoided": True,
        "difference_definition": "nearest_neighbor - genetic_algorithm_median",
        "bootstrap_seed": bootstrap_seed,
        "bootstrap_samples": bootstrap_samples,
        "paired_scenarios": len(paired_rows),
        "skipped_pairs": skipped_pairs,
        "feasibility": feasibility,
        "comparisons": comparisons,
    }
    summary_path = output_root / "statistical_summary.json"
    with summary_path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return summary
