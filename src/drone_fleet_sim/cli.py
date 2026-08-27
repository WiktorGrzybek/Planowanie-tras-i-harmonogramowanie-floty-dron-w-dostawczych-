from __future__ import annotations

import argparse
from pathlib import Path

from .algorithms import GeneticAlgorithmConfig, solve_genetic, solve_nearest_neighbor
from .database import ScenarioRepository
from .experiments import run_experiment_directory
from .reporting import save_comparison_csv, save_solution_json
from .scenario_io import load_scenario
from .visualization import plot_convergence, plot_solution


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="drone-fleet-sim",
        description="Symulator tras i harmonogramowania floty dronów.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    run = subparsers.add_parser("run", help="Uruchom algorytm dla pliku scenariusza JSON.")
    run.add_argument("scenario", type=Path)
    run.add_argument("--algorithm", choices=("nn", "ga", "both"), default="both")
    run.add_argument("--output", type=Path, default=Path("results/run"))
    run.add_argument("--seed", type=int, default=42)
    run.add_argument("--population", type=int, default=80)
    run.add_argument("--generations", type=int, default=160)

    database = subparsers.add_parser("init-db", help="Zapisz scenariusze JSON do SQLite.")
    database.add_argument("database", type=Path)
    database.add_argument("scenario_directory", type=Path)

    experiment = subparsers.add_parser("experiment", help="Uruchom serię eksperymentów.")
    experiment.add_argument("scenario_directory", type=Path)
    experiment.add_argument("--output", type=Path, default=Path("results/experiment.csv"))
    experiment.add_argument("--repetitions", type=int, default=5)

    return parser


def _run(args: argparse.Namespace) -> int:
    scenario = load_scenario(args.scenario)
    output: Path = args.output
    output.mkdir(parents=True, exist_ok=True)
    solutions = []

    if args.algorithm in ("nn", "both"):
        nn = solve_nearest_neighbor(scenario)
        solutions.append(nn)
        save_solution_json(nn, output / "nearest_neighbor.json")
        plot_solution(scenario, nn, output / "nearest_neighbor.png")

    if args.algorithm in ("ga", "both"):
        config = GeneticAlgorithmConfig(
            seed=args.seed,
            population_size=args.population,
            generations=args.generations,
        )
        result = solve_genetic(scenario, config)
        solutions.append(result.solution)
        save_solution_json(result.solution, output / "genetic_algorithm.json")
        plot_solution(scenario, result.solution, output / "genetic_algorithm.png")
        plot_convergence(result.best_history, result.mean_history, output / "convergence.png")

    save_comparison_csv(solutions, output / "comparison.csv")
    for solution in solutions:
        print(
            f"{solution.algorithm}: objective={solution.objective_value:.3f}, "
            f"distance={solution.total_distance_km:.3f} km, "
            f"makespan={solution.makespan_min:.3f} min, feasible={solution.feasible}"
        )
    return 0


def _init_db(args: argparse.Namespace) -> int:
    repository = ScenarioRepository(args.database)
    repository.initialize()
    paths = sorted(args.scenario_directory.glob("*.json"))
    for path in paths:
        scenario = load_scenario(path)
        repository.save(scenario)
        print(f"Zapisano scenariusz: {scenario.name}")
    return 0


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()
    if args.command == "run":
        return _run(args)
    if args.command == "init-db":
        return _init_db(args)
    if args.command == "experiment":
        run_experiment_directory(
            args.scenario_directory,
            args.output,
            repetitions=args.repetitions,
        )
        print(f"Zapisano wyniki: {args.output}")
        return 0
    parser.error("Nieobsługiwane polecenie.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
