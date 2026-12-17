"""Odtwarza przekroje z rozdziału 7 bez uruchamiania algorytmów ani zapisu."""

import csv
from collections import defaultdict
from math import isclose
from pathlib import Path
from statistics import median, quantiles


ROOT = Path(__file__).resolve().parents[1] / "results" / "benchmark_test"


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def check_pair(pair, rows):
    """Odtwórz jedną parę metod wyłącznie z wyników poszczególnych prób."""
    label = f"{pair['scenario']} ({pair['objective_metric']})"
    baseline = [r for r in rows if r["algorithm"] == "nearest_neighbor"]
    runs = [r for r in rows if r["algorithm"] == "genetic_algorithm"]
    if len(baseline) != 1:
        raise ValueError(f"{label}: oczekiwano jednego wyniku NN.")
    if len(runs) != 30 or len({r["algorithm_seed"] for r in runs}) != 30:
        raise ValueError(f"{label}: oczekiwano 30 różnych ziaren GA.")
    for field in ("size", "spatial_distribution", "constraint_profile"):
        if any(r[field] != pair[field] for r in rows):
            raise ValueError(f"{label}: niezgodne pole {field}.")
    nn = float(baseline[0]["objective_value"])
    values = [float(r["objective_value"]) for r in runs]
    ga = median(values)
    difference = nn - ga
    expected = {
        "nn_value": nn,
        "ga_median_value": ga,
        "difference_nn_minus_ga": difference,
        "improvement_percent": 100 * difference / nn if nn else 0.0,
    }
    for field, number in expected.items():
        if not isclose(number, float(pair[field]), rel_tol=0, abs_tol=1e-8):
            raise ValueError(f"{label}: pole {field} nie zgadza się z surowymi wynikami.")
    return nn, ga, values, runs


def summarize(pairs, runs_by_scenario):
    wins = losses = 0
    spreads, better_runs, runs = [], [], []
    for pair in pairs:
        name = pair["scenario"]
        nn, ga, values, rows = check_pair(pair, runs_by_scenario[name, pair["objective_metric"]])
        wins += ga < nn
        losses += ga > nn
        q1, _, q3 = quantiles(values, n=4, method="inclusive")
        spreads.append(q3 - q1)
        better_runs.append(sum(v < nn for v in values))
        runs.extend(rows)

    stopped = sum(r["early_stopped"] == "True" for r in runs)
    generations = median(int(r["generations_executed"]) for r in runs)
    print(
        f"  {pairs[0]['size']} dostaw | GA/NN/remis {wins}/{losses}/{len(pairs)-wins-losses}"
        f" | mediana IQR {median(spreads):.2f} | mediana pokoleń {generations:g}"
        f" | zatrzymane wcześniej {stopped}/{len(runs)}"
        f" | maks. liczba prób lepszych od NN na mapie {max(better_runs)}/30"
    )


def main():
    raw = read_csv(ROOT / "raw_results.csv")
    pairs = read_csv(ROOT / "analysis" / "paired_scenario_results.csv")
    if len(raw) != 3720 or len(pairs) != 120:
        raise ValueError("Oczekiwano pełnego benchmarku i tabeli ze 120 parami.")
    runs_by_scenario = defaultdict(list)
    for row in raw:
        runs_by_scenario[row["scenario"], row["objective_metric"]].append(row)
    keys = {(p["scenario"], p["objective_metric"]) for p in pairs}
    if len(keys) != len(pairs) or keys != runs_by_scenario.keys():
        raise ValueError("Tabela musi zawierać dokładnie jedną parę dla każdego scenariusza i celu.")
    for goal, label in (("makespan", "Czas [min]"), ("total_distance", "Dystans [km]")):
        print(label)
        for size in ("10", "25", "50"):
            group = [p for p in pairs if p["size"] == size and p["objective_metric"] == goal]
            if len({p["scenario"] for p in group}) != 20:
                raise ValueError(f"{goal}, {size}: oczekiwano 20 różnych scenariuszy.")
            summarize(group, runs_by_scenario)


if __name__ == "__main__":
    main()
