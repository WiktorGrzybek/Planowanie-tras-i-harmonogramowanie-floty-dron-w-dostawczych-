from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

from .algorithms import GeneticAlgorithmConfig, solve_genetic, solve_nearest_neighbor
from .benchmark_validation import (
    ResultValidationError,
    require_complete_validation_for_analysis,
    validate_benchmark_results,
)
from .configuration import load_application_config, load_experiment_protocol
from .database import ScenarioRepository
from .experiments import run_benchmark
from .generation import generate_benchmark
from .integrity import validate_benchmark
from .objective import ObjectiveMetric
from .reporting import save_comparison_csv, save_solution_json
from .progress import ProgressUpdate
from .reproducibility import GitStateError, require_clean_tracked_git
from .scenario_io import load_scenario


DEFAULT_CONFIG = Path("config/default.json")
DEFAULT_PROTOCOL = Path("config/experiment.json")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="drone-fleet-sim",
        description="Symulator tras i harmonogramowania floty dronów.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    gui = subparsers.add_parser("gui", help="Otwórz lokalny planer z mapą i harmonogramem.")
    gui.add_argument("--scenarios", type=Path, default=Path("data/scenarios"))
    gui.add_argument("--port", type=int, default=0, help="Port lokalny (0: wybierz dostępny).")
    gui.add_argument("--no-browser", action="store_true", help="Tylko wypisz adres planera.")

    run = subparsers.add_parser("run", help="Uruchom algorytm dla scenariusza JSON.")
    run.add_argument("scenario", type=Path)
    run.add_argument("--algorithm", choices=("nn", "ga", "both"), default="both")
    run.add_argument("--output", type=Path, default=Path("results/run"))
    run.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    run.add_argument("--seed", type=int)
    run.add_argument("--population", type=int)
    run.add_argument("--generations", type=int)
    run.add_argument("--initialization", choices=("random", "nearest_neighbor"))
    run.add_argument(
        "--objective",
        choices=tuple(metric.value for metric in ObjectiveMetric),
        help="Nadpisuje kryterium z pliku konfiguracji.",
    )

    database = subparsers.add_parser("init-db", help="Zapisz scenariusze JSON do SQLite.")
    database.add_argument("database", type=Path)
    database.add_argument("scenario_directory", type=Path)

    generate = subparsers.add_parser(
        "generate-benchmark",
        help="Utwórz rozłączne, deterministyczne zbiory tuning i test.",
    )
    generate.add_argument("--protocol", type=Path, default=DEFAULT_PROTOCOL)
    generate.add_argument("--output", type=Path, default=Path("data/generated"))
    generate.add_argument("--overwrite", action="store_true")

    validate = subparsers.add_parser(
        "validate-benchmark",
        help="Sprawdź manifest, hashe i wykonalność instancji benchmarku.",
    )
    validate.add_argument("scenario_directory", type=Path)
    validate.add_argument("--protocol", type=Path, default=DEFAULT_PROTOCOL)

    tune = subparsers.add_parser(
        "tune",
        help="Strojenie siatki GA wyłącznie na zbiorze tuningowym.",
    )
    tune.add_argument(
        "scenario_directory", type=Path, nargs="?", default=Path("data/generated")
    )
    tune.add_argument("--output", type=Path, default=Path("results/tuning"))
    tune.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    tune.add_argument("--protocol", type=Path, default=DEFAULT_PROTOCOL)
    tune.add_argument("--no-resume", action="store_true")

    validate_tuning = subparsers.add_parser(
        "validate-tuning",
        help="Sprawdź kompletność i integralność pełnego strojenia GA.",
    )
    validate_tuning.add_argument("output_directory", type=Path)
    validate_tuning.add_argument(
        "--scenarios", type=Path, default=Path("data/generated")
    )
    validate_tuning.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    validate_tuning.add_argument("--protocol", type=Path, default=DEFAULT_PROTOCOL)

    benchmark = subparsers.add_parser(
        "benchmark",
        help="Uruchom NN i wielokrotne GA z checkpointem CSV.",
    )
    benchmark.add_argument(
        "scenario_directory", type=Path, nargs="?", default=Path("data/generated")
    )
    benchmark.add_argument("--output", type=Path, default=Path("results/benchmark_test"))
    benchmark.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    benchmark.add_argument("--protocol", type=Path, default=DEFAULT_PROTOCOL)
    benchmark.add_argument(
        "--tuned-config",
        type=Path,
        help="Plik selected_ga_config.json utworzony przez polecenie tune.",
    )
    benchmark.add_argument("--split", choices=("tuning", "test"), default="test")
    benchmark.add_argument("--repetitions", type=int)
    benchmark.add_argument(
        "--objective",
        choices=("both", *(metric.value for metric in ObjectiveMetric)),
        default="both",
    )
    benchmark.add_argument(
        "--no-resume",
        action="store_true",
        help="Nie wznawiaj istniejącego pliku (wymaga pustego katalogu wyników).",
    )
    benchmark.add_argument(
        "--max-new-rows",
        type=int,
        help="Zakończ sesję po zapisaniu N nowych pełnych wierszy.",
    )

    validate_results = subparsers.add_parser(
        "validate-results",
        help="Sprawdź kompletność i integralność benchmarku testowego.",
    )
    validate_results.add_argument("output_directory", type=Path)
    validate_results.add_argument(
        "--scenarios", type=Path, default=Path("data/generated")
    )
    validate_results.add_argument("--protocol", type=Path, default=DEFAULT_PROTOCOL)
    validate_results.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    validate_results.add_argument("--tuned-config", type=Path, required=True)

    analyze = subparsers.add_parser(
        "analyze",
        help="Agreguj GA na poziomie scenariusza i wykonaj testy parowane.",
    )
    analyze.add_argument("raw_results", type=Path)
    analyze.add_argument("--output", type=Path, default=Path("results/analysis"))
    analyze.add_argument("--bootstrap-seed", type=int, default=20260828)
    analyze.add_argument("--bootstrap-samples", type=int, default=10_000)
    analyze.add_argument(
        "--allow-incomplete",
        action="store_true",
        help="Zezwól na wyraźnie diagnostyczną analizę niepełnych danych.",
    )

    preflight = subparsers.add_parser(
        "preflight",
        help="Uruchom diagnostyczny przepływ przed długim eksperymentem.",
    )
    preflight.add_argument("--protocol", type=Path, default=DEFAULT_PROTOCOL)
    preflight.add_argument("--scenarios", type=Path, default=Path("data/generated"))
    preflight.add_argument("--output", type=Path, default=Path("results/preflight"))
    preflight.add_argument("--config", type=Path, default=DEFAULT_CONFIG)

    return parser


