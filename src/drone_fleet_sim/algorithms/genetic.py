from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from math import isfinite
from typing import Iterable

import numpy as np

from ..evaluation import build_drone_schedule, evaluate_solution
from ..models import DroneSchedule, Scenario, Solution
from ..objective import ObjectiveConfig, ObjectiveMetric
from .nearest_neighbor import solve_nearest_neighbor


@dataclass(frozen=True, slots=True)
class GeneticAlgorithmConfig:
    population_size: int = 80
    generations: int = 160
    crossover_rate: float = 0.90
    mutation_rate: float = 0.25
    tournament_size: int = 3
    elite_size: int = 4
    stagnation_generations: int = 45
    seed: int = 42
    initialization: str = "random"

    def validate(self) -> None:
        if self.population_size < 4:
            raise ValueError("Populacja musi zawierać co najmniej 4 osobniki.")
        if self.generations < 1:
            raise ValueError("Liczba pokoleń musi być dodatnia.")
        if not 0 <= self.crossover_rate <= 1:
            raise ValueError("crossover_rate musi należeć do [0, 1].")
        if not 0 <= self.mutation_rate <= 1:
            raise ValueError("mutation_rate musi należeć do [0, 1].")
        if self.tournament_size < 2:
            raise ValueError("Turniej musi obejmować co najmniej 2 osobniki.")
        if not 1 <= self.elite_size < self.population_size:
            raise ValueError("elite_size musi być dodatnie i mniejsze od populacji.")
        if self.stagnation_generations < 1:
            raise ValueError("Limit stagnacji musi być dodatni.")
        if not isfinite(self.crossover_rate) or not isfinite(self.mutation_rate):
            raise ValueError("Prawdopodobieństwa GA muszą być skończone.")
        if self.initialization not in {"random", "nearest_neighbor"}:
            raise ValueError(
                "initialization musi mieć wartość 'random' albo 'nearest_neighbor'."
            )


@dataclass(frozen=True, slots=True)
class GeneticResult:
    solution: Solution
    best_history: tuple[float, ...]
    mean_history: tuple[float, ...]
    generations_executed: int
    fitness_evaluation_requests: int
    unique_chromosomes_evaluated: int
    early_stopped: bool


def _projected_metrics(
    schedules: dict[str, DroneSchedule],
    drone_id: str,
    candidate_schedule: DroneSchedule,
) -> tuple[float, float]:
    total_distance = sum(
        candidate_schedule.total_distance_km
        if schedule_id == drone_id
        else schedule.total_distance_km
        for schedule_id, schedule in schedules.items()
    )
    completion_times = [
        candidate_schedule.completion_time_min
        if schedule_id == drone_id
        else schedule.completion_time_min
        for schedule_id, schedule in schedules.items()
    ]
    makespan = max(
        (value for value in completion_times if value is not None),
        default=0.0,
    )
    return total_distance, makespan


def _candidate_key(
    schedules: dict[str, DroneSchedule],
    drone_id: str,
    candidate_schedule: DroneSchedule,
    objective: ObjectiveConfig,
    operation: str,
) -> tuple[float, float, int, str, str]:
    total_distance, makespan = _projected_metrics(
        schedules, drone_id, candidate_schedule
    )
    trip_count = sum(
        len(candidate_schedule.trips)
        if schedule_id == drone_id
        else len(schedule.trips)
        for schedule_id, schedule in schedules.items()
    )
    if objective.normalized_metric is ObjectiveMetric.TOTAL_DISTANCE:
        return total_distance, makespan, trip_count, drone_id, operation
    return makespan, total_distance, trip_count, drone_id, operation


