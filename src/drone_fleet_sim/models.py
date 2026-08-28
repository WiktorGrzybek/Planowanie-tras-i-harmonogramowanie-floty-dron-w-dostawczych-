from __future__ import annotations

from dataclasses import asdict, dataclass, field
from math import isfinite
from typing import Any


def _require_finite(value: float, field_name: str) -> None:
    try:
        finite = isfinite(value)
    except TypeError as error:
        raise ValueError(f"{field_name} musi być skończoną liczbą.") from error
    if not finite:
        raise ValueError(f"{field_name} musi być skończoną liczbą.")


@dataclass(frozen=True, slots=True)
class Delivery:
    """Pojedyncze zlecenie dostawy na mapie euklidesowej 2D."""

    id: str
    x: float
    y: float
    demand_kg: float = 1.0
    service_time_min: float = 1.0
    priority: int = 1

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("Identyfikator dostawy nie może być pusty.")
        _require_finite(self.x, "Współrzędna x dostawy")
        _require_finite(self.y, "Współrzędna y dostawy")
        _require_finite(self.demand_kg, "Masa przesyłki")
        _require_finite(self.service_time_min, "Czas obsługi")
        if self.demand_kg <= 0:
            raise ValueError("Masa przesyłki musi być dodatnia.")
        if self.service_time_min < 0:
            raise ValueError("Czas obsługi nie może być ujemny.")
        if self.priority < 1:
            raise ValueError("Priorytet musi być liczbą dodatnią.")


@dataclass(frozen=True, slots=True)
class Drone:
    """Parametry jednego drona heterogenicznej floty."""

    id: str
    speed_kmh: float
    max_range_km: float
    max_payload_kg: float
    max_deliveries: int
    available_from_min: float = 0.0
    turnaround_time_min: float = 5.0

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("Identyfikator drona nie może być pusty.")
        _require_finite(self.speed_kmh, "Prędkość drona")
        _require_finite(self.max_range_km, "Zasięg drona")
        _require_finite(self.max_payload_kg, "Udźwig drona")
        _require_finite(self.available_from_min, "Czas dostępności")
        _require_finite(self.turnaround_time_min, "Czas przygotowania misji")
        if self.speed_kmh <= 0:
            raise ValueError("Prędkość drona musi być dodatnia.")
        if self.max_range_km <= 0:
            raise ValueError("Zasięg drona musi być dodatni.")
        if self.max_payload_kg <= 0:
            raise ValueError("Udźwig drona musi być dodatni.")
        if self.max_deliveries < 1:
            raise ValueError("Dron musi móc obsłużyć co najmniej jedno zlecenie.")
        if self.available_from_min < 0:
            raise ValueError("Czas dostępności nie może być ujemny.")
        if self.turnaround_time_min < 0:
            raise ValueError("Czas przygotowania kolejnej misji nie może być ujemny.")


@dataclass(frozen=True, slots=True)
class Scenario:
    """Statyczny i deterministyczny scenariusz z jednym magazynem."""

    name: str
    depot_x: float
    depot_y: float
    deliveries: tuple[Delivery, ...]
    drones: tuple[Drone, ...]
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("Nazwa scenariusza nie może być pusta.")
        _require_finite(self.depot_x, "Współrzędna x magazynu")
        _require_finite(self.depot_y, "Współrzędna y magazynu")
        if not self.drones:
            raise ValueError("Scenariusz musi zawierać co najmniej jednego drona.")
        delivery_ids = [delivery.id for delivery in self.deliveries]
        drone_ids = [drone.id for drone in self.drones]
        if len(delivery_ids) != len(set(delivery_ids)):
            raise ValueError("Identyfikatory dostaw muszą być unikalne.")
        if len(drone_ids) != len(set(drone_ids)):
            raise ValueError("Identyfikatory dronów muszą być unikalne.")

    @property
    def depot(self) -> tuple[float, float]:
        return self.depot_x, self.depot_y

    def delivery_map(self) -> dict[str, Delivery]:
        return {delivery.id: delivery for delivery in self.deliveries}

    def drone_map(self) -> dict[str, Drone]:
        return {drone.id: drone for drone in self.drones}


@dataclass(frozen=True, slots=True)
class TripPlan:
    """Jedna misja drona: magazyn -> dostawy -> magazyn."""

    drone_id: str
    trip_index: int
    delivery_ids: tuple[str, ...]
    distance_km: float
    empty_distance_km: float
    payload_kg: float
    travel_time_min: float
    service_time_min: float
    start_time_min: float
    completion_time_min: float
    feasible: bool
    violations: tuple[str, ...] = ()

    @property
    def duration_min(self) -> float:
        return self.completion_time_min - self.start_time_min


@dataclass(frozen=True, slots=True)
class DroneSchedule:
    """Chronologiczny harmonogram wszystkich misji jednego drona."""

    drone_id: str
    trips: tuple[TripPlan, ...]
    available_from_min: float
    turnaround_time_min: float
    total_distance_km: float
    empty_distance_km: float
    travel_time_min: float
    service_time_min: float
    total_turnaround_time_min: float
    completion_time_min: float | None
    feasible: bool
    violations: tuple[str, ...] = ()

    @property
    def operating_time_min(self) -> float:
        """Czas lotu, obsługi i przygotowań, bez oczekiwania na dostępność."""

        return (
            self.travel_time_min
            + self.service_time_min
            + self.total_turnaround_time_min
        )


@dataclass(frozen=True, slots=True)
class Solution:
    """Kompletny harmonogram wielomisyjny całej floty."""

    algorithm: str
    objective_metric: str
    schedules: tuple[DroneSchedule, ...]
    unassigned_delivery_ids: tuple[str, ...]
    total_distance_km: float
    empty_distance_km: float
    total_duration_min: float
    makespan_min: float
    objective_value: float
    feasible: bool
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def trip_count(self) -> int:
        return sum(len(schedule.trips) for schedule in self.schedules)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["trip_count"] = self.trip_count
        return data
