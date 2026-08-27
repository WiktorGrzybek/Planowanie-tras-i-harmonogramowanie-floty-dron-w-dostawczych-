from __future__ import annotations

from ..evaluation import build_route_plan, evaluate_solution
from ..geometry import euclidean_distance
from ..models import Scenario, Solution
from ..objective import ObjectiveWeights


def solve_nearest_neighbor(
    scenario: Scenario,
    weights: ObjectiveWeights | None = None,
) -> Solution:
    """Flotowa heurystyka najbliższego sąsiada.

    Algorytm wykonuje rundy po dronach. W każdej rundzie dron z krótszą
    dotychczasową trasą dobiera najbliższe jeszcze nieobsłużone zlecenie,
    o ile dołączenie go zachowuje zasięg, udźwig i limit liczby dostaw.
    """

    routes: dict[str, list[str]] = {drone.id: [] for drone in scenario.drones}
    unassigned = {delivery.id for delivery in scenario.deliveries}
    deliveries = scenario.delivery_map()

    while unassigned:
        progress = False
        ordered_drones = sorted(
            scenario.drones,
            key=lambda drone: (
                build_route_plan(scenario, drone, routes[drone.id]).completion_time_min,
                drone.id,
            ),
        )

        for drone in ordered_drones:
            current_route = routes[drone.id]
            if len(current_route) >= drone.max_deliveries:
                continue

            if current_route:
                last = deliveries[current_route[-1]]
                current_point = (last.x, last.y)
            else:
                current_point = scenario.depot

            candidates: list[tuple[float, str]] = []
            for delivery_id in sorted(unassigned):
                candidate_route = [*current_route, delivery_id]
                candidate_plan = build_route_plan(scenario, drone, candidate_route)
                if candidate_plan.feasible:
                    delivery = deliveries[delivery_id]
                    direct_distance = euclidean_distance(
                        current_point, (delivery.x, delivery.y)
                    )
                    # Priorytet jest słabym modyfikatorem odległości: wyższy priorytet
                    # lekko preferuje zlecenie, ale nie dominuje kryterium przestrzennego.
                    score = direct_distance / max(1, delivery.priority)
                    candidates.append((score, delivery_id))

            if not candidates:
                continue

            _, selected_id = min(candidates, key=lambda item: (item[0], item[1]))
            current_route.append(selected_id)
            unassigned.remove(selected_id)
            progress = True

            if not unassigned:
                break

        if not progress:
            break

    return evaluate_solution(
        scenario=scenario,
        routes_by_drone=routes,
        unassigned_delivery_ids=unassigned,
        algorithm="nearest_neighbor",
        weights=weights,
        metadata={"round_robin": True},
    )
