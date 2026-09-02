from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

import matplotlib
import numpy as np
from scipy import stats

matplotlib.use("Agg")
import matplotlib.pyplot as plt


class AnalysisValidationError(ValueError):
    """Surowe wyniki nie spełniają warunków analizy końcowej."""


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
    "nn_runtime_sec",
    "ga_median_runtime_sec",
    "nn_feasible",
    "ga_feasible_runs",
    "ga_total_runs",
    "ga_feasibility_rate",
    "nn_empty_distance_km",
    "ga_median_empty_distance_km",
    "nn_trip_count",
    "ga_median_trip_count",
)


def _as_bool(value: str) -> bool:
    return value.strip().lower() in {"true", "1", "yes"}


def _write_csv(path: Path, fields: Iterable[str], rows: Iterable[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=tuple(fields), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


def _canonical_ga_config(row: dict[str, str]) -> str:
    try:
        config = json.loads(row["algorithm_config_json"])
    except (KeyError, json.JSONDecodeError) as error:
        raise AnalysisValidationError(
            f"{row.get('scenario', '?')}: niepoprawny algorithm_config_json"
        ) from error
    if not isinstance(config, dict):
        raise AnalysisValidationError("Konfiguracja GA musi być obiektem JSON.")
    seed = config.pop("seed", None)
    if str(seed) != row.get("algorithm_seed", ""):
        raise AnalysisValidationError(
            f"{row.get('scenario', '?')}: seed konfiguracji GA nie zgadza się "
            "z algorithm_seed."
        )
    return json.dumps(config, sort_keys=True, separators=(",", ":"))


def _validate_completeness(
    rows: list[dict[str, str]],
    *,
    expected_ga_repetitions: int,
    allow_incomplete: bool,
) -> list[str]:
    if expected_ga_repetitions < 1:
        raise ValueError("Oczekiwana liczba powtórzeń GA musi być dodatnia.")
    warnings: list[str] = []
    grouped: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[(row["scenario"], row["objective_metric"])].append(row)

    objectives = {objective for _, objective in grouped}
    expected_objectives = {"total_distance", "makespan"}
    if objectives != expected_objectives:
        message = (
            "Analiza wymaga obu celów total_distance i makespan; "
            f"otrzymano {sorted(objectives)}."
        )
        if allow_incomplete:
            warnings.append(message)
        else:
            raise AnalysisValidationError(message)

    scenario_sets = {
        objective: {scenario for scenario, metric in grouped if metric == objective}
        for objective in objectives
    }
    if len({frozenset(values) for values in scenario_sets.values()}) > 1:
        message = "Zbiory scenariuszy dla obu celów nie są identyczne."
        if allow_incomplete:
            warnings.append(message)
        else:
            raise AnalysisValidationError(message)

    for (scenario, objective), group_rows in sorted(grouped.items()):
        nn_rows = [row for row in group_rows if row["algorithm"] == "nearest_neighbor"]
        ga_rows = [row for row in group_rows if row["algorithm"] == "genetic_algorithm"]
        unknown = [
            row["algorithm"]
            for row in group_rows
            if row["algorithm"] not in {"nearest_neighbor", "genetic_algorithm"}
        ]
        if unknown:
            raise AnalysisValidationError(
                f"{scenario}/{objective}: nieznane algorytmy {sorted(set(unknown))}."
            )
        if len(nn_rows) != 1:
            raise AnalysisValidationError(
                f"{scenario}/{objective}: oczekiwano dokładnie jednego wyniku NN, "
                f"otrzymano {len(nn_rows)}."
            )
        if len(ga_rows) != expected_ga_repetitions:
            message = (
                f"{scenario}/{objective}: oczekiwano {expected_ga_repetitions} "
                f"wyników GA, otrzymano {len(ga_rows)}."
            )
            if allow_incomplete and ga_rows:
                warnings.append(message)
            else:
                raise AnalysisValidationError(message)

        repetitions = [int(row["repetition"]) for row in ga_rows]
        if len(repetitions) != len(set(repetitions)):
            raise AnalysisValidationError(
                f"{scenario}/{objective}: zduplikowane numery powtórzeń GA."
            )
        if not allow_incomplete and set(repetitions) != set(
            range(1, expected_ga_repetitions + 1)
        ):
            raise AnalysisValidationError(
                f"{scenario}/{objective}: niekompletny zbiór numerów powtórzeń GA."
            )

        seeds = [row.get("algorithm_seed", "") for row in ga_rows]
        if any(not seed for seed in seeds):
            raise AnalysisValidationError(
                f"{scenario}/{objective}: brak seeda uruchomienia GA."
            )
        if len(seeds) != len(set(seeds)):
            raise AnalysisValidationError(
                f"{scenario}/{objective}: zduplikowany seed uruchomienia GA."
            )
        configs = {_canonical_ga_config(row) for row in ga_rows}
        if len(configs) != 1:
            raise AnalysisValidationError(
                f"{scenario}/{objective}: różne konfiguracje GA w jednej grupie."
            )
    return warnings


def wilcoxon_signed_rank(differences: Iterable[float]) -> dict[str, float | int]:
    values = np.asarray(tuple(differences), dtype=float)
    nonzero = values[np.abs(values) > 1e-12]
    if len(nonzero) == 0:
        return {
            "n_nonzero": 0,
            "w_plus": 0.0,
            "w_minus": 0.0,
            "statistic": 0.0,
            "p_value_two_sided": 1.0,
            "rank_biserial": 0.0,
        }
    result = stats.wilcoxon(
        values,
        zero_method="wilcox",
        correction=False,
        alternative="two-sided",
        method="auto",
    )
    ranks = stats.rankdata(np.abs(nonzero), method="average")
    w_plus = float(ranks[nonzero > 0].sum())
    w_minus = float(ranks[nonzero < 0].sum())
    rank_total = w_plus + w_minus
    return {
        "n_nonzero": len(nonzero),
        "w_plus": w_plus,
        "w_minus": w_minus,
        "statistic": float(result.statistic),
        "p_value_two_sided": float(result.pvalue),
        "rank_biserial": (
            (w_plus - w_minus) / rank_total if rank_total else 0.0
        ),
    }


def holm_adjust(p_values: Iterable[float]) -> list[float]:
    values = [float(value) for value in p_values]
    if not values:
        return []
    order = sorted(range(len(values)), key=values.__getitem__)
    adjusted = [0.0] * len(values)
    running = 0.0
    count = len(values)
    for rank, index in enumerate(order):
        candidate = min(1.0, (count - rank) * values[index])
        running = max(running, candidate)
        adjusted[index] = running
    return adjusted


def _bootstrap_median_ci(
    values: np.ndarray,
    *,
    seed: int,
    samples: int,
) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(values), size=(samples, len(values)))
    medians = np.median(values[indices], axis=1)
    low, high = np.quantile(medians, [0.025, 0.975])
    return float(low), float(high)


def _paired_rows(raw_rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in raw_rows:
        grouped[(row["scenario"], row["objective_metric"])].append(row)
    paired: list[dict[str, Any]] = []
    for (scenario, objective), rows in sorted(grouped.items()):
        nn = next(row for row in rows if row["algorithm"] == "nearest_neighbor")
        ga = [row for row in rows if row["algorithm"] == "genetic_algorithm"]
        nn_value = float(nn["objective_value"])
        ga_value = float(np.median([float(row["objective_value"]) for row in ga]))
        difference = nn_value - ga_value
        paired.append(
            {
                "scenario": scenario,
                "objective_metric": objective,
                "size": int(nn["size"]),
                "spatial_distribution": nn["spatial_distribution"],
                "constraint_profile": nn["constraint_profile"],
                "nn_value": nn_value,
                "ga_median_value": ga_value,
                "difference_nn_minus_ga": difference,
                "improvement_percent": (
                    difference / nn_value * 100.0 if nn_value else 0.0
                ),
                "nn_runtime_sec": float(nn["runtime_sec"]),
                "ga_median_runtime_sec": float(
                    np.median([float(row["runtime_sec"]) for row in ga])
                ),
                "nn_feasible": _as_bool(nn["feasible"]),
                "ga_feasible_runs": sum(_as_bool(row["feasible"]) for row in ga),
                "ga_total_runs": len(ga),
                "ga_feasibility_rate": (
                    sum(_as_bool(row["feasible"]) for row in ga) / len(ga)
                ),
                "nn_empty_distance_km": float(nn["empty_distance_km"]),
                "ga_median_empty_distance_km": float(
                    np.median([float(row["empty_distance_km"]) for row in ga])
                ),
                "nn_trip_count": int(nn["trip_count"]),
                "ga_median_trip_count": float(
                    np.median([int(row["trip_count"]) for row in ga])
                ),
            }
        )
    return paired


def _comparison_summary(
    rows: list[dict[str, Any]],
    *,
    objective: str,
    group: str,
    seed: int,
    bootstrap_samples: int,
) -> dict[str, Any]:
    differences = np.asarray(
        [float(row["difference_nn_minus_ga"]) for row in rows], dtype=float
    )
    improvements = np.asarray(
        [float(row["improvement_percent"]) for row in rows], dtype=float
    )
    q1, median, q3 = np.quantile(differences, [0.25, 0.5, 0.75])
    ci_low, ci_high = _bootstrap_median_ci(
        differences, seed=seed, samples=bootstrap_samples
    )
    nn_runtime = float(np.median([row["nn_runtime_sec"] for row in rows]))
    ga_runtime = float(np.median([row["ga_median_runtime_sec"] for row in rows]))
    wilcoxon = wilcoxon_signed_rank(differences)
    return {
        "objective_metric": objective,
        "group": group,
        "n_pairs": len(rows),
        "median_nn": float(np.median([row["nn_value"] for row in rows])),
        "median_ga": float(np.median([row["ga_median_value"] for row in rows])),
        "median_difference_nn_minus_ga": float(median),
        "q1_difference": float(q1),
        "q3_difference": float(q3),
        "iqr_difference": float(q3 - q1),
        "median_improvement_percent": float(np.median(improvements)),
        "median_difference_ci95_low": ci_low,
        "median_difference_ci95_high": ci_high,
        "wilcoxon_statistic": wilcoxon["statistic"],
        "p_value_raw": wilcoxon["p_value_two_sided"],
        "p_value_holm": None,
        "rank_biserial": wilcoxon["rank_biserial"],
        "median_runtime_nn_sec": nn_runtime,
        "median_runtime_ga_sec": ga_runtime,
        "runtime_ratio_ga_to_nn": ga_runtime / nn_runtime if nn_runtime else None,
        "nn_feasibility_rate": float(
            np.mean([bool(row["nn_feasible"]) for row in rows])
        ),
        "ga_feasibility_rate": float(
            np.mean([row["ga_feasibility_rate"] for row in rows])
        ),
        "median_empty_distance_nn_km": float(
            np.median([row["nn_empty_distance_km"] for row in rows])
        ),
        "median_empty_distance_ga_km": float(
            np.median([row["ga_median_empty_distance_km"] for row in rows])
        ),
        "median_trip_count_nn": float(
            np.median([row["nn_trip_count"] for row in rows])
        ),
        "median_trip_count_ga": float(
            np.median([row["ga_median_trip_count"] for row in rows])
        ),
        "positive_difference_favors": "genetic_algorithm",
    }


def _apply_holm(rows: list[dict[str, Any]]) -> None:
    adjusted = holm_adjust(row["p_value_raw"] for row in rows)
    for row, value in zip(rows, adjusted):
        row["p_value_holm"] = value


def _runtime_rows(raw_rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for scope, size in [("overall", None)] + [
        ("size", value) for value in sorted({int(row["size"]) for row in raw_rows})
    ]:
        scoped = raw_rows if size is None else [row for row in raw_rows if int(row["size"]) == size]
        for objective in sorted({row["objective_metric"] for row in scoped}):
            for algorithm in ("nearest_neighbor", "genetic_algorithm"):
                values = [
                    float(row["runtime_sec"])
                    for row in scoped
                    if row["objective_metric"] == objective
                    and row["algorithm"] == algorithm
                ]
                if not values:
                    continue
                q1, median, q3 = np.quantile(values, [0.25, 0.5, 0.75])
                output.append(
                    {
                        "scope": scope,
                        "size": "" if size is None else size,
                        "objective_metric": objective,
                        "algorithm": algorithm,
                        "runs": len(values),
                        "median_runtime_sec": float(median),
                        "q1_runtime_sec": float(q1),
                        "q3_runtime_sec": float(q3),
                    }
                )
    return output


def _feasibility_rows(raw_rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    output = []
    for objective in sorted({row["objective_metric"] for row in raw_rows}):
        for algorithm in ("nearest_neighbor", "genetic_algorithm"):
            values = [
                _as_bool(row["feasible"])
                for row in raw_rows
                if row["objective_metric"] == objective
                and row["algorithm"] == algorithm
            ]
            if values:
                output.append(
                    {
                        "objective_metric": objective,
                        "algorithm": algorithm,
                        "feasible_runs": sum(values),
                        "total_runs": len(values),
                        "feasibility_rate": sum(values) / len(values),
                    }
                )
    return output


def _plot_objective_label(objective: str) -> str:
    return {
        "makespan": "czas zakończenia (makespan)",
        "total_distance": "łączny dystans",
    }.get(objective, objective)


def _plot_level_label(factor: str, level: str) -> str:
    translations = {
        "spatial_distribution": {
            "clustered": "skupiony",
            "uniform": "równomierny",
        },
        "constraint_profile": {
            "normal": "standardowy",
            "tight": "zaostrzony",
        },
    }
    return translations.get(factor, {}).get(level, level)


def _plot_factor_improvement(
    paired: list[dict[str, Any]],
    factor: str,
    factor_label: str,
    path: Path,
    diagnostic: bool,
) -> None:
    objectives = sorted({row["objective_metric"] for row in paired})
    fig, axes = plt.subplots(
        1, len(objectives), figsize=(7 * len(objectives), 5), squeeze=False
    )
    for axis, objective in zip(axes[0], objectives):
        objective_rows = [row for row in paired if row["objective_metric"] == objective]
        levels = sorted({str(row[factor]) for row in objective_rows})
        values = [
            [row["improvement_percent"] for row in objective_rows if str(row[factor]) == level]
            for level in levels
        ]
        displayed_levels = [_plot_level_label(factor, level) for level in levels]
        axis.boxplot(values, tick_labels=displayed_levels)
        axis.axhline(0.0, color="black", linewidth=0.8)
        axis.set_xlabel(factor_label)
        axis.set_ylabel("poprawa GA względem NN [%]")
        axis.set_title(f"Cel: {_plot_objective_label(objective)}")
        axis.grid(True, axis="y", alpha=0.3)
    prefix = "DIAGNOSTYCZNE — " if diagnostic else ""
    fig.suptitle(f"{prefix}Poprawa według: {factor_label}")
    fig.tight_layout()
    fig.savefig(path, dpi=240)
    plt.close(fig)


def _write_plots(
    paired: list[dict[str, Any]],
    runtime_rows: list[dict[str, Any]],
    feasibility_rows: list[dict[str, Any]],
    output_root: Path,
    diagnostic: bool,
) -> list[Path]:
    prefix = "DIAGNOSTYCZNE — " if diagnostic else ""
    objectives = sorted({row["objective_metric"] for row in paired})
    improvement_path = output_root / "improvement_overall.png"
    fig, axes = plt.subplots(
        1, len(objectives), figsize=(6 * len(objectives), 5), squeeze=False
    )
    for axis, objective in zip(axes[0], objectives):
        values = [
            row["improvement_percent"]
            for row in paired
            if row["objective_metric"] == objective
        ]
        axis.boxplot([values], tick_labels=[_plot_objective_label(objective)])
        axis.axhline(0.0, color="black", linewidth=0.8)
        axis.set_ylabel("poprawa GA względem NN [%]")
        axis.grid(True, axis="y", alpha=0.3)
    fig.suptitle(f"{prefix}Ogólna poprawa algorytmu genetycznego")
    fig.tight_layout()
    fig.savefig(improvement_path, dpi=240)
    plt.close(fig)

    factor_paths = [
        ("size", "rozmiar instancji [liczba dostaw]", "improvement_by_size.png"),
        (
            "spatial_distribution",
            "rozkład przestrzenny",
            "improvement_by_distribution.png",
        ),
        (
            "constraint_profile",
            "profil ograniczeń",
            "improvement_by_constraints.png",
        ),
    ]
    created = [improvement_path]
    for factor, label, filename in factor_paths:
        path = output_root / filename
        _plot_factor_improvement(paired, factor, label, path, diagnostic)
        created.append(path)

    runtime_path = output_root / "runtime_by_size.png"
    sizes = sorted(
        {int(row["size"]) for row in runtime_rows if row["scope"] == "size"}
    )
    fig, axes = plt.subplots(
        1, len(objectives), figsize=(7 * len(objectives), 5), squeeze=False
    )
    width = 0.36
    for axis, objective in zip(axes[0], objectives):
        positions = np.arange(len(sizes))
        for offset, algorithm, label in [
            (-width / 2, "nearest_neighbor", "NN"),
            (width / 2, "genetic_algorithm", "GA"),
        ]:
            values = []
            for size in sizes:
                match = next(
                    (
                        row
                        for row in runtime_rows
                        if row["scope"] == "size"
                        and int(row["size"]) == size
                        and row["objective_metric"] == objective
                        and row["algorithm"] == algorithm
                    ),
                    None,
                )
                values.append(
                    np.nan if match is None else match["median_runtime_sec"]
                )
            axis.bar(positions + offset, values, width, label=label)
        axis.set_xticks(positions, [str(size) for size in sizes])
        axis.set_xlabel("liczba dostaw")
        axis.set_ylabel("mediana czasu obliczeń [s]")
        axis.set_title(f"Cel: {_plot_objective_label(objective)}")
        axis.legend()
        axis.grid(True, axis="y", alpha=0.3)
    fig.suptitle(f"{prefix}Czas obliczeń według rozmiaru instancji")
    fig.tight_layout()
    fig.savefig(runtime_path, dpi=240)
    plt.close(fig)
    created.append(runtime_path)

    feasibility_path = output_root / "feasibility_rates.png"
    fig, axes = plt.subplots(
        1, len(objectives), figsize=(6 * len(objectives), 5), squeeze=False
    )
    for axis, objective in zip(axes[0], objectives):
        rows = [row for row in feasibility_rows if row["objective_metric"] == objective]
        labels = ["NN" if row["algorithm"] == "nearest_neighbor" else "GA" for row in rows]
        values = [100.0 * row["feasibility_rate"] for row in rows]
        axis.bar(labels, values, color=["#4472C4", "#70AD47"][: len(values)])
        axis.set_ylim(0, 105)
        axis.set_ylabel("wykonalne uruchomienia [%]")
        axis.set_title(f"Cel: {_plot_objective_label(objective)}")
        axis.grid(True, axis="y", alpha=0.3)
    fig.suptitle(f"{prefix}Wykonalność rozwiązań")
    fig.tight_layout()
    fig.savefig(feasibility_path, dpi=240)
    plt.close(fig)
    created.append(feasibility_path)
    return created


def _write_report(
    path: Path,
    *,
    diagnostic: bool,
    expected_ga_repetitions: int,
    warnings: list[str],
    overall: list[dict[str, Any]],
    factor_rows: list[dict[str, Any]],
    artifacts: list[str],
) -> None:
    status = "DIAGNOSTYCZNY — DANE NIEPEŁNE" if diagnostic else "KOMPLETNY"
    lines = [
        "# Automatyczny raport techniczny analizy",
        "",
        f"**Status:** {status}",
        "",
        f"Oczekiwana liczba uruchomień GA na scenariusz i cel: {expected_ga_repetitions}.",
        "Jednostką analizy jest scenariusz; GA jest najpierw agregowany medianą.",
        "",
        "## Wyniki ogólne",
        "",
        "| Cel | Pary | Mediana NN | Mediana GA | Mediana różnicy | Poprawa [%] | p Holm | Efekt |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in overall:
        lines.append(
            f"| {row['objective_metric']} | {row['n_pairs']} | "
            f"{row['median_nn']:.4f} | {row['median_ga']:.4f} | "
            f"{row['median_difference_nn_minus_ga']:.4f} | "
            f"{row['median_improvement_percent']:.2f} | "
            f"{row['p_value_holm']:.6g} | {row['rank_biserial']:.3f} |"
        )
    lines.extend(
        [
            "",
            "## Analizy eksploracyjne",
            "",
            f"Wygenerowano {len(factor_rows)} porównań według rozmiaru, rozkładu "
            "i profilu ograniczeń. Ich p-value skorygowano metodą Holma w rodzinach "
            "cel–czynnik.",
            "",
            "## Ostrzeżenia",
            "",
        ]
    )
    if warnings:
        lines.extend(f"- {warning}" for warning in warnings)
    else:
        lines.append("- Brak ostrzeżeń o kompletności danych.")
    lines.extend(["", "## Artefakty", ""])
    lines.extend(f"- `{artifact}`" for artifact in artifacts)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def analyze_results(
    raw_results_csv: str | Path,
    output_directory: str | Path,
    *,
    bootstrap_seed: int = 20260828,
    bootstrap_samples: int = 10_000,
    expected_ga_repetitions: int = 30,
    allow_incomplete: bool = False,
) -> dict[str, Any]:
    if bootstrap_samples < 100:
        raise ValueError("Bootstrap wymaga co najmniej 100 próbek.")
    input_path = Path(raw_results_csv)
    with input_path.open("r", encoding="utf-8", newline="") as handle:
        raw_rows = list(csv.DictReader(handle))
    if not raw_rows:
        raise ValueError("Plik wyników jest pusty.")
    warnings = _validate_completeness(
        raw_rows,
        expected_ga_repetitions=expected_ga_repetitions,
        allow_incomplete=allow_incomplete,
    )
    diagnostic = bool(warnings) or allow_incomplete
    if diagnostic:
        warnings.insert(
            0,
            "Analiza wykonana z --allow-incomplete ma charakter wyłącznie diagnostyczny.",
        )

    paired = _paired_rows(raw_rows)
    output_root = Path(output_directory)
    output_root.mkdir(parents=True, exist_ok=True)
    paired_path = output_root / "paired_scenario_results.csv"
    _write_csv(paired_path, PAIRED_FIELDS, paired)

    objectives = sorted({row["objective_metric"] for row in paired})
    overall = [
        _comparison_summary(
            [row for row in paired if row["objective_metric"] == objective],
            objective=objective,
            group="overall",
            seed=bootstrap_seed,
            bootstrap_samples=bootstrap_samples,
        )
        for objective in objectives
    ]
    _apply_holm(overall)

    factor_rows: list[dict[str, Any]] = []
    for objective in objectives:
        objective_rows = [row for row in paired if row["objective_metric"] == objective]
        for factor in ("size", "spatial_distribution", "constraint_profile"):
            family: list[dict[str, Any]] = []
            for level in sorted({str(row[factor]) for row in objective_rows}):
                subset = [
                    row for row in objective_rows if str(row[factor]) == level
                ]
                result = _comparison_summary(
                    subset,
                    objective=objective,
                    group=f"{factor}={level}",
                    seed=bootstrap_seed,
                    bootstrap_samples=bootstrap_samples,
                )
                result["factor"] = factor
                result["level"] = level
                result["analysis_type"] = "exploratory"
                result["holm_family"] = f"{objective}:{factor}"
                family.append(result)
            _apply_holm(family)
            factor_rows.extend(family)

    runtime_rows = _runtime_rows(raw_rows)
    feasibility_rows = _feasibility_rows(raw_rows)
    overall_path = output_root / "overall_comparison.csv"
    factor_path = output_root / "factor_comparisons.csv"
    runtime_path = output_root / "runtime_summary.csv"
    feasibility_path = output_root / "feasibility_summary.csv"
    _write_csv(overall_path, overall[0].keys(), overall)
    _write_csv(factor_path, factor_rows[0].keys(), factor_rows)
    _write_csv(runtime_path, runtime_rows[0].keys(), runtime_rows)
    _write_csv(feasibility_path, feasibility_rows[0].keys(), feasibility_rows)
    plot_paths = _write_plots(
        paired, runtime_rows, feasibility_rows, output_root, diagnostic
    )

    artifact_names = [
        paired_path.name,
        overall_path.name,
        factor_path.name,
        runtime_path.name,
        feasibility_path.name,
        *(path.name for path in plot_paths),
        "statistical_summary.json",
        "analysis_report.md",
    ]
    summary = {
        "analysis_status": "diagnostic_incomplete" if diagnostic else "complete",
        "is_final_analysis": not diagnostic,
        "analysis_unit": "scenario",
        "expected_ga_repetitions": expected_ga_repetitions,
        "ga_aggregation_before_pairing": "median of all independent runs",
        "pseudoreplication_avoided": True,
        "difference_definition": "nearest_neighbor - genetic_algorithm_median",
        "bootstrap_seed": bootstrap_seed,
        "bootstrap_samples": bootstrap_samples,
        "paired_scenarios": len(paired),
        "warnings": warnings,
        "overall_comparisons": overall,
        "exploratory_factor_comparisons": factor_rows,
        "runtime": runtime_rows,
        "feasibility": feasibility_rows,
        "artifacts": artifact_names,
    }
    summary_path = output_root / "statistical_summary.json"
    with summary_path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    report_path = output_root / "analysis_report.md"
    _write_report(
        report_path,
        diagnostic=diagnostic,
        expected_ga_repetitions=expected_ga_repetitions,
        warnings=warnings,
        overall=overall,
        factor_rows=factor_rows,
        artifacts=artifact_names,
    )
    return summary
