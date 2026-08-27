from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ObjectiveWeights:
    """Wagi skalarnej funkcji celu.

    Wersja semestralna stosuje funkcję ważoną, aby jednocześnie ograniczać
    dystans, czas zakończenia całej misji i puste powroty do bazy.
    """

    total_distance: float = 1.0
    makespan: float = 0.25
    empty_distance: float = 0.40
    unassigned_delivery: float = 10_000.0
    constraint_violation: float = 10_000.0

    def validate(self) -> None:
        values = (
            self.total_distance,
            self.makespan,
            self.empty_distance,
            self.unassigned_delivery,
            self.constraint_violation,
        )
        if any(value < 0 for value in values):
            raise ValueError("Wagi funkcji celu nie mogą być ujemne.")
