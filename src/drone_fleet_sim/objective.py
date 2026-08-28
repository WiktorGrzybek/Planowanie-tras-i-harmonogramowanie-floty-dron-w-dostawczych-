from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import isfinite


class ObjectiveMetric(str, Enum):
    """Jednorodne kryteria używane w osobnych uruchomieniach badawczych."""

    TOTAL_DISTANCE = "total_distance"
    MAKESPAN = "makespan"


@dataclass(frozen=True, slots=True)
class ObjectiveConfig:
    """Konfiguracja pojedynczego celu i kar za niewykonalność.

    Dystans i czas nie są sumowane. Kary służą wyłącznie do porządkowania
    rozwiązań niewykonalnych przez algorytm genetyczny.
    """

    metric: ObjectiveMetric | str = ObjectiveMetric.TOTAL_DISTANCE
    unassigned_delivery_penalty: float = 1_000_000.0
    constraint_violation_penalty: float = 1_000_000.0

    @property
    def normalized_metric(self) -> ObjectiveMetric:
        try:
            return ObjectiveMetric(self.metric)
        except ValueError as error:
            allowed = ", ".join(metric.value for metric in ObjectiveMetric)
            raise ValueError(f"Nieznane kryterium celu. Dozwolone: {allowed}.") from error

    def validate(self) -> None:
        _ = self.normalized_metric
        if not isfinite(self.unassigned_delivery_penalty):
            raise ValueError("Kara za nieprzydzieloną dostawę musi być skończona.")
        if not isfinite(self.constraint_violation_penalty):
            raise ValueError("Kara za naruszenie ograniczeń musi być skończona.")
        if self.unassigned_delivery_penalty < 0:
            raise ValueError("Kara za nieprzydzieloną dostawę nie może być ujemna.")
        if self.constraint_violation_penalty < 0:
            raise ValueError("Kara za naruszenie ograniczeń nie może być ujemna.")

    def primary_value(self, total_distance_km: float, makespan_min: float) -> float:
        if self.normalized_metric is ObjectiveMetric.TOTAL_DISTANCE:
            return total_distance_km
        return makespan_min
