from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import numpy as np

from ..evaluation import build_route_plan, evaluate_solution
from ..models import Scenario, Solution
from ..objective import ObjectiveWeights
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


@dataclass(frozen=True, slots=True)
class GeneticResult:
    solution: Solution
    best_history: tuple[float, ...]
    mean_history: tuple[float, ...]
    generations_executed: int


def _incremental_assignment_score(
    scenario: Scenario,
    drone_id: str,
    current_route: list[str],
    delivery_id: str,
    weights: ObjectiveWeights,
) -> float | None:
    drone = scenario.drone_map()[drone_id]
    old_plan = build_route_plan(scenario, drone, current_route)
    new_plan = build_route_plan(scenario, drone, [*current_route, delivery_id])
    if not new_plan.feasible:
        return None

    delta_distance = new_plan.distance_km - old_plan.distance_km
    delta_empty = new_plan.empty_distance_km - old_plan.empty_distance_km
    # Czas zakończenia trasy pełni rolę miękkiego równoważenia obciążenia floty.
    return (
        weights.total_distance * delta_distance
        + weights.empty_distance * delta_empty
        + weights.makespan * new_plan.completion_time_min
    )


def decode_permutation(
    scenario: Scenario,
    chromosome: Iterable[str],
    weights: ObjectiveWeights | None = None,
    algorithm: str = "genetic_algorithm",
) -> Solution:
    """Dekoder permutacji do zestawu wykonalnych tras.

    Każdy gen jest identyfikatorem dostawy. Kolejność genów określa kolejność
    rozpatrywania zleceń. Dla każdego zlecenia wybierany jest dron o najmniejszym
    przyroście ważonego kosztu, który po dopisaniu zlecenia nadal spełnia ograniczenia.
    """

    weights = weights or ObjectiveWeights()
    routes: dict[str, list[str]] = {drone.id: [] for drone in scenario.drones}
    unassigned: list[str] = []

    for delivery_id in chromosome:
        candidates: list[tuple[float, str]] = []
        for drone in scenario.drones:
            score = _incremental_assignment_score(
                scenario, drone.id, routes[drone.id], delivery_id, weights
            )
            if score is not None:
                candidates.append((score, drone.id))

        if not candidates:
            unassigned.append(delivery_id)
            continue

        _, selected_drone_id = min(candidates, key=lambda item: (item[0], item[1]))
        routes[selected_drone_id].append(delivery_id)

    return evaluate_solution(
        scenario=scenario,
        routes_by_drone=routes,
        unassigned_delivery_ids=unassigned,
        algorithm=algorithm,
        weights=weights,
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


def _nearest_neighbor_seed(scenario: Scenario, weights: ObjectiveWeights) -> tuple[str, ...]:
    solution = solve_nearest_neighbor(scenario, weights)
    ordered = [delivery_id for route in solution.routes for delivery_id in route.delivery_ids]
    ordered.extend(solution.unassigned_delivery_ids)
    return tuple(ordered)


def solve_genetic(
    scenario: Scenario,
    config: GeneticAlgorithmConfig | None = None,
    weights: ObjectiveWeights | None = None,
) -> GeneticResult:
    config = config or GeneticAlgorithmConfig()
    weights = weights or ObjectiveWeights()
    config.validate()
    weights.validate()

    delivery_ids = tuple(delivery.id for delivery in scenario.deliveries)
    if not delivery_ids:
        empty = decode_permutation(scenario, (), weights)
        return GeneticResult(empty, (empty.objective_value,), (empty.objective_value,), 0)

    rng = np.random.default_rng(config.seed)
    population: list[tuple[str, ...]] = [_nearest_neighbor_seed(scenario, weights)]
    while len(population) < config.population_size:
        candidate = tuple(rng.permutation(delivery_ids).tolist())
        population.append(candidate)

    cache: dict[tuple[str, ...], Solution] = {}

    def solution_for(chromosome: tuple[str, ...]) -> Solution:
        if chromosome not in cache:
            cache[chromosome] = decode_permutation(scenario, chromosome, weights)
        return cache[chromosome]

    best_history: list[float] = []
    mean_history: list[float] = []
    best_chromosome = population[0]
    best_value = float("inf")
    stagnant = 0
    executed = 0

    for generation in range(config.generations):
        executed = generation + 1
        fitness = {chromosome: solution_for(chromosome).objective_value for chromosome in population}
        ranked = sorted(population, key=lambda chromosome: fitness[chromosome])
        generation_best = ranked[0]
        generation_best_value = fitness[generation_best]
        best_history.append(generation_best_value)
        mean_history.append(float(np.mean(list(fitness.values()))))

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
    final_metadata = dict(final_solution.metadata)
    final_metadata.update(
        {
            "population_size": config.population_size,
            "generations_executed": executed,
            "seed": config.seed,
            "chromosome": list(best_chromosome),
        }
    )
    final_solution = Solution(
        algorithm=final_solution.algorithm,
        routes=final_solution.routes,
        unassigned_delivery_ids=final_solution.unassigned_delivery_ids,
        total_distance_km=final_solution.total_distance_km,
        empty_distance_km=final_solution.empty_distance_km,
        total_duration_min=final_solution.total_duration_min,
        makespan_min=final_solution.makespan_min,
        objective_value=final_solution.objective_value,
        feasible=final_solution.feasible,
        metadata=final_metadata,
    )
    return GeneticResult(
        solution=final_solution,
        best_history=tuple(best_history),
        mean_history=tuple(mean_history),
        generations_executed=executed,
    )
