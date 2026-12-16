from __future__ import annotations

import platform
import re
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from .integrity import BenchmarkValidationReport, sha256_file


@dataclass(frozen=True, slots=True)
class GitState:
    available: bool
    sha: str | None
    tracked_dirty: bool | None


class GitStateError(RuntimeError):
    """Stan śledzonych plików Git uniemożliwia długi eksperyment."""


def git_state(repository_root: str | Path | None = None) -> GitState:
    project_root = (
        Path(repository_root).resolve()
        if repository_root is not None
        else Path(__file__).resolve().parents[2]
    )
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD^{commit}"],
            cwd=project_root,
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return GitState(False, None, None)
    if result.returncode != 0:
        return GitState(False, None, None)
    sha = result.stdout.strip() or None
    if sha is None or re.fullmatch(r"[0-9a-fA-F]{40,64}", sha) is None:
        return GitState(False, None, None)
    try:
        dirty_result = subprocess.run(
            ["git", "diff", "--quiet", "HEAD", "--"],
            cwd=project_root,
            check=False,
            capture_output=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return GitState(False, None, None)
    if dirty_result.returncode not in {0, 1}:
        return GitState(False, None, None)
    return GitState(True, sha, dirty_result.returncode == 1)


def git_sha() -> str | None:
    return git_state().sha


def require_clean_tracked_git(
    repository_root: str | Path | None = None,
) -> GitState:
    state = git_state(repository_root)
    if not state.available or not state.sha:
        raise GitStateError(
            "Git lub prawidłowy HEAD jest niedostępny. Długi eksperyment "
            "uruchom wyłącznie z zatwierdzonego commita w repozytorium Git."
        )
    if state.tracked_dirty is not False:
        raise GitStateError(
            "Śledzone pliki Git są zmienione względem HEAD. Najpierw zatwierdź "
            "kod, a dopiero potem uruchom długi eksperyment."
        )
    return state


def git_commit_exists(
    sha: str,
    repository_root: str | Path | None = None,
) -> bool | None:
    state = git_state(repository_root)
    if not state.available:
        return None
    project_root = (
        Path(repository_root).resolve()
        if repository_root is not None
        else Path(__file__).resolve().parents[2]
    )
    result = subprocess.run(
        ["git", "cat-file", "-e", f"{sha}^{{commit}}"],
        cwd=project_root,
        check=False,
        capture_output=True,
        timeout=5,
    )
    return result.returncode == 0


def project_version() -> str:
    from . import __version__

    return __version__


def environment_snapshot(
    repository_root: str | Path | None = None,
) -> dict[str, Any]:
    import scipy

    state = git_state(repository_root)
    return {
        "git_sha": state.sha,
        "git_tracked_dirty": state.tracked_dirty,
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
