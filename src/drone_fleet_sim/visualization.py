from __future__ import annotations

from pathlib import Path
from typing import Iterable

import matplotlib

matplotlib.use("Agg")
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

    for schedule in solution.schedules:
        for trip in schedule.trips:
            x = [scenario.depot_x]
            y = [scenario.depot_y]
            for delivery_id in trip.delivery_ids:
                delivery = deliveries[delivery_id]
                x.append(delivery.x)
                y.append(delivery.y)
            x.append(scenario.depot_x)
            y.append(scenario.depot_y)
            ax.plot(
                x,
                y,
                marker="o",
                label=(
                    f"{schedule.drone_id}, misja {trip.trip_index}: "
                    f"{trip.distance_km:.1f} km"
                ),
            )

    ax.set_title(
        f"{scenario.name} — {solution.algorithm}\n"
        f"cel={solution.objective_metric}, dystans={solution.total_distance_km:.2f} km, "
        f"makespan={solution.makespan_min:.2f} min"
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
    objective_metric: str = "objective",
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
    unit = "km" if objective_metric == "total_distance" else "min"
    ax.set_ylabel(f"{objective_metric} [{unit}]")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(output, dpi=170)
    plt.close(fig)


def plot_schedule_timeline(
    scenario: Scenario,
    solution: Solution,
    path: str | Path,
) -> None:
    """Zapisz harmonogram misji i przerw technicznych jako wykres Gantta."""

    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    used_schedules = [schedule for schedule in solution.schedules if schedule.trips]
    height = max(3.5, 1.2 + 0.9 * max(1, len(used_schedules)))
    fig, ax = plt.subplots(figsize=(10, height))

    if not used_schedules:
        ax.text(
            0.5,
            0.5,
            "Brak zaplanowanych misji",
            ha="center",
            va="center",
            transform=ax.transAxes,
        )
        ax.set_yticks([])
    else:
        colors = plt.get_cmap("tab10")
        turnaround_labeled = False
        for row, schedule in enumerate(used_schedules):
            previous_completion: float | None = None
            for trip in schedule.trips:
                if previous_completion is not None:
                    turnaround = trip.start_time_min - previous_completion
                    if turnaround > 0:
                        ax.barh(
                            row,
                            turnaround,
                            left=previous_completion,
                            height=0.46,
                            color="lightgray",
                            edgecolor="gray",
                            hatch="///",
                            label=(
                                "przerwa techniczna"
                                if not turnaround_labeled
                                else None
                            ),
                        )
                        turnaround_labeled = True
                ax.barh(
                    row,
                    trip.duration_min,
                    left=trip.start_time_min,
                    height=0.58,
                    color=colors((trip.trip_index - 1) % 10),
                    edgecolor="black",
                    linewidth=0.6,
                )
                ax.text(
                    trip.start_time_min + trip.duration_min / 2.0,
                    row,
                    f"misja {trip.trip_index}",
                    ha="center",
                    va="center",
                    fontsize=8,
                    color="black",
                )
                previous_completion = trip.completion_time_min
        ax.set_yticks(range(len(used_schedules)))
        ax.set_yticklabels([schedule.drone_id for schedule in used_schedules])
        ax.invert_yaxis()
        handles, labels = ax.get_legend_handles_labels()
        if handles:
            ax.legend(handles, labels, loc="best")

    ax.set_title(
        f"{scenario.name} — {solution.algorithm}\n"
        f"cel={solution.objective_metric}, dystans={solution.total_distance_km:.2f} km, "
        f"makespan={solution.makespan_min:.2f} min"
    )
    ax.set_xlabel("czas [min]")
    ax.set_ylabel("dron")
    ax.grid(True, axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(output, dpi=170)
    plt.close(fig)
