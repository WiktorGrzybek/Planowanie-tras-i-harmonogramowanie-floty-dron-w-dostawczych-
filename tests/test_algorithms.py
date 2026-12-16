from dataclasses import replace
from functools import partial

import pytest

from drone_fleet_sim.algorithms import GeneticAlgorithmConfig, solve_genetic, solve_nearest_neighbor
from drone_fleet_sim.algorithms import genetic
from drone_fleet_sim.evaluation import build_drone_schedule, cached_schedule_builder
from drone_fleet_sim.models import Delivery, Drone, Scenario
from drone_fleet_sim.objective import ObjectiveConfig, ObjectiveMetric
from drone_fleet_sim.algorithms.genetic import _mean_population_fitness, decode_permutation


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
            Drone("D1", 40.0, 10.0, 2.0, 2, turnaround_time_min=3.0),
            Drone("D2", 40.0, 10.0, 2.0, 2, turnaround_time_min=3.0),
        ),
    )


def one_drone_multi_trip_scenario() -> Scenario:
    return Scenario(
        name="one_drone_multi_trip",
        depot_x=0.0,
        depot_y=0.0,
        deliveries=(
            Delivery("A", 1.0, 0.0, 0.6),
            Delivery("B", 2.0, 0.0, 0.6),
            Delivery("C", 3.0, 0.0, 0.6),
        ),
        drones=(
            Drone(
                "D1",
                speed_kmh=60.0,
                max_range_km=10.0,
                max_payload_kg=1.2,
                max_deliveries=2,
                turnaround_time_min=4.0,
            ),
        ),
    )


def assert_unique_complete(solution, expected_count: int = 4) -> None:
    assigned = [
        delivery_id
        for schedule in solution.schedules
        for trip in schedule.trips
        for delivery_id in trip.delivery_ids
    ]
    assert len(assigned) == len(set(assigned)) == expected_count
    assert not solution.unassigned_delivery_ids
    assert solution.feasible


def test_nearest_neighbor_returns_feasible_complete_solution() -> None:
    solution = solve_nearest_neighbor(simple_scenario())
    assert_unique_complete(solution)


def test_nearest_neighbor_reuses_a_drone_for_multiple_trips() -> None:
    solution = solve_nearest_neighbor(one_drone_multi_trip_scenario())

    assert_unique_complete(solution, expected_count=3)
    assert len(solution.schedules[0].trips) == 2


def test_nearest_neighbor_does_not_use_priority_in_selection() -> None:
    scenario = Scenario(
        name="priority_ignored",
        depot_x=0.0,
        depot_y=0.0,
        deliveries=(
            Delivery("near", 1.0, 0.0, priority=1),
            Delivery("far_high_priority", 4.0, 0.0, priority=100),
        ),
        drones=(Drone("D1", 60.0, 20.0, 5.0, 2),),
    )

    solution = solve_nearest_neighbor(scenario)

    assert solution.schedules[0].trips[0].delivery_ids[0] == "near"


def test_genetic_algorithm_is_reproducible_valid_and_multi_trip() -> None:
    config = GeneticAlgorithmConfig(population_size=20, generations=30, seed=7)
    scenario = one_drone_multi_trip_scenario()

    first = solve_genetic(scenario, config)
    second = solve_genetic(scenario, config)

    assert_unique_complete(first.solution, expected_count=3)
    assert len(first.solution.schedules[0].trips) == 2
    assert first.solution.objective_value == second.solution.objective_value
    assert first.best_history == second.best_history
    assert first.fitness_evaluation_requests == (
        config.population_size * first.generations_executed
    )
    assert first.unique_chromosomes_evaluated <= first.fitness_evaluation_requests
    assert first.early_stopped == (
        first.generations_executed < config.generations
    )