def decode_permutation(
    scenario: Scenario,
    chromosome: Iterable[str],
    objective: ObjectiveConfig | None = None,
    algorithm: str = "genetic_algorithm",
) -> Solution:
    """Dekoduj permutację do wykonalnego harmonogramu wielomisyjnego.

    Dla każdego genu dekoder porównuje dopisanie dostawy do ostatniej misji
    oraz rozpoczęcie nowej misji każdego drona. Wybiera ruch najlepszy według
    jednego, jawnie wybranego kryterium; priorytet dostawy nie wpływa na ocenę.
    """

    objective = objective or ObjectiveConfig()
    objective.validate()
    expected = {delivery.id for delivery in scenario.deliveries}
    chromosome_tuple = tuple(chromosome)
    counts = Counter(chromosome_tuple)
    unknown = set(chromosome_tuple) - expected
    duplicates = sorted(gene for gene, count in counts.items() if count > 1)
    missing = expected - set(chromosome_tuple)
    errors: list[str] = []
    if unknown:
        errors.append("nieznane: " + ", ".join(sorted(unknown)))
    if duplicates:
        errors.append("duplikaty: " + ", ".join(duplicates))
    if missing:
        errors.append("brakujące: " + ", ".join(sorted(missing)))
    if errors:
        raise ValueError(
            "Chromosom musi być dokładną permutacją dostaw ("
            + "; ".join(errors)
            + ")."
        )

    trips_by_drone: dict[str, list[list[str]]] = {
        drone.id: [] for drone in scenario.drones
    }
    schedules = {
        drone.id: build_drone_schedule(scenario, drone, ())
        for drone in scenario.drones
    }
    unassigned: list[str] = []

    for delivery_id in chromosome_tuple:
        candidates: list[
            tuple[
                tuple[float, float, int, str, str],
                str,
                list[list[str]],
                DroneSchedule,
            ]
        ] = []
        for drone in scenario.drones:
            current_trips = trips_by_drone[drone.id]

            if current_trips:
                appended_trips = [list(trip) for trip in current_trips]
                appended_trips[-1].append(delivery_id)
                appended_schedule = build_drone_schedule(
                    scenario, drone, appended_trips
                )
                if appended_schedule.feasible:
                    candidates.append(
                        (
                            _candidate_key(
                                schedules,
                                drone.id,
                                appended_schedule,
                                objective,
                                "append",
                            ),
                            drone.id,
                            appended_trips,
                            appended_schedule,
                        )
                    )

            new_trip_schedule_data = [
                *[list(trip) for trip in current_trips],
                [delivery_id],
            ]
            new_trip_schedule = build_drone_schedule(
                scenario, drone, new_trip_schedule_data
            )
            if new_trip_schedule.feasible:
                candidates.append(
                    (
                        _candidate_key(
                            schedules,
                            drone.id,
                            new_trip_schedule,
                            objective,
                            "new_trip",
                        ),
                        drone.id,
                        new_trip_schedule_data,
                        new_trip_schedule,
                    )
                )

        if not candidates:
            unassigned.append(delivery_id)
            continue

        _, selected_drone_id, selected_trips, selected_schedule = min(
            candidates, key=lambda item: item[0]
        )
        trips_by_drone[selected_drone_id] = selected_trips
        schedules[selected_drone_id] = selected_schedule

    return evaluate_solution(
        scenario=scenario,
        trips_by_drone=trips_by_drone,
        unassigned_delivery_ids=unassigned,
        algorithm=algorithm,
        objective=objective,
        metadata={"multi_trip": True, "priority_used": False},
    )


def _ordered_crossover(
    parent_a: tuple[str, ...],
    parent_b: tuple[str, ...],
    rng: np.random.Generator,
) -> tuple[str, ...]:
    size = len(parent_a)
    if size < 2:
        return parent_a
    left, right = sorted(rng.choice(size, size=2, replace=False).tolist())
    if left == right:
        right = min(size, left + 1)

    child: list[str | None] = [None] * size
    child[left:right] = parent_a[left:right]
    preserved = set(parent_a[left:right])
    fill = [gene for gene in parent_b if gene not in preserved]
    fill_index = 0
    for index in list(range(right, size)) + list(range(0, left)):
        child[index] = fill[fill_index]
        fill_index += 1
    return tuple(gene for gene in child if gene is not None)


def _mutate(
    chromosome: tuple[str, ...],
    rng: np.random.Generator,
) -> tuple[str, ...]:
    size = len(chromosome)
    if size < 2:
        return chromosome
    genes = list(chromosome)
    left, right = sorted(rng.choice(size, size=2, replace=False).tolist())
    if rng.random() < 0.5:
        genes[left], genes[right] = genes[right], genes[left]
    else:
        genes[left : right + 1] = reversed(genes[left : right + 1])
    return tuple(genes)


def _tournament_select(
    population: list[tuple[str, ...]],
    fitness: dict[tuple[str, ...], float],
    size: int,
    rng: np.random.Generator,
) -> tuple[str, ...]:
    indices = rng.integers(0, len(population), size=size)
    contestants = [population[int(index)] for index in indices]
    return min(contestants, key=lambda chromosome: fitness[chromosome])


