from drone_fleet_sim.algorithms import GeneticAlgorithmConfig, solve_genetic, solve_nearest_neighbor
from drone_fleet_sim.models import Delivery, Drone, Scenario


def simple_scenario() -> Scenario:
    return Scenario(
        name="test",
        depot_x=0.0,
        depot_y=0.0,
        deliveries=(
            Delivery("A", 1.0, 0.0, 0.5),
            Delivery("B", 2.0, 0.0, 0.5),
            Delivery("C", -1.0, 0.0, 0.5),
            Delivery("D", -2.0, 0.0, 0.5),
        ),
        drones=(
            Drone("D1", 40.0, 10.0, 2.0, 4),
            Drone("D2", 40.0, 10.0, 2.0, 4),
        ),
    )


def assert_unique_complete(solution) -> None:
    assigned = [item for route in solution.routes for item in route.delivery_ids]
    assert len(assigned) == len(set(assigned)) == 4
    assert not solution.unassigned_delivery_ids
    assert solution.feasible


def test_nearest_neighbor_returns_feasible_complete_solution() -> None:
    solution = solve_nearest_neighbor(simple_scenario())
    assert_unique_complete(solution)


def test_genetic_algorithm_is_reproducible_and_valid() -> None:
    config = GeneticAlgorithmConfig(population_size=20, generations=30, seed=7)
    first = solve_genetic(simple_scenario(), config)
    second = solve_genetic(simple_scenario(), config)
    assert_unique_complete(first.solution)
    assert first.solution.objective_value == second.solution.objective_value
    assert first.best_history == second.best_history
