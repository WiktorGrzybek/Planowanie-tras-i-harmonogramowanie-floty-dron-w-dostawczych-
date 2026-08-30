import csv
import json
import subprocess
import sys
from dataclasses import replace
from types import SimpleNamespace

import pytest

import drone_fleet_sim.cli as cli
import drone_fleet_sim.reproducibility as reproducibility_module
import drone_fleet_sim.tuning as tuning_module
from drone_fleet_sim.algorithms import GeneticAlgorithmConfig
from drone_fleet_sim.generation import generate_benchmark
from drone_fleet_sim.objective import ObjectiveConfig
from drone_fleet_sim.progress import ProgressUpdate
from drone_fleet_sim.reproducibility import (
    GitStateError,
    GitState,
    environment_snapshot,
    git_state,
    require_clean_tracked_git,
)
from drone_fleet_sim.tuning import (
    FINAL_TUNING_FILES,
    TUNING_FIELDS,
    TuningValidationError,
    run_tuning,
    validate_tuning_results,
)
from test_generation import tiny_protocol


TEST_GIT_SHA = "a" * 40


@pytest.fixture(autouse=True)
def stable_test_commit(monkeypatch):
    monkeypatch.setattr(
        tuning_module,
        "git_commit_exists",
        lambda sha: sha == TEST_GIT_SHA,
    )


def _mini_setup(tmp_path):
    protocol = replace(
        tiny_protocol(),
        tuning_repetitions=1,
        tuning_grid=(
            {
                "population_size": 4,
                "generations": 1,
                "elite_size": 1,
            },
        ),
    )
    scenarios = tmp_path / "scenarios"
    output = tmp_path / "tuning"
    generate_benchmark(protocol, scenarios)
    config = GeneticAlgorithmConfig(
        population_size=4,
        generations=1,
        tournament_size=2,
        elite_size=1,
        stagnation_generations=1,
    )
    return protocol, scenarios, output, config


def _read_rows(path):
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_rows(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=TUNING_FIELDS, lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


def _mark_snapshot_clean(output):
    snapshot_path = output / "tuning_snapshot.json"
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    snapshot["environment"]["git_sha"] = TEST_GIT_SHA
    snapshot["environment"]["git_tracked_dirty"] = False
    snapshot_path.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return snapshot_path


def test_tuning_progress_reports_new_run_and_resume(tmp_path) -> None:
    protocol, scenarios, output, config = _mini_setup(tmp_path)
    first_events = []

    first = run_tuning(
        scenarios,
        output,
        protocol,
        config,
        ObjectiveConfig(),
        progress_callback=first_events.append,
    )
    second_events = []
    second = run_tuning(
        scenarios,
        output,
        protocol,
        config,
        ObjectiveConfig(),
        progress_callback=second_events.append,
    )

    assert first.expected_rows == 8
    assert first.existing_rows == 0
    assert first.new_rows == 8
    assert first_events[0].phase == "start"
    assert first_events[0].is_resume is False
    assert first_events[-1].completed_rows == 8
    assert first_events[-1].eta_sec == 0
    assert second.existing_rows == 8
    assert second.new_rows == 0
    assert len(second_events) == 1
    assert second_events[0].phase == "start"
    assert second_events[0].is_resume is True
    assert second_events[0].existing_rows == 8
    rows = _read_rows(first.output_csv)
    assert len(rows) == len(
        {
            (
                row["scenario"],
                row["objective_metric"],
                row["candidate_id"],
                row["repetition"],
            )
            for row in rows
        }
    )


def test_tuning_duplicate_is_rejected_before_resume(tmp_path) -> None:
    protocol, scenarios, output, config = _mini_setup(tmp_path)
    result = run_tuning(
        scenarios, output, protocol, config, ObjectiveConfig()
    )
    rows = _read_rows(result.output_csv)
    with result.output_csv.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=TUNING_FIELDS, lineterminator="\n"
        )
        writer.writerow(rows[0])

    with pytest.raises(TuningValidationError, match="zduplikowany klucz"):
        run_tuning(
            scenarios, output, protocol, config, ObjectiveConfig()
        )