def _mean_population_fitness(
    population: list[tuple[str, ...]],
    fitness: dict[tuple[str, ...], float],
) -> float:
    """Policz średnią po osobnikach, a nie po unikalnych chromosomach."""

    return float(np.mean([fitness[chromosome] for chromosome in population]))


def _nearest_neighbor_seed(
    scenario: Scenario, objective: ObjectiveConfig
) -> tuple[str, ...]:
    solution = solve_nearest_neighbor(scenario, objective)
    ordered = [
        delivery_id
        for schedule in solution.schedules
        for trip in schedule.trips
        for delivery_id in trip.delivery_ids
    ]
    ordered.extend(solution.unassigned_delivery_ids)
    return tuple(ordered)


def solve_genetic(
    scenario: Scenario,
    config: GeneticAlgorithmConfig | None = None,
    objective: ObjectiveConfig | None = None,
) -> GeneticResult:
    config = config or GeneticAlgorithmConfig()
    objective = objective or ObjectiveConfig()
    config.validate()
    objective.validate()

    delivery_ids = tuple(delivery.id for delivery in scenario.deliveries)
    if not delivery_ids:
        empty = decode_permutation(scenario, (), objective)
        return GeneticResult(
            empty,
            (empty.objective_value,),
            (empty.objective_value,),
            0,
            0,
            0,
            False,
        )

    rng = np.random.default_rng(config.seed)
    population: list[tuple[str, ...]] = []
    if config.initialization == "nearest_neighbor":
        population.append(_nearest_neighbor_seed(scenario, objective))
    while len(population) < config.population_size:
        population.append(tuple(rng.permutation(delivery_ids).tolist()))

    cache: dict[tuple[str, ...], Solution] = {}

    def solution_for(chromosome: tuple[str, ...]) -> Solution:
        if chromosome not in cache:
            cache[chromosome] = decode_permutation(
                scenario, chromosome, objective
            )
        return cache[chromosome]

    best_history: list[float] = []
    mean_history: list[float] = []
    best_chromosome = population[0]
    best_value = float("inf")
    stagnant = 0
    executed = 0
    fitness_evaluation_requests = 0

    for generation in range(config.generations):
        executed = generation + 1
        fitness_evaluation_requests += len(population)
        fitness = {
            chromosome: solution_for(chromosome).objective_value
            for chromosome in population
        }
        ranked = sorted(population, key=lambda chromosome: fitness[chromosome])
        generation_best = ranked[0]
        generation_best_value = fitness[generation_best]
        best_history.append(generation_best_value)

        # Średnia obejmuje każdego osobnika, również powtarzające się chromosomy.
        mean_history.append(_mean_population_fitness(population, fitness))

        if generation_best_value < best_value - 1e-12:
            best_value = generation_best_value
            best_chromosome = generation_best
            stagnant = 0
        else:
            stagnant += 1

        if stagnant >= config.stagnation_generations:
            break

        next_population = ranked[: config.elite_size]
        while len(next_population) < config.population_size:
            parent_a = _tournament_select(
                population, fitness, config.tournament_size, rng
            )
            parent_b = _tournament_select(
                population, fitness, config.tournament_size, rng
            )
            if rng.random() < config.crossover_rate:
                child = _ordered_crossover(parent_a, parent_b, rng)
            else:
                child = parent_a
            if rng.random() < config.mutation_rate:
                child = _mutate(child, rng)
            next_population.append(child)
        population = next_population

    final_solution = solution_for(best_chromosome)
    early_stopped = executed < config.generations
    unique_chromosomes_evaluated = len(cache)
    final_metadata = dict(final_solution.metadata)
    final_metadata.update(
        {
            "population_size": config.population_size,
            "generations_executed": executed,
            "seed": config.seed,
            "initialization": config.initialization,
            "fitness_evaluation_requests": fitness_evaluation_requests,
            "unique_chromosomes_evaluated": unique_chromosomes_evaluated,
            "early_stopped": early_stopped,
            "chromosome": list(best_chromosome),
        }
    )
    final_solution = replace(final_solution, metadata=final_metadata)
    return GeneticResult(
        solution=final_solution,
        best_history=tuple(best_history),
        mean_history=tuple(mean_history),
        generations_executed=executed,
        fitness_evaluation_requests=fitness_evaluation_requests,
        unique_chromosomes_evaluated=unique_chromosomes_evaluated,
        early_stopped=early_stopped,
    )
