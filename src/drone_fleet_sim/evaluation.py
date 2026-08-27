from __future__ import annotations

from collections import Counter
from typing import Iterable

from .geometry import euclidean_distance, path_distance
from .models import Drone, RoutePlan, Scenario, Solution
from .objective import ObjectiveWeights

_EPS = 1e-9


def build_route_plan(
    scenario: Scenario,
    drone: Drone,
    delivery_ids: Iterable[str],
) -> RoutePlan:
    delivery_ids_tuple = tuple(delivery_ids)
    deliveries_by_id = scenario.delivery_map()
    deliveries = [deliveries_by_id[delivery_id] for delivery_id in delivery_ids_tuple]

    points = [scenario.depot]
    points.extend((delivery.x, delivery.y) for delivery in deliveries)
    points.append(scenario.depot)

    distance_km = path_distance(points) if deliveries else 0.0
    empty_distance_km = (
        euclidean_distance((deliveries[-1].x, deliveries[-1].y), scenario.depot)
        if deliveries
        else 0.0
    )
    payload_kg = sum(delivery.demand_kg for delivery in deliveries)
    service_time_min = sum(delivery.service_time_min for delivery in deliveries)
    travel_time_min = distance_km / drone.speed_kmh * 60.0
    start_time_min = drone.available_from_min
    completion_time_min = start_time_min + travel_time_min + service_time_min

    violations: list[str] = []
    if len(deliveries) > drone.max_deliveries:
        violations.append("max_deliveries")
    if payload_kg > drone.max_payload_kg + _EPS:
        violations.append("max_payload_kg")
    if distance_km > drone.max_range_km + _EPS:
        violations.append("max_range_km")

    return RoutePlan(
        drone_id=drone.id,
        delivery_ids=delivery_ids_tuple,
        distance_km=distance_km,
        empty_distance_km=empty_distance_km,
        payload_kg=payload_kg,
        travel_time_min=travel_time_min,
        service_time_min=service_time_min,
        start_time_min=start_time_min,
        completion_time_min=completion_time_min,
        feasible=not violations,
        violations=tuple(violations),
    )


def route_is_feasible(scenario: Scenario, drone: Drone, delivery_ids: Iterable[str]) -> bool:
    return build_route_plan(scenario, drone, delivery_ids).feasible


def evaluate_solution(
    scenario: Scenario,
    routes_by_drone: dict[str, list[str] | tuple[str, ...]],
    unassigned_delivery_ids: Iterable[str],
    algorithm: str,
    weights: ObjectiveWeights | None = None,
    metadata: dict | None = None,
) -> Solution:
    weights = weights or ObjectiveWeights()
    weights.validate()
    drones_by_id = scenario.drone_map()

    routes = tuple(
        build_route_plan(scenario, drone, routes_by_drone.get(drone.id, ()))
        for drone in scenario.drones
    )

    unassigned = tuple(sorted(set(unassigned_delivery_ids)))
    assigned = [delivery_id for route in routes for delivery_id in route.delivery_ids]
    counts = Counter(assigned)
    expected = {delivery.id for delivery in scenario.deliveries}

    structural_violations = 0
    structural_violations += sum(max(0, count - 1) for count in counts.values())
    structural_violations += len(set(assigned) - expected)
    missing = expected - set(assigned) - set(unassigned)
    structural_violations += len(missing)
    route_violations = sum(len(route.violations) for route in routes)

    total_distance_km = sum(route.distance_km for route in routes)
    empty_distance_km = sum(route.empty_distance_km for route in routes)
    total_duration_min = sum(route.duration_min for route in routes)
    makespan_min = max((route.completion_time_min for route in routes), default=0.0)

    objective_value = (
        weights.total_distance * total_distance_km
        + weights.makespan * makespan_min
        + weights.empty_distance * empty_distance_km
        + weights.unassigned_delivery * len(unassigned)
        + weights.constraint_violation * (structural_violations + route_violations)
    )

    feasible = (
        not unassigned
        and not missing
        and structural_violations == 0
        and route_violations == 0
        and len(assigned) == len(expected)
    )

    full_metadata = dict(metadata or {})
    full_metadata.update(
        {
            "structural_violations": structural_violations,
            "route_violations": route_violations,
        }
    )

    return Solution(
        algorithm=algorithm,
        routes=routes,
        unassigned_delivery_ids=unassigned,
        total_distance_km=total_distance_km,
        empty_distance_km=empty_distance_km,
        total_duration_min=total_duration_min,
        makespan_min=makespan_min,
        objective_value=objective_value,
        feasible=feasible,
        metadata=full_metadata,
    )
