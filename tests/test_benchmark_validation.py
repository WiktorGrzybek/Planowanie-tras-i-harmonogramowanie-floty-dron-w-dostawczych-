import csv
import json
from dataclasses import asdict, replace

import pytest

import drone_fleet_sim.benchmark_validation as validation_module
import drone_fleet_sim.cli as cli
import drone_fleet_sim.experiments as experiments_module
from drone_fleet_sim.algorithms import GeneticAlgorithmConfig
from drone_fleet_sim.benchmark_validation import (
    ResultValidationError,
    validate_benchmark_results,
)
from drone_fleet_sim.experiments import RESULT_FIELDS, run_benchmark
from drone_fleet_sim.generation import generate_benchmark
from drone_fleet_sim.objective import ObjectiveConfig
from test_generation import tiny_protocol


TEST_GIT_SHA = "a" * 40


@pytest.fixture(autouse=True)
def clean_test_snapshots(monkeypatch):
    original = experiments_module.create_snapshot

    def create_clean_snapshot(*args, **kwargs):
        snapshot = original(*args, **kwargs)
        snapshot["environment"]["git_sha"] = TEST_GIT_SHA
        snapshot["environment"]["git_tracked_dirty"] = False
        return snapshot

    monkeypatch.setattr(experiments_module, "create_snapshot", create_clean_snapshot)
    monkeypatch.setattr(validation_module, "create_snapshot", create_clean_snapshot)
    monkeypatch.setattr(
        validation_module,
        "git_commit_exists",
        lambda sha: sha == TEST_GIT_SHA,
    )


def _configs():
    common = {
        "crossover_rate": 0.9,
        "mutation_rate": 0.15,
        "tournament_size": 2,
        "elite_size": 1,
        "stagnation_generations": 2,
        "seed": 42,
        "initialization": "random",
    }
    return {
        "total_distance": GeneticAlgorithmConfig(
            population_size=4, generations=2, **common
        ),
        "makespan": GeneticAlgorithmConfig(
            population_size=6, generations=2, **common
        ),
    }


