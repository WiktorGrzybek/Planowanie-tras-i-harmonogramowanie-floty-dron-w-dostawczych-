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


def summarize(pairs, runs_by_scenario):
    wins = losses = 0
    spreads, better_runs, runs = [], [], []
    for pair in pairs:
        name = pair["scenario"]
        rows = runs_by_scenario[name, pair["objective_metric"]]
        if len(rows) != 30 or len({r["algorithm_seed"] for r in rows}) != 30:
            raise ValueError(f"{name}: oczekiwano 30 różnych ziaren GA.")
        values = [float(r["objective_value"]) for r in rows]
        ga, nn = median(values), float(pair["nn_value"])
        if not isclose(ga, float(pair["ga_median_value"]), rel_tol=0, abs_tol=1e-8):
            raise ValueError(f"{name}: mediana GA nie zgadza się z tabelą par.")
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
        if row["algorithm"] == "genetic_algorithm":
            runs_by_scenario[row["scenario"], row["objective_metric"]].append(row)
    for goal, label in (("makespan", "Czas [min]"), ("total_distance", "Dystans [km]")):
        print(label)
        for size in ("10", "25", "50"):
            group = [p for p in pairs if p["size"] == size and p["objective_metric"] == goal]
            if len({p["scenario"] for p in group}) != 20:
                raise ValueError(f"{goal}, {size}: oczekiwano 20 różnych scenariuszy.")
            summarize(group, runs_by_scenario)


if __name__ == "__main__":
    main()
