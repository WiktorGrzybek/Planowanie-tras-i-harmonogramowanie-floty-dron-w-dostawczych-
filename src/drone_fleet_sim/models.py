from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class Delivery:
    """Pojedyncze zlecenie dostawy na mapie 2D."""

    id: str
    x: float
    y: float
    demand_kg: float = 1.0
    service_time_min: float = 1.0
    priority: int = 1

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("Identyfikator dostawy nie może być pusty.")
        if self.demand_kg <= 0:
            raise ValueError("Masa przesyłki musi być dodatnia.")
        if self.service_time_min < 0:
            raise ValueError("Czas obsługi nie może być ujemny.")
        if self.priority < 1:
            raise ValueError("Priorytet musi być liczbą dodatnią.")


@dataclass(frozen=True, slots=True)
class Drone:
    """Parametry pojedynczego drona."""

    id: str
    speed_kmh: float
    max_range_km: float
    max_payload_kg: float
    max_deliveries: int
    available_from_min: float = 0.0

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("Identyfikator drona nie może być pusty.")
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


@dataclass(frozen=True, slots=True)
class Scenario:
    """Kompletny scenariusz symulacji."""

    name: str
    depot_x: float
    depot_y: float
    deliveries: tuple[Delivery, ...]
    drones: tuple[Drone, ...]
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("Nazwa scenariusza nie może być pusta.")
        if not self.drones:
            raise ValueError("Scenariusz musi zawierać co najmniej jednego drona.")
        delivery_ids = [d.id for d in self.deliveries]
        drone_ids = [d.id for d in self.drones]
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
class RoutePlan:
    """Trasa i harmonogram jednego drona."""

    drone_id: str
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
class Solution:
    """Rozwiązanie dla całej floty."""

    algorithm: str
    routes: tuple[RoutePlan, ...]
    unassigned_delivery_ids: tuple[str, ...]
    total_distance_km: float
    empty_distance_km: float
    total_duration_min: float
    makespan_min: float
    objective_value: float
    feasible: bool
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
