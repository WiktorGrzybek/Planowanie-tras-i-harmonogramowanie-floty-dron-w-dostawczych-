import hashlib
import json

import pytest

from drone_fleet_sim.configuration import load_experiment_protocol
from drone_fleet_sim.generation import generate_benchmark
from drone_fleet_sim.integrity import BenchmarkValidationError, validate_benchmark
from test_generation import tiny_protocol


def _tiny_benchmark(tmp_path):
    protocol = tiny_protocol()
    root = tmp_path / "benchmark"
    generate_benchmark(protocol, root)
    return protocol, root


def _write_json(path, data) -> None:
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def test_current_benchmark_passes_full_validation() -> None:
    protocol = load_experiment_protocol("config/experiment.json")

    report = validate_benchmark("data/generated", protocol)

    assert report.tuning_count == 24
    assert report.test_count == 60
    assert report.total_count == 84
    assert report.tuning_isolated is True


def test_changed_scenario_fails_sha256(tmp_path) -> None:
    protocol, root = _tiny_benchmark(tmp_path)
    path = next((root / "tuning").glob("*.json"))
    path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")

    with pytest.raises(BenchmarkValidationError, match="sha256"):
        validate_benchmark(root, protocol)


def test_missing_scenario_file_is_reported(tmp_path) -> None:
    protocol, root = _tiny_benchmark(tmp_path)
    path = next((root / "test").glob("*.json"))
    name = path.name
    path.unlink()

    with pytest.raises(BenchmarkValidationError, match=name):
        validate_benchmark(root, protocol)


def test_duplicate_instance_seed_is_rejected(tmp_path) -> None:
    protocol, root = _tiny_benchmark(tmp_path)
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["instances"][1]["instance_seed"] = manifest["instances"][0][
        "instance_seed"
    ]
    _write_json(manifest_path, manifest)

    with pytest.raises(BenchmarkValidationError, match="zduplikowane seedy"):
        validate_benchmark(root, protocol)


def test_wrong_manifest_split_is_rejected(tmp_path) -> None:
    protocol, root = _tiny_benchmark(tmp_path)
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["instances"][0]["split"] = "test"
    _write_json(manifest_path, manifest)

    with pytest.raises(BenchmarkValidationError, match="pole 'split'"):
        validate_benchmark(root, protocol)


def test_wrong_scenario_metadata_is_rejected(tmp_path) -> None:
    protocol, root = _tiny_benchmark(tmp_path)
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = manifest["instances"][0]
    scenario_path = root / entry["relative_path"]
    scenario = json.loads(scenario_path.read_text(encoding="utf-8"))
    scenario["metadata"]["constraint_profile"] = "wrong"
    _write_json(scenario_path, scenario)
    entry["sha256"] = hashlib.sha256(scenario_path.read_bytes()).hexdigest()
    _write_json(manifest_path, manifest)

    with pytest.raises(
        BenchmarkValidationError, match="metadata.constraint_profile"
    ):
        validate_benchmark(root, protocol)
