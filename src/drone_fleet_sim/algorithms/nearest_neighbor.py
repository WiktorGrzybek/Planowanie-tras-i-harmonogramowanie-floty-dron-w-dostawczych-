from __future__ import annotations

from ..evaluation import (
    TripSequences,
    cached_schedule_builder,
    evaluate_solution,
    projected_metrics,
)
from ..geometry import euclidean_distance
from ..models import DroneSchedule, Scenario, Solution
from ..objective import ObjectiveConfig, ObjectiveMetric


def _projected_key(
    schedules: dict[str, DroneSchedule],
    candidate_schedule: DroneSchedule,
    objective: ObjectiveConfig,
    neighbor_distance: float,
    delivery_id: str,
    operation: str,
) -> tuple[float, float, float, int, str, str, str]:
    drone_id = candidate_schedule.drone_id
    total_distance, makespan = projected_metrics(schedules, candidate_schedule)
    if objective.normalized_metric is ObjectiveMetric.TOTAL_DISTANCE:
        return (
            total_distance,
            makespan,
            neighbor_distance,
            len(candidate_schedule.trips),
            drone_id,
            delivery_id,
            operation,
        )
    return (
        makespan,
        total_distance,
        neighbor_distance,
        len(candidate_schedule.trips),
        drone_id,
        delivery_id,
        operation,
    )


def solve_nearest_neighbor(
    scenario: Scenario,
    objective: ObjectiveConfig | None = None,
) -> Solution:
    """Wielomisyjna heurystyka najbliższego sąsiada dla całej floty.

    Każda misja rozpoczyna się i kończy w bazie. Po powrocie ten sam dron może
    zostać użyty ponownie po upływie ``turnaround_time_min``. Priorytet dostawy
    jest celowo pomijany, aby kryteria obu porównywanych algorytmów były zgodne.
    """

    objective = objective or ObjectiveConfig()
    objective.validate()
    schedule_for = cached_schedule_builder(scenario)
    trips_by_drone: dict[str, TripSequences] = {
        drone.id: () for drone in scenario.drones
    }
    schedules = {
        drone.id: schedule_for(drone, ())
        for drone in scenario.drones
    }
    unassigned = {delivery.id for delivery in scenario.deliveries}

    deliveries = scenario.delivery_map()
    while unassigned:
        remaining = sorted(unassigned)
        candidates: list[
            tuple[
                tuple[float, float, float, int, str, str, str],
                str,
                str,
                TripSequences,
                DroneSchedule,
            ]
        ] = []
        for drone in scenario.drones:
            current_trips = trips_by_drone[drone.id]
            for delivery_id in remaining:
                delivery = deliveries[delivery_id]

                if current_trips and len(current_trips[-1]) < drone.max_deliveries:
                    last_id = current_trips[-1][-1]
                    last = deliveries[last_id]
                    appended_trips = (
                        *current_trips[:-1], (*current_trips[-1], delivery_id)
                    )
                    appended_schedule = schedule_for(drone, appended_trips)
                    if appended_schedule.feasible:
                        neighbor_distance = euclidean_distance(
                            (last.x, last.y), (delivery.x, delivery.y)
                        )
                        key = _projected_key(
                            schedules,
                            appended_schedule,
                            objective,
                            neighbor_distance,
                            delivery_id,
                            "append",
                        )
                        candidates.append(
                            (
                                key,
                                drone.id,
                                delivery_id,
                                appended_trips,
                                appended_schedule,
                            )
                        )

                new_trip_data = (*current_trips, (delivery_id,))
                new_trip_schedule = schedule_for(drone, new_trip_data)
                if new_trip_schedule.feasible:
                    neighbor_distance = euclidean_distance(
                        scenario.depot, (delivery.x, delivery.y)
                    )
                    key = _projected_key(
                        schedules,
                        new_trip_schedule,
                        objective,
                        neighbor_distance,
                        delivery_id,
                        "new_trip",
                    )
                    candidates.append(
                        (
                            key,
                            drone.id,
                            delivery_id,
                            new_trip_data,
                            new_trip_schedule,
                        )
                    )

        if not candidates:
            break

        _, selected_drone_id, selected_delivery_id, selected_trips, selected_schedule = min(
            candidates, key=lambda item: item[0]
        )
        trips_by_drone[selected_drone_id] = selected_trips
        schedules[selected_drone_id] = selected_schedule
        unassigned.remove(selected_delivery_id)

    return evaluate_solution(
        scenario=scenario,
        trips_by_drone=trips_by_drone,
        unassigned_delivery_ids=unassigned,
        algorithm="nearest_neighbor",
        objective=objective,
        metadata={"multi_trip": True, "priority_used": False},
    )