def test_both_algorithms_support_makespan_as_separate_objective() -> None:
    objective = ObjectiveConfig(ObjectiveMetric.MAKESPAN)
    config = GeneticAlgorithmConfig(population_size=12, generations=8, seed=11)

    nn = solve_nearest_neighbor(simple_scenario(), objective)
    ga = solve_genetic(simple_scenario(), config, objective).solution

    assert nn.objective_metric == "makespan"
    assert ga.objective_metric == "makespan"
    assert nn.objective_value == nn.makespan_min
    assert ga.objective_value == ga.makespan_min


def test_nearest_neighbor_changes_schedule_for_makespan() -> None:
    scenario = Scenario(
        name="objective_counterexample",
        depot_x=0.0,
        depot_y=0.0,
        deliveries=(
            Delivery("A", 3.0, 0.0),
            Delivery("B", 4.0, 0.0),
        ),
        drones=(
            Drone("D1", 60.0, 20.0, 5.0, 2),
            Drone("D2", 60.0, 20.0, 5.0, 2),
        ),
    )

    distance_solution = solve_nearest_neighbor(
        scenario, ObjectiveConfig(ObjectiveMetric.TOTAL_DISTANCE)
    )
    makespan_solution = solve_nearest_neighbor(
        scenario, ObjectiveConfig(ObjectiveMetric.MAKESPAN)
    )

    distance_active = sum(bool(schedule.trips) for schedule in distance_solution.schedules)
    makespan_active = sum(bool(schedule.trips) for schedule in makespan_solution.schedules)
    assert distance_active == 1
    assert makespan_active == 2
    assert makespan_solution.makespan_min < distance_solution.makespan_min


def test_genetic_default_initialization_is_independent_from_nn(monkeypatch) -> None:
    def forbidden_seed(*_args, **_kwargs):
        raise AssertionError("NN nie może zasiewać domyślnego wariantu GA")

    monkeypatch.setattr(
        "drone_fleet_sim.algorithms.genetic._nearest_neighbor_seed", forbidden_seed
    )
    config = GeneticAlgorithmConfig(
        population_size=6,
        generations=2,
        elite_size=1,
        stagnation_generations=2,
        seed=9,
    )

    result = solve_genetic(simple_scenario(), config)

    assert result.solution.metadata["initialization"] == "random"


def test_nearest_neighbor_initialization_is_explicit(monkeypatch) -> None:
    def forbidden_seed(*_args, **_kwargs):
        raise RuntimeError("seed wywołany")

    monkeypatch.setattr(
        "drone_fleet_sim.algorithms.genetic._nearest_neighbor_seed", forbidden_seed
    )
    config = GeneticAlgorithmConfig(
        population_size=6,
        generations=2,
        elite_size=1,
        initialization="nearest_neighbor",
    )

    with pytest.raises(RuntimeError, match="seed wywołany"):
        solve_genetic(simple_scenario(), config)


def test_population_mean_counts_duplicate_chromosomes() -> None:
    chromosome_a = ("A", "B")
    chromosome_b = ("B", "A")
    population = [chromosome_a, chromosome_a, chromosome_b]
    fitness = {chromosome_a: 1.0, chromosome_b: 7.0}

    assert _mean_population_fitness(population, fitness) == 3.0


@pytest.mark.parametrize("metric", list(ObjectiveMetric))
def test_genetic_cache_preserves_winner_without_decoding_twice(monkeypatch, metric):
    scenario = simple_scenario()
    objective = ObjectiveConfig(metric)
    config = GeneticAlgorithmConfig(population_size=12, generations=8, seed=7)
    original = genetic._decode_permutation
    evaluated = {}

    def record(scenario, chromosome, *args):
        assert chromosome not in evaluated
        evaluated[chromosome] = original(scenario, chromosome, *args)
        return evaluated[chromosome]

    monkeypatch.setattr(genetic, "_decode_permutation", record)
    result = solve_genetic(scenario, config, objective)
    winner = tuple(result.solution.metadata["chromosome"])
    assert result.unique_chromosomes_evaluated == len(evaluated)
    assert len(evaluated) < result.fitness_evaluation_requests
    assert result.solution.schedules == evaluated[winner].schedules
    assert result.solution.objective_value == min(s.objective_value for s in evaluated.values())