def _setup(tmp_path, *, max_new_rows=None, progress_callback=None):
    protocol = tiny_protocol()
    scenarios = tmp_path / "scenarios"
    output = tmp_path / "benchmark"
    selected_path = tmp_path / "selected_ga_config.json"
    configs = _configs()
    generate_benchmark(protocol, scenarios)
    selected_path.write_text(
        json.dumps(
            {metric: asdict(config) for metric, config in configs.items()},
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    summary = run_benchmark(
        scenarios,
        output,
        protocol,
        base_objective=ObjectiveConfig(),
        configs_by_objective=configs,
        split="test",
        selected_config_path=selected_path,
        max_new_rows=max_new_rows,
        progress_callback=progress_callback,
    )
    return protocol, scenarios, output, configs, selected_path, summary


def _validate(
    state, *, require_complete=True, write_report=True, historical=False
):
    protocol, scenarios, output, configs, selected_path, _summary = state
    return validate_benchmark_results(
        output,
        scenarios,
        protocol,
        configs,
        ObjectiveConfig(),
        selected_config_path=selected_path,
        require_complete=require_complete,
        write_report=write_report,
        historical=historical,
    )


def _read_rows(state):
    raw_path = state[2] / "raw_results.csv"
    with raw_path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_rows(state, rows):
    raw_path = state[2] / "raw_results.csv"
    with raw_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=RESULT_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _first(rows, algorithm):
    return next(row for row in rows if row["algorithm"] == algorithm)


def test_complete_mini_benchmark_validates(tmp_path) -> None:
    state = _setup(tmp_path)
    result = _validate(state)

    assert result.actual_rows == result.expected_rows == 24
    assert result.report["status"] == "complete"
    assert result.report["nn_rows"] == 8
    assert result.report["ga_rows"] == 16
    assert result.report["source_git_tracked_dirty"] is False


def test_benchmark_validation_report_is_deterministic(tmp_path) -> None:
    state = _setup(tmp_path)
    report_path = state[2] / "benchmark_validation.json"
    before = report_path.read_bytes()
    _validate(state)
    middle = report_path.read_bytes()
    _validate(state)
    after = report_path.read_bytes()

    assert before == middle == after


def test_historical_validation_ignores_current_head_and_environment(
    tmp_path, monkeypatch
) -> None:
    state = _setup(tmp_path)
    original_create_snapshot = validation_module.create_snapshot

    def changed_environment(*args, **kwargs):
        snapshot = original_create_snapshot(*args, **kwargs)
        snapshot["environment"]["git_sha"] = "b" * 40
        snapshot["environment"]["platform"] = "inny-system"
        snapshot["environment"]["python"] = "9.9.9"
        return snapshot

    monkeypatch.setattr(
        validation_module, "create_snapshot", changed_environment
    )
    monkeypatch.setattr(
        validation_module, "git_commit_exists", lambda _sha: True
    )

    with pytest.raises(ResultValidationError, match="środowiskiem"):
        _validate(state)
    historical = _validate(
        state, historical=True, write_report=False
    )

    assert historical.actual_rows == historical.expected_rows == 24
    assert historical.source_commit_exists is True


def test_historical_validation_works_without_git_and_is_read_only(
    tmp_path, monkeypatch
) -> None:
    state = _setup(tmp_path)
    report_path = state[2] / "benchmark_validation.json"
    before = report_path.read_bytes()
    monkeypatch.setattr(
        validation_module, "git_commit_exists", lambda _sha: None
    )

    result = _validate(state, historical=True, write_report=False)

    assert result.source_commit_exists is None
    assert report_path.read_bytes() == before


def test_historical_validation_requires_existing_source_commit(
    tmp_path, monkeypatch
) -> None:
    state = _setup(tmp_path)
    monkeypatch.setattr(
        validation_module, "git_commit_exists", lambda _sha: False
    )

    with pytest.raises(ResultValidationError, match="nie istnieje"):
        _validate(state, historical=True, write_report=False)


def test_historical_validation_rejects_dirty_source_snapshot(
    tmp_path, monkeypatch
) -> None:
    state = _setup(tmp_path)
    monkeypatch.setattr(
        validation_module, "git_commit_exists", lambda _sha: True
    )
    snapshot_path = state[2] / "run_snapshot.json"
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    snapshot["environment"]["git_tracked_dirty"] = True
    snapshot_path.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    with pytest.raises(ResultValidationError, match="source_git_tracked_dirty"):
        _validate(state, historical=True, write_report=False)


def test_historical_validation_rejects_snapshot_configuration_and_hashes(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(
        validation_module, "git_commit_exists", lambda _sha: True
    )
    state = _setup(tmp_path)
    snapshot_path = state[2] / "run_snapshot.json"
    original = json.loads(snapshot_path.read_text(encoding="utf-8"))

    invalid_configuration = json.loads(json.dumps(original))
    invalid_configuration["configuration"]["repetitions"] = 99
    snapshot_path.write_text(
        json.dumps(invalid_configuration, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    with pytest.raises(ResultValidationError, match="konfiguracja historyczna"):
        _validate(state, historical=True, write_report=False)

    invalid_hash = json.loads(json.dumps(original))
    first_path = sorted(invalid_hash["data"]["scenario_sha256"])[0]
    invalid_hash["data"]["scenario_sha256"][first_path] = "0" * 64
    snapshot_path.write_text(
        json.dumps(invalid_hash, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    with pytest.raises(ResultValidationError, match="hashe scenariuszy"):
        _validate(state, historical=True, write_report=False)


def test_historical_validation_rejects_valid_csv_with_changed_hash(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(
        validation_module, "git_commit_exists", lambda _sha: True
    )
    state = _setup(tmp_path)
    rows = _read_rows(state)
    rows[0]["runtime_sec"] = str(float(rows[0]["runtime_sec"]) + 0.001)
    _write_rows(state, rows)

    with pytest.raises(ResultValidationError, match="zapisane hashe"):
        _validate(state, historical=True, write_report=False)


def test_partial_benchmark_has_no_final_validation_report(tmp_path) -> None:
    state = _setup(tmp_path, max_new_rows=3)

    assert state[-1].new_rows == 3
    assert state[-1].limit_reached is True
    assert len(_read_rows(state)) == 3
    assert not (state[2] / "benchmark_validation.json").exists()
    partial = _validate(state, require_complete=False, write_report=False)
    assert partial.actual_rows == 3


def test_partial_benchmark_resumes_without_duplicates(tmp_path) -> None:
    state = _setup(tmp_path, max_new_rows=3)
    protocol, scenarios, output, configs, selected_path, _summary = state
    resumed = run_benchmark(
        scenarios,
        output,
        protocol,
        base_objective=ObjectiveConfig(),
        configs_by_objective=configs,
        split="test",
        selected_config_path=selected_path,
        max_new_rows=5,
    )

    assert resumed.existing_rows == 3
    assert resumed.new_rows == 5
    rows = _read_rows(state)
    keys = {
        (
            row["scenario"],
            row["objective_metric"],
            row["algorithm"],
            row["repetition"],
        )
        for row in rows
    }
    assert len(rows) == len(keys) == 8
    assert not (output / "benchmark_validation.json").exists()


def test_resume_still_rejects_changed_source_head(tmp_path, monkeypatch) -> None:
    state = _setup(tmp_path, max_new_rows=3)
    original_create_snapshot = experiments_module.create_snapshot

    def changed_head(*args, **kwargs):
        snapshot = original_create_snapshot(*args, **kwargs)
        snapshot["environment"]["git_sha"] = "c" * 40
        return snapshot

    monkeypatch.setattr(experiments_module, "create_snapshot", changed_head)

    with pytest.raises(ValueError, match="Snapshot danych"):
        run_benchmark(
            state[1],
            state[2],
            state[0],
            base_objective=ObjectiveConfig(),
            configs_by_objective=state[3],
            split="test",
            selected_config_path=state[4],
        )

    assert len(_read_rows(state)) == 3


def test_max_new_rows_stops_on_row_boundary_and_can_finish(tmp_path) -> None:
    state = _setup(tmp_path, max_new_rows=7)
    protocol, scenarios, output, configs, selected_path, _summary = state
    assert len(_read_rows(state)) == 7

    completed = run_benchmark(
        scenarios,
        output,
        protocol,
        base_objective=ObjectiveConfig(),
        configs_by_objective=configs,
        split="test",
        selected_config_path=selected_path,
    )

    assert completed.existing_rows == 7
    assert completed.new_rows == 17
    assert completed.limit_reached is False
    assert len(_read_rows(state)) == 24
    assert (output / "benchmark_validation.json").is_file()


def test_each_header_and_completed_row_is_durably_flushed(
    tmp_path, monkeypatch
) -> None:
    events = []
    monkeypatch.setattr(
        experiments_module.os,
        "fsync",
        lambda _descriptor: events.append("fsync"),
    )

    state = _setup(
        tmp_path,
        max_new_rows=2,
        progress_callback=lambda update: events.append(update.phase),
    )

    assert state[-1].new_rows == 2
    assert events == ["start", "fsync", "fsync", "completed", "fsync", "completed"]


def test_durable_flush_is_outside_algorithm_runtime(tmp_path, monkeypatch) -> None:
    timestamps = iter((10.0, 12.5))
    monkeypatch.setattr(experiments_module, "perf_counter", lambda: next(timestamps))
    monkeypatch.setattr(experiments_module.os, "fsync", lambda _descriptor: None)

    state = _setup(tmp_path, max_new_rows=1)

    assert float(_read_rows(state)[0]["runtime_sec"]) == pytest.approx(2.5)


def test_batched_run_preserves_continuous_order_and_seeds(tmp_path) -> None:
    protocol = tiny_protocol()
    scenarios = tmp_path / "scenarios"
    generate_benchmark(protocol, scenarios)
    configs = _configs()
    selected_path = tmp_path / "selected_ga_config.json"
    selected_path.write_text(
        json.dumps(
            {metric: asdict(config) for metric, config in configs.items()},
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )

    continuous = run_benchmark(
        scenarios,
        tmp_path / "continuous",
        protocol,
        base_objective=ObjectiveConfig(),
        configs_by_objective=configs,
        split="test",
        selected_config_path=selected_path,
    )
    run_benchmark(
        scenarios,
        tmp_path / "batched",
        protocol,
        base_objective=ObjectiveConfig(),
        configs_by_objective=configs,
        split="test",
        selected_config_path=selected_path,
        max_new_rows=7,
    )
    batched = run_benchmark(
        scenarios,
        tmp_path / "batched",
        protocol,
        base_objective=ObjectiveConfig(),
        configs_by_objective=configs,
        split="test",
        selected_config_path=selected_path,
    )

    def scientific_order(path):
        with path.open("r", encoding="utf-8", newline="") as handle:
            return [
                (
                    row["scenario"],
                    row["objective_metric"],
                    row["algorithm"],
                    row["repetition"],
                    row["algorithm_seed"],
                )
                for row in csv.DictReader(handle)
            ]

    assert scientific_order(continuous.output_csv) == scientific_order(
        batched.output_csv
    )


def test_duplicate_is_rejected_by_validator_and_resume(tmp_path) -> None:
    state = _setup(tmp_path)
    rows = _read_rows(state)
    rows.append(dict(rows[0]))
    _write_rows(state, rows)

    with pytest.raises(ResultValidationError, match="zduplikowany klucz"):
        _validate(state, write_report=False)
    with pytest.raises(ResultValidationError, match="zduplikowany klucz"):
        run_benchmark(
            state[1],
            state[2],
            state[0],
            base_objective=ObjectiveConfig(),
            configs_by_objective=state[3],
            split="test",
            selected_config_path=state[4],
        )


def test_corrupted_snapshot_stops_resume_without_repair(tmp_path) -> None:
    state = _setup(tmp_path, max_new_rows=3)
    snapshot_path = state[2] / "run_snapshot.json"
    snapshot_path.write_text("{uszkodzony", encoding="utf-8")

    with pytest.raises(ValueError, match="niepoprawny run_snapshot"):
        run_benchmark(
            state[1],
            state[2],
            state[0],
            base_objective=ObjectiveConfig(),
            configs_by_objective=state[3],
            split="test",
            selected_config_path=state[4],
        )

    assert len(_read_rows(state)) == 3


def test_foreign_scenario_is_rejected(tmp_path) -> None:
    state = _setup(tmp_path)
    rows = _read_rows(state)
    rows[0]["scenario"] = "obcy_scenariusz"
    _write_rows(state, rows)

    with pytest.raises(ResultValidationError, match="obcy scenariusz"):
        _validate(state, write_report=False)


def test_tuning_path_in_test_results_is_rejected(tmp_path) -> None:
    state = _setup(tmp_path)
    rows = _read_rows(state)
    rows[0]["scenario_path"] = rows[0]["scenario_path"].replace("test/", "tuning/")
    _write_rows(state, rows)

    with pytest.raises(ResultValidationError, match="scenario_path"):
        _validate(state, write_report=False)


def test_wrong_scenario_metadata_is_rejected(tmp_path) -> None:
    state = _setup(tmp_path)
    rows = _read_rows(state)
    rows[0]["constraint_profile"] = "obcy"
    _write_rows(state, rows)

    with pytest.raises(ResultValidationError, match="constraint_profile"):
        _validate(state, write_report=False)


def test_wrong_repetition_is_rejected(tmp_path) -> None:
    state = _setup(tmp_path)
    rows = _read_rows(state)
    _first(rows, "genetic_algorithm")["repetition"] = "99"
    _write_rows(state, rows)

    with pytest.raises(ResultValidationError, match="powtórzenie"):
        _validate(state, write_report=False)


def test_wrong_and_duplicate_algorithm_seed_are_rejected(tmp_path) -> None:
    state = _setup(tmp_path)
    rows = _read_rows(state)
    ga_rows = [row for row in rows if row["algorithm"] == "genetic_algorithm"]
    ga_rows[0]["algorithm_seed"] = "1"
    _write_rows(state, rows)
    with pytest.raises(ResultValidationError, match="algorithm_seed"):
        _validate(state, write_report=False)

    state = _setup(tmp_path / "duplicate")
    rows = _read_rows(state)
    group = [
        row
        for row in rows
        if row["algorithm"] == "genetic_algorithm"
        and row["scenario"] == rows[0]["scenario"]
        and row["objective_metric"] == rows[0]["objective_metric"]
    ]
    group[1]["algorithm_seed"] = group[0]["algorithm_seed"]
    _write_rows(state, rows)
    with pytest.raises(ResultValidationError, match="zduplikowany seed"):
        _validate(state, write_report=False)


def test_wrong_objective_configuration_is_rejected(tmp_path) -> None:
    state = _setup(tmp_path)
    rows = _read_rows(state)
    ga = next(
        row
        for row in rows
        if row["algorithm"] == "genetic_algorithm"
        and row["objective_metric"] == "total_distance"
    )
    foreign = replace(state[3]["makespan"], seed=int(ga["algorithm_seed"]))
    ga["algorithm_config_json"] = json.dumps(
        asdict(foreign), sort_keys=True, separators=(",", ":")
    )
    _write_rows(state, rows)

    with pytest.raises(ResultValidationError, match="konfiguracja GA"):
        _validate(state, write_report=False)


def test_explicit_ga_columns_must_match_json(tmp_path) -> None:
    state = _setup(tmp_path)
    rows = _read_rows(state)
    _first(rows, "genetic_algorithm")["ga_mutation_rate"] = "0.99"
    _write_rows(state, rows)

    with pytest.raises(ResultValidationError, match="jawne kolumny GA"):
        _validate(state, write_report=False)


def test_objective_value_must_match_selected_metric(tmp_path) -> None:
    state = _setup(tmp_path)
    rows = _read_rows(state)
    rows[0]["objective_value"] = str(float(rows[0]["objective_value"]) + 1.0)
    _write_rows(state, rows)

    with pytest.raises(ResultValidationError, match="objective_value"):
        _validate(state, write_report=False)


@pytest.mark.parametrize("runtime", ["nan", "inf", "-1"])
def test_invalid_runtime_is_rejected(tmp_path, runtime) -> None:
    state = _setup(tmp_path)
    rows = _read_rows(state)
    rows[0]["runtime_sec"] = runtime
    _write_rows(state, rows)

    with pytest.raises(ResultValidationError, match="runtime_sec"):
        _validate(state, write_report=False, historical=True)


def test_nn_seed_or_configuration_is_rejected(tmp_path) -> None:
    state = _setup(tmp_path)
    rows = _read_rows(state)
    nn = _first(rows, "nearest_neighbor")
    nn["algorithm_seed"] = "123"
    _write_rows(state, rows)
    with pytest.raises(ResultValidationError, match="NN wymaga"):
        _validate(state, write_report=False)

    nn["algorithm_seed"] = ""
    nn["algorithm_config_json"] = '{"seed":123}'
    _write_rows(state, rows)
    with pytest.raises(ResultValidationError, match="konfigurację GA"):
        _validate(state, write_report=False)


def test_feasible_row_cannot_have_unassigned_deliveries(tmp_path) -> None:
    state = _setup(tmp_path)
    rows = _read_rows(state)
    rows[0]["feasible"] = "True"
    rows[0]["unassigned"] = "1"
    _write_rows(state, rows)

    with pytest.raises(ResultValidationError, match="unassigned=0"):
        _validate(state, write_report=False)


def test_modified_selected_config_is_rejected(tmp_path) -> None:
    state = _setup(tmp_path)
    selected = json.loads(state[4].read_text(encoding="utf-8"))
    selected["makespan"]["mutation_rate"] = 0.99
    state[4].write_text(
        json.dumps(selected, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    with pytest.raises(ResultValidationError, match="nie zgadzają się"):
        _validate(state, write_report=False, historical=True)


def test_final_cli_requires_tuned_config(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(cli, "require_clean_tracked_git", lambda: None)
    args = cli._build_parser().parse_args(
        ["benchmark", str(tmp_path), "--split", "test"]
    )

    with pytest.raises(ResultValidationError, match="--tuned-config"):
        cli._benchmark(args)


def test_final_cli_rejects_reduced_repetition_count(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(cli, "require_clean_tracked_git", lambda: None)
    selected = tmp_path / "selected_ga_config.json"
    selected.write_text("{}\n", encoding="utf-8")
    args = cli._build_parser().parse_args(
        [
            "benchmark",
            str(tmp_path),
            "--split",
            "test",
            "--repetitions",
            "2",
            "--tuned-config",
            str(selected),
        ]
    )

    with pytest.raises(ResultValidationError, match="30 powtórzeń"):
        cli._benchmark(args)


def test_final_analysis_requires_validation_report(tmp_path) -> None:
    raw_path = tmp_path / "raw_results.csv"
    raw_path.write_text("placeholder\n", encoding="utf-8")
    args = cli._build_parser().parse_args(["analyze", str(raw_path)])

    with pytest.raises(ResultValidationError, match="benchmark_validation"):
        cli._analyze(args)
