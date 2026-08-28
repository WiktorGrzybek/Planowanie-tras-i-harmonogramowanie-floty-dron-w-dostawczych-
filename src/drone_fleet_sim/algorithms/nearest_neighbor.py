from __future__ import annotations

from ..evaluation import build_drone_schedule, evaluate_solution
from ..geometry import euclidean_distance
from ..models import DroneSchedule, Scenario, Solution
from ..objective import ObjectiveConfig, ObjectiveMetric


def _projected_key(
    schedules: dict[str, DroneSchedule],
    drone_id: str,
    candidate_schedule: DroneSchedule,
    objective: ObjectiveConfig,
    neighbor_distance: float,
    delivery_id: str,
    operation: str,
) -> tuple[float, float, float, int, str, str, str]:
    total_distance = sum(
        candidate_schedule.total_distance_km
        if schedule_id == drone_id
        else schedule.total_distance_km
        for schedule_id, schedule in schedules.items()
    )
    active_completion_times = [
        candidate_schedule.completion_time_min
        if schedule_id == drone_id
        else schedule.completion_time_min
        for schedule_id, schedule in schedules.items()
    ]
    makespan = max(
        (value for value in active_completion_times if value is not None),
        default=0.0,
    )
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
    trips_by_drone: dict[str, list[list[str]]] = {
        drone.id: [] for drone in scenario.drones
    }
    schedules = {
        drone.id: build_drone_schedule(scenario, drone, ())
        for drone in scenario.drones
    }
    unassigned = {delivery.id for delivery in scenario.deliveries}

    deliveries = scenario.delivery_map()
    while unassigned:
        candidates: list[
            tuple[
                tuple[float, float, float, int, str, str, str],
                str,
                str,
                list[list[str]],
                DroneSchedule,
            ]
        ] = []
        for drone in scenario.drones:
            current_trips = trips_by_drone[drone.id]
            for delivery_id in sorted(unassigned):
                delivery = deliveries[delivery_id]

                if current_trips:
                    appended_trips = [list(trip) for trip in current_trips]
                    last_id = appended_trips[-1][-1]
                    last = deliveries[last_id]
                    appended_trips[-1].append(delivery_id)
                    appended_schedule = build_drone_schedule(
                        scenario, drone, appended_trips
                    )
                    if appended_schedule.feasible:
                        neighbor_distance = euclidean_distance(
                            (last.x, last.y), (delivery.x, delivery.y)
                        )
                        key = _projected_key(
                            schedules,
                            drone.id,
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

                new_trip_data = [
                    *[list(trip) for trip in current_trips],
                    [delivery_id],
                ]
                new_trip_schedule = build_drone_schedule(
                    scenario, drone, new_trip_data
                )
                if new_trip_schedule.feasible:
                    neighbor_distance = euclidean_distance(
                        scenario.depot, (delivery.x, delivery.y)
                    )
                    key = _projected_key(
                        schedules,
                        drone.id,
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