def _run(args: argparse.Namespace) -> int:
    from .visualization import plot_convergence, plot_schedule_timeline, plot_solution

    app_config = load_application_config(args.config)
    scenario = load_scenario(args.scenario)
    output: Path = args.output
    output.mkdir(parents=True, exist_ok=True)
    objective = app_config.objective
    if args.objective is not None:
        objective = replace(objective, metric=args.objective)
    ga_config = app_config.genetic_algorithm
    overrides = {
        key: value
        for key, value in {
            "seed": args.seed,
            "population_size": args.population,
            "generations": args.generations,
            "initialization": args.initialization,
        }.items()
        if value is not None
    }
    ga_config = replace(ga_config, **overrides)
    ga_config.validate()
    solutions = []

    if args.algorithm in ("nn", "both"):
        nn = solve_nearest_neighbor(scenario, objective)
        solutions.append(nn)
        save_solution_json(nn, output / "nearest_neighbor.json")
        plot_solution(scenario, nn, output / "nearest_neighbor.png")
        plot_schedule_timeline(
            scenario, nn, output / "nearest_neighbor_schedule.png"
        )

    if args.algorithm in ("ga", "both"):
        result = solve_genetic(scenario, ga_config, objective)
        solutions.append(result.solution)
        save_solution_json(result.solution, output / "genetic_algorithm.json")
        plot_solution(scenario, result.solution, output / "genetic_algorithm.png")
        plot_schedule_timeline(
            scenario,
            result.solution,
            output / "genetic_algorithm_schedule.png",
        )
        plot_convergence(
            result.best_history,
            result.mean_history,
            output / "convergence.png",
            result.solution.objective_metric,
        )

    save_comparison_csv(solutions, output / "comparison.csv")
    for solution in solutions:
        print(
            f"{solution.algorithm}: {solution.objective_metric}="
            f"{solution.objective_value:.3f}, "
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


def _generate_benchmark(args: argparse.Namespace) -> int:
    protocol = load_experiment_protocol(args.protocol)
    manifest = generate_benchmark(protocol, args.output, overwrite=args.overwrite)
    counts = manifest["counts"]
    print(
        f"Wygenerowano {counts['tuning']} scenariuszy tuningowych i "
        f"{counts['test']} testowych. Manifest: {args.output / 'manifest.json'}"
    )
    return 0


def _validate_benchmark(args: argparse.Namespace) -> int:
    protocol = load_experiment_protocol(args.protocol)
    report = validate_benchmark(args.scenario_directory, protocol)
    print(
        "Benchmark poprawny: "
        f"tuning={report.tuning_count}, test={report.test_count}, "
        f"łącznie={report.total_count}, manifest_sha256={report.manifest_sha256}"
    )
    return 0


def _benchmark(args: argparse.Namespace) -> int:
    from .tuning import validate_tuning_results

    if args.split == "test":
        require_clean_tracked_git()
    app_config = load_application_config(args.config)
    protocol = load_experiment_protocol(args.protocol)
    if args.split == "test":
        if args.tuned_config is None:
            raise ResultValidationError(
                "Finalny benchmark split=test wymaga --tuned-config."
            )
        if args.objective != "both":
            raise ResultValidationError(
                "Finalny benchmark split=test wymaga obu celów."
            )
        if (
            args.repetitions is not None
            and args.repetitions != protocol.ga_repetitions
        ):
            raise ResultValidationError(
                f"Finalny benchmark wymaga {protocol.ga_repetitions} powtórzeń."
            )
        validate_tuning_results(
            args.tuned_config.parent,
            args.scenario_directory,
            protocol,
            app_config.genetic_algorithm,
            app_config.objective,
        )
    objectives = (
        protocol.objectives if args.objective == "both" else (args.objective,)
    )
    configs_by_objective = None
    if args.tuned_config is not None:
        with args.tuned_config.open("r", encoding="utf-8") as handle:
            raw_configs = json.load(handle)
        configs_by_objective = {
            metric: GeneticAlgorithmConfig(**raw_configs[metric])
            for metric in objectives
        }
    summary = run_benchmark(
        args.scenario_directory,
        args.output,
        protocol,
        base_config=app_config.genetic_algorithm,
        base_objective=app_config.objective,
        configs_by_objective=configs_by_objective,
        split=args.split,
        repetitions=args.repetitions,
        objectives=objectives,
        resume=not args.no_resume,
        progress_callback=_print_progress,
        max_new_rows=args.max_new_rows,
        selected_config_path=args.tuned_config,
    )
    if summary.limit_reached:
        print(
            f"Partia zakończona: {summary.new_rows} nowych, "
            f"{summary.existing_rows + summary.new_rows}/{summary.expected_rows}. "
            "Uruchom identyczne polecenie, aby kontynuować",
            flush=True,
        )
    print(
        f"Scenariusze: {summary.scenario_count}, oczekiwane wiersze: "
        f"{summary.expected_rows}, dopisane: {summary.new_rows}, "
        f"wyniki: {summary.output_csv}"
    )
    return 0


def _validate_results(args: argparse.Namespace) -> int:
    from .tuning import validate_tuning_results

    app_config = load_application_config(args.config)
    protocol = load_experiment_protocol(args.protocol)
    validate_tuning_results(
        args.tuned_config.parent,
        args.scenarios,
        protocol,
        app_config.genetic_algorithm,
        app_config.objective,
    )
    raw_configs = json.loads(args.tuned_config.read_text(encoding="utf-8"))
    configs = {
        metric: GeneticAlgorithmConfig(**raw_configs[metric])
        for metric in protocol.objectives
    }
    result = validate_benchmark_results(
        args.output_directory,
        args.scenarios,
        protocol,
        configs,
        app_config.objective,
        selected_config_path=args.tuned_config,
        require_complete=True,
        write_report=False,
        historical=True,
    )
    print(
        f"Benchmark kompletny: {result.actual_rows}/{result.expected_rows}. "
        f"Raport: {result.report_path}"
    )
    if result.source_commit_exists is None:
        print(
            "UWAGA: repozytorium Git jest niedostępne; integralność hashy "
            "potwierdzono, ale nie można sprawdzić istnienia source commita."
        )
    return 0


def _tune(args: argparse.Namespace) -> int:
    from .tuning import run_tuning

    require_clean_tracked_git()
    app_config = load_application_config(args.config)
    protocol = load_experiment_protocol(args.protocol)
    summary = run_tuning(
        args.scenario_directory,
        args.output,
        protocol,
        app_config.genetic_algorithm,
        app_config.objective,
        resume=not args.no_resume,
        progress_callback=_print_progress,
    )
    print(
        f"Strojenie: {summary.scenario_count} scenariuszy, "
        f"{summary.expected_rows} oczekiwanych uruchomień, "
        f"{summary.new_rows} dopisanych. Wybrane konfiguracje: "
        f"{summary.selected_config_json}"
    )
    return 0


def _validate_tuning(args: argparse.Namespace) -> int:
    from .tuning import validate_tuning_results

    app_config = load_application_config(args.config)
    protocol = load_experiment_protocol(args.protocol)
    result = validate_tuning_results(
        args.output_directory,
        args.scenarios,
        protocol,
        app_config.genetic_algorithm,
        app_config.objective,
    )
    print(
        f"Strojenie kompletne: {result.actual_rows}/{result.expected_rows}. "
        f"Raport: {result.validation_json}"
    )
    return 0


def _format_duration(seconds: float | None) -> str:
    if seconds is None:
        return "oczekiwanie"
    seconds = max(0, int(round(seconds)))
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def _print_progress(update: ProgressUpdate) -> None:
    if update.phase == "start":
        label = "Strojenie" if update.operation == "tune" else "Benchmark"
        mode = "resume" if update.is_resume else "nowe uruchomienie"
        print(
            f"{label}: istniejące wiersze={update.existing_rows}, "
            f"wszystkie oczekiwane={update.expected_rows}, tryb={mode}",
            flush=True,
        )
        return
    details = " ".join(
        f"{name}={value}" for name, value in update.context.items()
    )
    runtime = (
        f"{update.last_runtime_sec:.3f}s"
        if update.last_runtime_sec is not None
        else "n/d"
    )
    print(
        f"[{update.completed_rows}/{update.expected_rows} | "
        f"{update.percent:.2f}%] {details} czas={runtime} "
        f"ETA={_format_duration(update.eta_sec)}",
        flush=True,
    )


def _analyze(args: argparse.Namespace) -> int:
    from .analysis import analyze_results

    if not args.allow_incomplete:
        require_complete_validation_for_analysis(args.raw_results)
    summary = analyze_results(
        args.raw_results,
        args.output,
        bootstrap_seed=args.bootstrap_seed,
        bootstrap_samples=args.bootstrap_samples,
        allow_incomplete=args.allow_incomplete,
    )
    print(
        f"Przeanalizowano {summary['paired_scenarios']} par scenariusz–cel. "
        f"Wyniki: {args.output}"
    )
    return 0


def _preflight(args: argparse.Namespace) -> int:
    from .preflight import run_preflight

    protocol = load_experiment_protocol(args.protocol)
    app_config = load_application_config(args.config)
    report = run_preflight(
        protocol=protocol,
        scenarios=args.scenarios,
        output=args.output,
        base_objective=app_config.objective,
    )
    print(
        "Preflight diagnostyczny zakończony: "
        f"scenariusz={report['scenario']}, resume={report['resume_check']['passed']}, "
        f"raport={args.output / 'preflight_report.json'}"
    )
    return 0


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()
    try:
        if args.command == "gui":
            from .gui import run_gui
            return run_gui(args.scenarios, args.port, not args.no_browser)
        if args.command == "run":
            return _run(args)
        if args.command == "init-db":
            return _init_db(args)
        if args.command == "generate-benchmark":
            return _generate_benchmark(args)
        if args.command == "validate-benchmark":
            return _validate_benchmark(args)
        if args.command == "tune":
            return _tune(args)
        if args.command == "validate-tuning":
            return _validate_tuning(args)
        if args.command == "benchmark":
            return _benchmark(args)
        if args.command == "validate-results":
            return _validate_results(args)
        if args.command == "analyze":
            return _analyze(args)
        if args.command == "preflight":
            return _preflight(args)
    except KeyboardInterrupt:
        print(
            "\nPrzerwano przez Ctrl+C. Wszystkie wcześniej ukończone wiersze "
            "zostały zapisane. Bieżący niedokończony wiersz zostanie wykonany "
            "ponownie. Wznów przez ponowne uruchomienie identycznej komendy.",
            file=sys.stderr,
            flush=True,
        )
        return 130
    except (GitStateError, ValueError, OSError) as error:
        print(f"BŁĄD: {error}", file=sys.stderr)
        return 1
    parser.error("Nieobsługiwane polecenie.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
