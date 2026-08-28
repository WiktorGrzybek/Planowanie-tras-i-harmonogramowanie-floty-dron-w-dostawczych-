"""Regeneruje diagramy architektury po zmianach modelu domenowego."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ASSETS = Path(__file__).resolve().parent / "assets"


def _box(ax, xy, width, height, text, *, facecolor="#eef4ff"):
    patch = FancyBboxPatch(
        xy,
        width,
        height,
        boxstyle="round,pad=0.02",
        linewidth=1.6,
        edgecolor="#23344d",
        facecolor=facecolor,
    )
    ax.add_patch(patch)
    ax.text(
        xy[0] + width / 2,
        xy[1] + height / 2,
        text,
        ha="center",
        va="center",
        fontsize=11,
    )


def _arrow(ax, start, end):
    ax.add_patch(
        FancyArrowPatch(
            start,
            end,
            arrowstyle="-|>",
            mutation_scale=14,
            linewidth=1.4,
            color="#23344d",
        )
    )


def _finish(fig, ax, name, title):
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 8)
    ax.axis("off")
    ax.set_title(title, fontsize=20, weight="bold", pad=16)
    fig.tight_layout()
    fig.savefig(ASSETS / name, dpi=170, bbox_inches="tight")
    plt.close(fig)


def data_model():
    fig, ax = plt.subplots(figsize=(12, 8))
    _box(ax, (4.5, 6.1), 3.0, 1.1, "Scenario\nmagazyn, dostawy, drony")
    _box(ax, (0.4, 3.7), 3.0, 1.1, "Drone\nparametry + turnaround")
    _box(ax, (8.6, 3.7), 3.0, 1.1, "Delivery\nlokalizacja, masa, obsługa")
    _box(ax, (0.4, 1.0), 3.0, 1.1, "Solution\nmetryki całej floty", facecolor="#eaf8ef")
    _box(ax, (4.5, 1.0), 3.0, 1.1, "DroneSchedule\n0..* misji jednego drona", facecolor="#eaf8ef")
    _box(ax, (8.6, 1.0), 3.0, 1.1, "TripPlan\nbaza → dostawy → baza", facecolor="#eaf8ef")
    _arrow(ax, (5.1, 6.1), (2.6, 4.8))
    _arrow(ax, (6.9, 6.1), (9.4, 4.8))
    _arrow(ax, (4.7, 6.1), (2.0, 2.1))
    _arrow(ax, (3.4, 1.55), (4.5, 1.55))
    _arrow(ax, (7.5, 1.55), (8.6, 1.55))
    _arrow(ax, (2.0, 3.7), (5.0, 2.1))
    _arrow(ax, (10.1, 3.7), (10.1, 2.1))
    _finish(fig, ax, "data_model.png", "Model danych po przebudowie wielomisyjnej")


def architecture():
    fig, ax = plt.subplots(figsize=(12, 8))
    _box(ax, (2.0, 6.2), 8.0, 1.0, "CLI / JSON / SQLite")
    _box(ax, (0.6, 4.0), 4.6, 1.2, "Algorytmy\nNearest Neighbor | Genetic Algorithm")
    _box(ax, (6.8, 4.0), 4.6, 1.2, "Raportowanie\nJSON | CSV | Matplotlib")
    _box(
        ax,
        (2.0, 1.7),
        8.0,
        1.2,
        "Rdzeń domenowy\nTripPlan → DroneSchedule → Solution | cele rozdzielone",
        facecolor="#eaf8ef",
    )
    _arrow(ax, (4.5, 6.2), (3.3, 5.2))
    _arrow(ax, (7.5, 6.2), (8.7, 5.2))
    _arrow(ax, (3.3, 4.0), (4.7, 2.9))
    _arrow(ax, (8.7, 4.0), (7.3, 2.9))
    _finish(fig, ax, "architecture.png", "Architektura prototypu wielomisyjnego")


def ga_flow():
    fig, ax = plt.subplots(figsize=(12, 8))
    labels = [
        (0.4, 5.6, "Scenariusz + jeden cel"),
        (4.5, 5.6, "Populacja + seed NN"),
        (8.6, 5.6, "Dekoder wielomisyjny"),
        (8.6, 2.6, "Ocena celu + kary"),
        (4.5, 2.6, "Selekcja + OX + mutacja"),
        (0.4, 2.6, "Elity + nowa populacja"),
    ]
    for x, y, text in labels:
        _box(ax, (x, y), 3.0, 1.1, text)
    _arrow(ax, (3.4, 6.15), (4.5, 6.15))
    _arrow(ax, (7.5, 6.15), (8.6, 6.15))
    _arrow(ax, (10.1, 5.6), (10.1, 3.7))
    _arrow(ax, (8.6, 3.15), (7.5, 3.15))
    _arrow(ax, (4.5, 3.15), (3.4, 3.15))
    _arrow(ax, (1.9, 3.7), (1.9, 5.6))
    ax.text(6.0, 1.2, "Stop: limit pokoleń lub stagnacja", ha="center", fontsize=12)
    _finish(fig, ax, "ga_flow.png", "Algorytm genetyczny po przebudowie")


if __name__ == "__main__":
    ASSETS.mkdir(parents=True, exist_ok=True)
    data_model()
    architecture()
    ga_flow()
