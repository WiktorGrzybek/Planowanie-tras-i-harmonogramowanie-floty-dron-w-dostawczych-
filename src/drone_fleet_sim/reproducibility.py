from __future__ import annotations

import platform
import subprocess
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import scipy

from .integrity import BenchmarkValidationReport, sha256_file


def git_sha() -> str | None:
    project_root = Path(__file__).resolve().parents[2]
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=project_root,
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None


def project_version() -> str:
    try:
        return version("drone-fleet-sim")
    except PackageNotFoundError:
        from . import __version__

        return __version__


def environment_snapshot() -> dict[str, Any]:
    return {
        "git_sha": git_sha(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "project": project_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
    }


def data_snapshot(
    report: BenchmarkValidationReport,
    scenario_paths: Iterable[Path],
) -> dict[str, Any]:
    paths = sorted(Path(path).resolve() for path in scenario_paths)
    return {
        "manifest_path": str(report.manifest_path),
        "manifest_sha256": report.manifest_sha256,
        "scenario_sha256": {
            path.relative_to(report.root).as_posix(): sha256_file(path)
            for path in paths
        },
    }


def create_snapshot(
    *,
    configuration: dict[str, Any],
    report: BenchmarkValidationReport,
    scenario_paths: Iterable[Path],
) -> dict[str, Any]:
    return {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "configuration": configuration,
        "data": data_snapshot(report, scenario_paths),
        "environment": environment_snapshot(),
    }


def comparable_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value for key, value in snapshot.items() if key != "started_at_utc"
    }
