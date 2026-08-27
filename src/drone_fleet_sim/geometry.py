from __future__ import annotations

from math import hypot
from typing import Iterable


def euclidean_distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Odległość euklidesowa na uproszczonej mapie 2D, wyrażona w kilometrach."""

    return hypot(a[0] - b[0], a[1] - b[1])


def path_distance(points: Iterable[tuple[float, float]]) -> float:
    points_list = list(points)
    return sum(
        euclidean_distance(points_list[index], points_list[index + 1])
        for index in range(len(points_list) - 1)
    )