def test_interruption_preserves_rows_and_defers_final_artifacts(
    tmp_path, monkeypatch
) -> None:
    protocol, scenarios, output, config = _mini_setup(tmp_path)
    original_solver = tuning_module.solve_genetic
    calls = 0

    def interrupted_solver(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise KeyboardInterrupt
        return original_solver(*args, **kwargs)

    monkeypatch.setattr(tuning_module, "solve_genetic", interrupted_solver)
    with pytest.raises(KeyboardInterrupt):
        run_tuning(
            scenarios, output, protocol, config, ObjectiveConfig()
        )

    raw_path = output / "tuning_raw_results.csv"
    assert len(_read_rows(raw_path)) == 1
    assert all(not (output / filename).exists() for filename in FINAL_TUNING_FILES)

    monkeypatch.setattr(tuning_module, "solve_genetic", original_solver)
    resumed = run_tuning(
        scenarios, output, protocol, config, ObjectiveConfig()
    )
    rows = _read_rows(resumed.output_csv)
    assert resumed.existing_rows == 1
    assert resumed.new_rows == 7
    assert len(rows) == 8
    assert len(
        {
            (
                row["scenario"],
                row["objective_metric"],
                row["candidate_id"],
                row["repetition"],
            )
            for row in rows
        }
    ) == 8


def test_full_mini_tuning_validates_and_report_is_deterministic(tmp_path) -> None:
    protocol, scenarios, output, config = _mini_setup(tmp_path)
    result = run_tuning(
        scenarios, output, protocol, config, ObjectiveConfig()
    )
    _mark_snapshot_clean(output)

    first = validate_tuning_results(
        output, scenarios, protocol, config, ObjectiveConfig()
    )
    before = result.validation_json.read_bytes()
    middle = first.validation_json.read_bytes()
    second = validate_tuning_results(
        output, scenarios, protocol, config, ObjectiveConfig()
    )
    after = second.validation_json.read_bytes()

    assert first.actual_rows == first.expected_rows == 8
    assert first.scenario_count == 4
    assert first.objective_count == 2
    assert first.candidate_count == 1
    assert first.report["status"] == "complete"
    assert before == middle == after


def test_invalid_candidate_and_config_json_are_rejected(tmp_path) -> None:
    protocol, scenarios, output, config = _mini_setup(tmp_path)
    result = run_tuning(
        scenarios, output, protocol, config, ObjectiveConfig()
    )
    _mark_snapshot_clean(output)
    original = _read_rows(result.output_csv)

    invalid_candidate = [dict(row) for row in original]
    invalid_candidate[0]["candidate_id"] = "candidate_99"
    _write_rows(result.output_csv, invalid_candidate)
    with pytest.raises(TuningValidationError, match="nie należy do protokołu"):
        validate_tuning_results(
            output, scenarios, protocol, config, ObjectiveConfig()
        )

    invalid_config = [dict(row) for row in original]
    raw_config = json.loads(invalid_config[0]["config_json"])
    raw_config["mutation_rate"] = 0.99
    invalid_config[0]["config_json"] = json.dumps(raw_config)
    _write_rows(result.output_csv, invalid_config)
    with pytest.raises(TuningValidationError, match="config_json"):
        validate_tuning_results(
            output, scenarios, protocol, config, ObjectiveConfig()
        )


def test_test_split_reference_in_csv_or_snapshot_is_rejected(tmp_path) -> None:
    protocol, scenarios, output, config = _mini_setup(tmp_path)
    result = run_tuning(
        scenarios, output, protocol, config, ObjectiveConfig()
    )
    _mark_snapshot_clean(output)
    original = _read_rows(result.output_csv)
    invalid_rows = [dict(row) for row in original]
    invalid_rows[0]["scenario"] = "test_n3_clustered_normal_r01"
    _write_rows(result.output_csv, invalid_rows)
    with pytest.raises(TuningValidationError, match="tuning"):
        validate_tuning_results(
            output, scenarios, protocol, config, ObjectiveConfig()
        )

    _write_rows(result.output_csv, original)
    snapshot_path = output / "tuning_snapshot.json"
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    hashes = snapshot["data"]["scenario_sha256"]
    first_path = sorted(hashes)[0]
    hashes["test/obcy_scenariusz.json"] = hashes.pop(first_path)
    snapshot_path.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    with pytest.raises(TuningValidationError, match="splitu test"):
        validate_tuning_results(
            output, scenarios, protocol, config, ObjectiveConfig()
        )


def test_historical_validation_ignores_current_platform_but_resume_does_not(
    tmp_path, monkeypatch
) -> None:
    protocol, scenarios, output, config = _mini_setup(tmp_path)
    run_tuning(scenarios, output, protocol, config, ObjectiveConfig())
    snapshot_path = _mark_snapshot_clean(output)
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    snapshot["environment"]["platform"] = "historyczny-system"
    snapshot["environment"]["python_version"] = "historyczny-python"
    snapshot_path.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    validated = validate_tuning_results(
        output, scenarios, protocol, config, ObjectiveConfig()
    )
    assert validated.actual_rows == validated.expected_rows

    monkeypatch.setattr(tuning_module, "git_commit_exists", lambda _sha: None)
    validated_outside_git = validate_tuning_results(
        output, scenarios, protocol, config, ObjectiveConfig()
    )
    assert validated_outside_git.actual_rows == validated_outside_git.expected_rows

    with pytest.raises(TuningValidationError, match="Snapshot|środowis"):
        run_tuning(scenarios, output, protocol, config, ObjectiveConfig())


def test_historical_validation_succeeds_without_git_repository(
    tmp_path, monkeypatch
) -> None:
    protocol, scenarios, output, config = _mini_setup(tmp_path)
    run_tuning(scenarios, output, protocol, config, ObjectiveConfig())
    _mark_snapshot_clean(output)
    monkeypatch.setattr(tuning_module, "git_commit_exists", lambda _sha: None)

    result = validate_tuning_results(
        output, scenarios, protocol, config, ObjectiveConfig()
    )

    assert result.actual_rows == result.expected_rows == 8


def test_modified_selected_config_is_rejected(tmp_path) -> None:
    protocol, scenarios, output, config = _mini_setup(tmp_path)
    run_tuning(scenarios, output, protocol, config, ObjectiveConfig())
    _mark_snapshot_clean(output)
    selected_path = output / "selected_ga_config.json"
    selected = json.loads(selected_path.read_text(encoding="utf-8"))
    selected["makespan"]["mutation_rate"] = 0.99
    selected_path.write_text(
        json.dumps(selected, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    with pytest.raises(TuningValidationError, match="selected_ga_config"):
        validate_tuning_results(
            output, scenarios, protocol, config, ObjectiveConfig()
        )


def test_resume_compares_git_tracked_dirty_from_snapshot(tmp_path) -> None:
    protocol, scenarios, output, config = _mini_setup(tmp_path)
    run_tuning(scenarios, output, protocol, config, ObjectiveConfig())
    snapshot_path = output / "tuning_snapshot.json"
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    current = snapshot["environment"]["git_tracked_dirty"]
    snapshot["environment"]["git_tracked_dirty"] = not bool(current)
    snapshot_path.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    with pytest.raises(TuningValidationError, match="stanem Git"):
        run_tuning(
            scenarios, output, protocol, config, ObjectiveConfig()
        )


def test_git_state_ignores_untracked_and_cli_blocks_tracked_changes(
    tmp_path, monkeypatch
) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    subprocess.run(["git", "init"], cwd=repository, check=True, capture_output=True)
    tracked = repository / "tracked.txt"
    tracked.write_text("wersja 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "tracked.txt"], cwd=repository, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "-m",
            "start",
        ],
        cwd=repository,
        check=True,
        capture_output=True,
    )
    (repository / "untracked.txt").write_text("wynik\n", encoding="utf-8")
    assert git_state(repository).tracked_dirty is False
    assert require_clean_tracked_git(repository).tracked_dirty is False

    tracked.write_text("wersja 2\n", encoding="utf-8")
    assert git_state(repository).tracked_dirty is True
    subprocess.run(["git", "add", "tracked.txt"], cwd=repository, check=True)
    assert git_state(repository).tracked_dirty is True
    monkeypatch.setattr(
        cli,
        "require_clean_tracked_git",
        lambda: require_clean_tracked_git(repository),
    )
    with pytest.raises(GitStateError, match="Najpierw zatwierdź kod"):
        cli._tune(SimpleNamespace())
    with pytest.raises(GitStateError, match="Najpierw zatwierdź kod"):
        cli._benchmark(SimpleNamespace(split="test"))


def test_git_unavailable_is_recorded_without_failure(tmp_path) -> None:
    state = git_state(tmp_path)
    environment = environment_snapshot(tmp_path)

    assert state.available is False
    assert state.sha is None
    assert state.tracked_dirty is None
    assert environment["git_sha"] is None
    assert environment["git_tracked_dirty"] is None


def test_long_experiment_requires_git_repository_and_valid_head(tmp_path) -> None:
    with pytest.raises(GitStateError, match="prawidłowy HEAD"):
        require_clean_tracked_git(tmp_path)

    repository = tmp_path / "empty_repository"
    repository.mkdir()
    subprocess.run(["git", "init"], cwd=repository, check=True, capture_output=True)
    with pytest.raises(GitStateError, match="prawidłowy HEAD"):
        require_clean_tracked_git(repository)


def test_long_experiment_rejects_empty_sha(monkeypatch) -> None:
    monkeypatch.setattr(
        reproducibility_module,
        "git_state",
        lambda _root=None: GitState(True, "", False),
    )

    with pytest.raises(GitStateError, match="prawidłowy HEAD"):
        reproducibility_module.require_clean_tracked_git()


def test_cli_long_commands_fail_before_creating_output_without_git(
    tmp_path, monkeypatch
) -> None:
    output = tmp_path / "results"
    monkeypatch.setattr(
        cli,
        "require_clean_tracked_git",
        lambda: require_clean_tracked_git(tmp_path),
    )

    with pytest.raises(GitStateError, match="prawidłowy HEAD"):
        cli._tune(SimpleNamespace(output=output))
    with pytest.raises(GitStateError, match="prawidłowy HEAD"):
        cli._benchmark(SimpleNamespace(split="test", output=output))

    assert not output.exists()


def test_cli_keyboard_interrupt_returns_130(monkeypatch, capsys) -> None:
    def interrupt(_args):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "_tune", interrupt)
    monkeypatch.setattr(sys, "argv", ["run_demo.py", "tune"])

    assert cli.main() == 130
    error = capsys.readouterr().err
    assert "wcześniej ukończone wiersze zostały zapisane" in error
    assert "identycznej komendy" in error


def test_cli_progress_format_and_validate_tuning_syntax(capsys) -> None:
    args = cli._build_parser().parse_args(
        [
            "validate-tuning",
            "results/tuning",
            "--scenarios",
            "data/generated",
            "--protocol",
            "config/experiment.json",
        ]
    )
    assert args.command == "validate-tuning"
    update = ProgressUpdate(
        operation="tune",
        phase="completed",
        completed_rows=347,
        expected_rows=1440,
        existing_rows=300,
        is_resume=True,
        elapsed_sec=12.0,
        last_runtime_sec=3.25,
        eta_sec=3600.0,
        context={
            "scenariusz": "tuning_n10_uniform_normal_r01",
            "cel": "total_distance",
            "kandydat": "candidate_01",
            "powtórzenie": 2,
        },
    )

    cli._print_progress(update)

    output = capsys.readouterr().out
    assert "[347/1440 | 24.10%]" in output
    assert "kandydat=candidate_01" in output
    assert "ETA=01:00:00" in output