def test_last_generation_does_not_create_unused_children(monkeypatch):
    def unexpected_selection(*args):
        pytest.fail("Po ostatniej ocenie nie tworzymy kolejnej populacji.")

    monkeypatch.setattr(genetic, "_tournament_select", unexpected_selection)
    result = solve_genetic(simple_scenario(), GeneticAlgorithmConfig(generations=1))
    assert result.generations_executed == 1
    assert not result.early_stopped


def test_decoder_rejects_duplicate_and_missing_delivery() -> None:
    with pytest.raises(ValueError, match="duplikaty: A.*brakujące: B"):
        decode_permutation(simple_scenario(), ("A", "A", "C", "D"))


def test_decoder_rejects_missing_delivery() -> None:
    with pytest.raises(ValueError, match="brakujące: D"):
        decode_permutation(simple_scenario(), ("A", "B", "C"))


def test_decoder_rejects_unknown_delivery() -> None:
    with pytest.raises(ValueError, match="nieznane: X"):
        decode_permutation(simple_scenario(), ("A", "B", "C", "D", "X"))


def test_unreachable_delivery_is_unassigned_by_both_algorithms() -> None:
    scenario = Scenario(
        name="unreachable",
        depot_x=0.0,
        depot_y=0.0,
        deliveries=(Delivery("far", 100.0, 0.0),),
        drones=(Drone("D1", 40.0, 10.0, 2.0, 2),),
    )
    config = GeneticAlgorithmConfig(
        population_size=4,
        generations=2,
        elite_size=1,
        stagnation_generations=2,
    )

    nn = solve_nearest_neighbor(scenario)
    ga = solve_genetic(scenario, config).solution

    assert nn.unassigned_delivery_ids == ("far",)
    assert ga.unassigned_delivery_ids == ("far",)
    assert not nn.feasible
    assert not ga.feasible


def test_empty_scenario_is_feasible_for_both_algorithms() -> None:
    scenario = Scenario(
        name="empty",
        depot_x=0.0,
        depot_y=0.0,
        deliveries=(),
        drones=(Drone("D1", 40.0, 10.0, 2.0, 2),),
    )

    nn = solve_nearest_neighbor(scenario)
    ga = solve_genetic(scenario).solution

    assert nn.feasible and ga.feasible
    assert nn.objective_value == 0.0
    assert ga.objective_value == 0.0


@pytest.mark.parametrize("metric", list(ObjectiveMetric))
def test_cached_planning_matches_full_recalculation(monkeypatch, metric):
    scenario = one_drone_multi_trip_scenario()
    objective = ObjectiveConfig(metric)
    config = GeneticAlgorithmConfig(population_size=8, generations=4, seed=13)

    nn = solve_nearest_neighbor(scenario, objective)
    ga = solve_genetic(scenario, config, objective)

    def uncached(scenario):
        return partial(build_drone_schedule, scenario)

    for module in ("nearest_neighbor", "genetic"):
        monkeypatch.setattr(
            f"drone_fleet_sim.algorithms.{module}.cached_schedule_builder", uncached
        )
    assert solve_nearest_neighbor(scenario, objective) == nn
    assert solve_genetic(scenario, config, objective) == ga


def test_cached_schedules_are_local_to_the_edited_scenario():
    scenario = simple_scenario()
    drone = scenario.drones[0]
    original = cached_schedule_builder(scenario)
    trips = (("A", "B"), ("C",))
    plan = original(drone, trips)
    assert original(drone, trips) is plan
    # Zmieniona ostatnia misja zachowuje obliczony plan wcześniejszej misji.
    assert original(drone, (trips[0], ("D",))).trips[0] is plan.trips[0]

    moved = replace(scenario, depot_x=9.0)
    recomputed = cached_schedule_builder(moved)(drone, trips)
    assert recomputed == build_drone_schedule(moved, drone, trips)
    assert recomputed.total_distance_km != plan.total_distance_km
