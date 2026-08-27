from __future__ import annotations

from pathlib import Path
from typing import Iterable

import matplotlib.pyplot as plt

from .models import Scenario, Solution


def plot_solution(scenario: Scenario, solution: Solution, path: str | Path) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    deliveries = scenario.delivery_map()

    fig, ax = plt.subplots(figsize=(9, 7))
    ax.scatter(
        [delivery.x for delivery in scenario.deliveries],
        [delivery.y for delivery in scenario.deliveries],
        marker="o",
        label="Punkty dostaw",
    )
    ax.scatter([scenario.depot_x], [scenario.depot_y], marker="s", s=100, label="Baza")

    for delivery in scenario.deliveries:
        ax.annotate(delivery.id, (delivery.x, delivery.y), xytext=(4, 4), textcoords="offset points")

    for route in solution.routes:
        if not route.delivery_ids:
            continue
        x = [scenario.depot_x]
        y = [scenario.depot_y]
        for delivery_id in route.delivery_ids:
            delivery = deliveries[delivery_id]
            x.append(delivery.x)
            y.append(delivery.y)
        x.append(scenario.depot_x)
        y.append(scenario.depot_y)
        ax.plot(x, y, marker="o", label=f"{route.drone_id}: {route.distance_km:.1f} km")

    ax.set_title(
        f"{scenario.name} — {solution.algorithm}\n"
        f"dystans={solution.total_distance_km:.2f} km, makespan={solution.makespan_min:.2f} min"
    )
    ax.set_xlabel("x [km]")
    ax.set_ylabel("y [km]")
    ax.grid(True, alpha=0.3)
    ax.axis("equal")
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(output, dpi=170)
    plt.close(fig)


def plot_convergence(
    best_history: Iterable[float],
    mean_history: Iterable[float],
    path: str | Path,
) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    best = list(best_history)
    mean = list(mean_history)
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(range(1, len(best) + 1), best, label="Najlepszy osobnik")
    ax.plot(range(1, len(mean) + 1), mean, label="Średnia populacji")
    ax.set_title("Zbieżność algorytmu genetycznego")
    ax.set_xlabel("Pokolenie")
    ax.set_ylabel("Wartość funkcji celu")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(output, dpi=170)
    plt.close(fig)
