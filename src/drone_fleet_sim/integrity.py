from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .configuration import ExperimentProtocol
from .generation import iter_instance_specs
from .geometry import euclidean_distance
from .scenario_io import load_scenario


class BenchmarkValidationError(ValueError):
    """Błąd integralności wersjonowanego benchmarku."""


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class BenchmarkValidationReport:
    root: Path
    manifest_path: Path
    manifest_sha256: str
    tuning_count: int
    test_count: int
    total_count: int
    scenario_sha256: dict[str, str]
    paths_by_split: dict[str, tuple[str, ...]]
    tuning_isolated: bool

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["root"] = str(self.root)
        data["manifest_path"] = str(self.manifest_path)
        return data


def _fail(context: str, field: str, message: str) -> None:
    raise BenchmarkValidationError(f"{context}: pole '{field}': {message}")


def validate_benchmark(
    benchmark_root: str | Path,
    protocol: ExperimentProtocol,
) -> BenchmarkValidationReport:
    protocol.validate()
    root = Path(benchmark_root).resolve()
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        raise BenchmarkValidationError(
            f"{manifest_path}: brak wymaganego pliku manifest.json"
        )
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise BenchmarkValidationError(
            f"{manifest_path}: nie można odczytać poprawnego JSON: {error}"
        ) from error

    if manifest.get("protocol_version") != protocol.protocol_version:
        _fail(
            "manifest.json",
            "protocol_version",
            f"oczekiwano {protocol.protocol_version!r}",
        )
    if manifest.get("generator_version") != protocol.generator_version:
        _fail(
            "manifest.json",
            "generator_version",
            f"oczekiwano {protocol.generator_version!r}",
        )

    expected_counts = {
        "tuning": protocol.instance_count("tuning"),
        "test": protocol.instance_count("test"),
    }
    expected_counts["total"] = expected_counts["tuning"] + expected_counts["test"]
    counts = manifest.get("counts")
    if not isinstance(counts, dict):
        _fail("manifest.json", "counts", "wymagany jest obiekt")
    for field, expected in expected_counts.items():
        if counts.get(field) != expected:
            _fail(
                "manifest.json",
                f"counts.{field}",
                f"oczekiwano {expected}, otrzymano {counts.get(field)!r}",
            )

    entries = manifest.get("instances")
    if not isinstance(entries, list):
        _fail("manifest.json", "instances", "wymagana jest lista")
    if len(entries) != expected_counts["total"]:
        _fail(
            "manifest.json",
            "instances",
            f"oczekiwano {expected_counts['total']} wpisów, otrzymano {len(entries)}",
        )

    expected_specs = {
        spec.name: spec
        for split in ("tuning", "test")
        for spec in iter_instance_specs(protocol, split)
    }
    names = [entry.get("scenario") for entry in entries if isinstance(entry, dict)]
    if len(names) != len(set(names)):
        duplicates = sorted({name for name in names if names.count(name) > 1})
        _fail("manifest.json", "scenario", f"zduplikowane nazwy: {duplicates}")
    if set(names) != set(expected_specs):
        missing = sorted(set(expected_specs) - set(names))
        extra = sorted(set(names) - set(expected_specs))
        _fail(
            "manifest.json",
            "scenario",
            f"niezgodny zbiór nazw; brak={missing}, nadmiar={extra}",
        )

    seeds = [entry.get("instance_seed") for entry in entries]
    if len(seeds) != len(set(seeds)):
        duplicates = sorted({seed for seed in seeds if seeds.count(seed) > 1})
        _fail("manifest.json", "instance_seed", f"zduplikowane seedy: {duplicates}")

    scenario_hashes: dict[str, str] = {}
    paths_by_split: dict[str, list[str]] = {"tuning": [], "test": []}
    root_prefix = root.resolve()
    expected_relative_paths: set[str] = set()
    for raw_entry in entries:
        if not isinstance(raw_entry, dict):
            _fail("manifest.json", "instances", "każdy wpis musi być obiektem")
        name = str(raw_entry["scenario"])
        spec = expected_specs[name]
        relative_path = str(raw_entry.get("relative_path", ""))
        expected_relative = f"{spec.split}/{spec.name}.json"
        if relative_path != expected_relative:
            _fail(name, "relative_path", f"oczekiwano {expected_relative!r}")
        expected_relative_paths.add(relative_path)
        scenario_path = (root / relative_path).resolve()
        try:
            scenario_path.relative_to(root_prefix)
        except ValueError as error:
            _fail(name, "relative_path", "ścieżka wychodzi poza katalog benchmarku")
            raise AssertionError from error
        if not scenario_path.is_file():
            raise BenchmarkValidationError(
                f"{relative_path}: brak pliku wymienionego w manifeście"
            )

        actual_hash = sha256_file(scenario_path)
        if raw_entry.get("sha256") != actual_hash:
            _fail(
                relative_path,
                "sha256",
                f"oczekiwano {raw_entry.get('sha256')!r}, obliczono {actual_hash!r}",
            )
        scenario_hashes[relative_path] = actual_hash
        paths_by_split[spec.split].append(relative_path)

        expected_entry = {
            "protocol_version": protocol.protocol_version,
            "generator_version": protocol.generator_version,
            "split": spec.split,
            "size": spec.size,
            "spatial_distribution": spec.spatial_distribution,
            "constraint_profile": spec.constraint_profile,
            "replica": spec.replica,
            "instance_seed": spec.seed,
        }
        for field, expected in expected_entry.items():
            if raw_entry.get(field) != expected:
                _fail(
                    relative_path,
                    field,
                    f"manifest: oczekiwano {expected!r}, otrzymano {raw_entry.get(field)!r}",
                )

        try:
            scenario = load_scenario(scenario_path)
        except Exception as error:
            raise BenchmarkValidationError(
                f"{relative_path}: niepoprawne dane scenariusza: {error}"
            ) from error
        if scenario.name != name:
            _fail(relative_path, "name", f"oczekiwano {name!r}")
        for field, expected in expected_entry.items():
            if scenario.metadata.get(field) != expected:
                _fail(
                    relative_path,
                    f"metadata.{field}",
                    f"oczekiwano {expected!r}, otrzymano {scenario.metadata.get(field)!r}",
                )
        if len(scenario.deliveries) != spec.size:
            _fail(
                relative_path,
                "deliveries",
                f"oczekiwano {spec.size}, otrzymano {len(scenario.deliveries)}",
            )
        expected_drones = int(
            protocol.generator["fleet_size_by_delivery_count"][str(spec.size)]
        )
        if len(scenario.drones) != expected_drones:
            _fail(
                relative_path,
                "drones",
                f"oczekiwano {expected_drones}, otrzymano {len(scenario.drones)}",
            )
        for delivery in scenario.deliveries:
            feasible = any(
                2.0
                * euclidean_distance(
                    scenario.depot, (delivery.x, delivery.y)
                )
                <= drone.max_range_km + 1e-9
                and delivery.demand_kg <= drone.max_payload_kg + 1e-9
                and drone.max_deliveries >= 1
                for drone in scenario.drones
            )
            if not feasible:
                _fail(
                    relative_path,
                    f"delivery.{delivery.id}",
                    "dostawa nie jest indywidualnie wykonalna dla żadnego drona",
                )

    actual_relative_paths = {
        path.relative_to(root).as_posix()
        for split in ("tuning", "test")
        for path in (root / split).glob("*.json")
    }
    if actual_relative_paths != expected_relative_paths:
        missing = sorted(expected_relative_paths - actual_relative_paths)
        extra = sorted(actual_relative_paths - expected_relative_paths)
        _fail(
            "benchmark",
            "files",
            f"niezgodny zbiór plików; brak={missing}, nadmiar={extra}",
        )

    tuning_seeds = {
        int(entry["instance_seed"])
        for entry in entries
        if entry["split"] == "tuning"
    }
    test_seeds = {
        int(entry["instance_seed"])
        for entry in entries
        if entry["split"] == "test"
    }
    overlap = tuning_seeds & test_seeds
    if overlap:
        _fail("manifest.json", "instance_seed", f"seedy splitów nachodzą: {overlap}")

    return BenchmarkValidationReport(
        root=root,
        manifest_path=manifest_path,
        manifest_sha256=sha256_file(manifest_path),
        tuning_count=len(paths_by_split["tuning"]),
        test_count=len(paths_by_split["test"]),
        total_count=len(entries),
        scenario_sha256=dict(sorted(scenario_hashes.items())),
        paths_by_split={
            split: tuple(sorted(paths)) for split, paths in paths_by_split.items()
        },
        tuning_isolated=all(
            path.startswith("tuning/") for path in paths_by_split["tuning"]
        ),
    )


def validated_scenario_paths(
    benchmark_root: str | Path,
    protocol: ExperimentProtocol,
    split: str,
) -> tuple[BenchmarkValidationReport, list[Path]]:
    if split not in {"tuning", "test"}:
        raise ValueError("split musi mieć wartość 'tuning' albo 'test'.")
    report = validate_benchmark(benchmark_root, protocol)
    paths = [report.root / relative for relative in report.paths_by_split[split]]
    return report, paths
