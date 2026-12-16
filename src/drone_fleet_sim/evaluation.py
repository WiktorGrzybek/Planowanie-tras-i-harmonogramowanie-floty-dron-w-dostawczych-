from __future__ import annotations

from collections import Counter
from functools import lru_cache, partial
from typing import Callable, Iterable, Mapping, Sequence

from .geometry import euclidean_distance, path_distance
from .models import Delivery, Drone, DroneSchedule, Scenario, Solution, TripPlan
from .objective import ObjectiveConfig

_EPS = 1e-9
TripSequences = tuple[tuple[str, ...], ...]
ScheduleBuilder = Callable[[Drone, TripSequences], DroneSchedule]
TripBuilder = Callable[[Drone, tuple[str, ...], int, float], TripPlan]


def build_trip_plan(
    scenario: Scenario,
    drone: Drone,
    delivery_ids: Iterable[str],
    *,
    trip_index: int = 1,
    start_time_min: float | None = None,
) -> TripPlan:
    """Oblicz metryki i ograniczenia pojedynczej misji baza-baza."""

    return _scheduled_trip(
        scenario, scenario.delivery_map(), drone, tuple(delivery_ids), trip_index, start_time_min
    )


def _scheduled_trip(
    scenario: Scenario,
    deliveries_by_id: Mapping[str, Delivery],
    drone: Drone,
    delivery_ids_tuple: tuple[str, ...],
    trip_index: int,
    start_time_min: float | None,
) -> TripPlan:
    if not delivery_ids_tuple:
        raise ValueError("Misja musi zawierać co najmniej jedną dostawę.")
    if trip_index < 1:
        raise ValueError("Numer misji musi być dodatni.")

    unknown = [item for item in delivery_ids_tuple if item not in deliveries_by_id]
    if unknown:
        raise ValueError(f"Nieznane identyfikatory dostaw: {', '.join(sorted(set(unknown)))}")
    deliveries = [deliveries_by_id[delivery_id] for delivery_id in delivery_ids_tuple]

    points = [scenario.depot]
    points.extend((delivery.x, delivery.y) for delivery in deliveries)
    points.append(scenario.depot)

    distance_km = path_distance(points)
    empty_distance_km = euclidean_distance(
        (deliveries[-1].x, deliveries[-1].y), scenario.depot
    )
    payload_kg = sum(delivery.demand_kg for delivery in deliveries)
    service_time_min = sum(delivery.service_time_min for delivery in deliveries)
    travel_time_min = distance_km / drone.speed_kmh * 60.0
    actual_start_time = (
        drone.available_from_min if start_time_min is None else start_time_min
    )
    completion_time_min = actual_start_time + travel_time_min + service_time_min

    violations: list[str] = []
    if len(deliveries) > drone.max_deliveries:
        violations.append("max_deliveries")
    if payload_kg > drone.max_payload_kg + _EPS:
        violations.append("max_payload_kg")
    if distance_km > drone.max_range_km + _EPS:
        violations.append("max_range_km")

    return TripPlan(
        drone_id=drone.id,
        trip_index=trip_index,
        delivery_ids=delivery_ids_tuple,
        distance_km=distance_km,
        empty_distance_km=empty_distance_km,
        payload_kg=payload_kg,
        travel_time_min=travel_time_min,
        service_time_min=service_time_min,
        start_time_min=actual_start_time,
        completion_time_min=completion_time_min,
        feasible=not violations,
        violations=tuple(violations),
    )


def trip_is_feasible(
    scenario: Scenario, drone: Drone, delivery_ids: Iterable[str]
) -> bool:
    delivery_ids_tuple = tuple(delivery_ids)
    return not delivery_ids_tuple or build_trip_plan(
        scenario, drone, delivery_ids_tuple
    ).feasible


def build_drone_schedule(
    scenario: Scenario,
    drone: Drone,
    trips: Iterable[Iterable[str]],
) -> DroneSchedule:
    """Ułóż misje drona chronologicznie z czasem przygotowania między nimi."""

    trip_sequences = tuple(tuple(delivery_ids) for delivery_ids in trips)
    trip_for = partial(_scheduled_trip, scenario, scenario.delivery_map())
    return _assemble_schedule(drone, trip_sequences, trip_for)


def _assemble_schedule(
    drone: Drone, trip_sequences: TripSequences, trip_for: TripBuilder
) -> DroneSchedule:
    if any(not delivery_ids for delivery_ids in trip_sequences):
        raise ValueError("Pusta misja nie może należeć do harmonogramu.")

    plans: list[TripPlan] = []
    next_start = drone.available_from_min
    for index, delivery_ids in enumerate(trip_sequences, start=1):
        if plans:
            next_start += drone.turnaround_time_min
        plan = trip_for(drone, delivery_ids, index, next_start)
        plans.append(plan)
        next_start = plan.completion_time_min

    trip_violations = tuple(
        f"trip_{plan.trip_index}:{violation}"
        for plan in plans
        for violation in plan.violations
    )
    completion_time_min = plans[-1].completion_time_min if plans else None

    return DroneSchedule(
        drone_id=drone.id,
        trips=tuple(plans),
        available_from_min=drone.available_from_min,
        turnaround_time_min=drone.turnaround_time_min,
        total_distance_km=sum(plan.distance_km for plan in plans),
        empty_distance_km=sum(plan.empty_distance_km for plan in plans),
        travel_time_min=sum(plan.travel_time_min for plan in plans),
        service_time_min=sum(plan.service_time_min for plan in plans),
        total_turnaround_time_min=max(0, len(plans) - 1) * drone.turnaround_time_min,
        completion_time_min=completion_time_min,
        feasible=not trip_violations,
        violations=trip_violations,
    )


