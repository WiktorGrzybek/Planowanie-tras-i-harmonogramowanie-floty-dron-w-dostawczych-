from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable

from .models import Solution


def save_solution_json(solution: Solution, path: str | Path) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(solution.to_dict(), handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def save_comparison_csv(solutions: Iterable[Solution], path: str | Path) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    rows = list(solutions)
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "algorithm",
                "objective_metric",
                "feasible",
                "objective_value",
                "trip_count",
                "total_distance_km",
                "empty_distance_km",
                "total_duration_min",
                "makespan_min",
                "unassigned_count",
            ],
            lineterminator="\n",
        )
        writer.writeheader()
        for solution in rows:
            writer.writerow(
                {
                    "algorithm": solution.algorithm,
                    "objective_metric": solution.objective_metric,
                    "feasible": solution.feasible,
                    "objective_value": f"{solution.objective_value:.6f}",
                    "trip_count": solution.trip_count,
                    "total_distance_km": f"{solution.total_distance_km:.6f}",
                    "empty_distance_km": f"{solution.empty_distance_km:.6f}",
                    "total_duration_min": f"{solution.total_duration_min:.6f}",
                    "makespan_min": f"{solution.makespan_min:.6f}",
                    "unassigned_count": len(solution.unassigned_delivery_ids),
                }
            )