def cached_schedule_builder(scenario: Scenario) -> ScheduleBuilder:
    """Zachowaj misje i harmonogramy tylko w obrębie jednego uruchomienia algorytmu."""

    # Wszystkie próby w tym wywołaniu korzystają z tych samych dostaw.
    trip_for = lru_cache(maxsize=2048)(partial(_scheduled_trip, scenario, scenario.delivery_map()))
    return lru_cache(maxsize=1024)(partial(_assemble_schedule, trip_for=trip_for))


def projected_metrics(
    schedules: Mapping[str, DroneSchedule], candidate: DroneSchedule
) -> tuple[float, float]:
    """Oblicz dystans i czas floty po zmianie harmonogramu jednego drona."""
    projected = [
        candidate if drone_id == candidate.drone_id else schedule
        for drone_id, schedule in schedules.items()
    ]
    return (
        sum(schedule.total_distance_km for schedule in projected),
        max((schedule.completion_time_min or 0.0 for schedule in projected), default=0.0),
    )


def evaluate_solution(
    scenario: Scenario,
    trips_by_drone: Mapping[str, Sequence[Sequence[str]]],
    unassigned_delivery_ids: Iterable[str],
    algorithm: str,
    objective: ObjectiveConfig | None = None,
    metadata: dict | None = None,
) -> Solution:
    objective = objective or ObjectiveConfig()
    objective.validate()
    expected = {delivery.id for delivery in scenario.deliveries}
    known_drones = {drone.id for drone in scenario.drones}

    unknown_drones = set(trips_by_drone) - known_drones
    if unknown_drones:
        raise ValueError(f"Nieznane drony: {', '.join(sorted(unknown_drones))}")

    raw_assigned = [
        delivery_id
        for trips in trips_by_drone.values()
        for trip in trips
        for delivery_id in trip
    ]
    unknown_deliveries = set(raw_assigned) - expected
    if unknown_deliveries:
        raise ValueError(
            f"Nieznane identyfikatory dostaw: {', '.join(sorted(unknown_deliveries))}"
        )

    schedules = tuple(
        build_drone_schedule(scenario, drone, trips_by_drone.get(drone.id, ()))
        for drone in scenario.drones
    )

    unassigned = tuple(sorted(set(unassigned_delivery_ids)))
    unknown_unassigned = set(unassigned) - expected
    if unknown_unassigned:
        raise ValueError(
            "Nieznane nieprzydzielone dostawy: "
            + ", ".join(sorted(unknown_unassigned))
        )

    counts = Counter(raw_assigned)
    assigned_set = set(raw_assigned)
    unassigned_set = set(unassigned)
    duplicate_assignments = sum(max(0, count - 1) for count in counts.values())
    assigned_and_unassigned = len(assigned_set & unassigned_set)
    missing = expected - assigned_set - unassigned_set
    structural_violations = (
        duplicate_assignments + assigned_and_unassigned + len(missing)
    )
    trip_violations = sum(len(schedule.violations) for schedule in schedules)

    total_distance_km = sum(schedule.total_distance_km for schedule in schedules)
    empty_distance_km = sum(schedule.empty_distance_km for schedule in schedules)
    total_duration_min = sum(schedule.operating_time_min for schedule in schedules)
    makespan_min = max(
        (
            schedule.completion_time_min
            for schedule in schedules
            if schedule.completion_time_min is not None
        ),
        default=0.0,
    )

    primary_value = objective.primary_value(total_distance_km, makespan_min)
    objective_value = (
        primary_value
        + objective.unassigned_delivery_penalty * len(unassigned)
        + objective.constraint_violation_penalty
        * (structural_violations + trip_violations)
    )

    feasible = (
        not unassigned
        and not missing
        and structural_violations == 0
        and trip_violations == 0
        and len(raw_assigned) == len(expected)
    )

    full_metadata = dict(metadata or {})
    full_metadata.update(
        {
            "structural_violations": structural_violations,
            "trip_violations": trip_violations,
        }
    )

    return Solution(
        algorithm=algorithm,
        objective_metric=objective.normalized_metric.value,
        schedules=schedules,
        unassigned_delivery_ids=unassigned,
        total_distance_km=total_distance_km,
        empty_distance_km=empty_distance_km,
        total_duration_min=total_duration_min,
        makespan_min=makespan_min,
        objective_value=objective_value,
        feasible=feasible,
        metadata=full_metadata,
    )
