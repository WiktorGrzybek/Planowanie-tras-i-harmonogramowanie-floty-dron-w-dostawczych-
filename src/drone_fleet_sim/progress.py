from __future__ import annotations

from dataclasses import dataclass
from statistics import fmean
from time import perf_counter
from typing import Callable, Mapping


@dataclass(frozen=True, slots=True)
class ProgressUpdate:
    operation: str
    phase: str
    completed_rows: int
    expected_rows: int
    existing_rows: int
    is_resume: bool
    elapsed_sec: float
    last_runtime_sec: float | None
    eta_sec: float | None
    context: Mapping[str, str | int]

    @property
    def percent(self) -> float:
        if self.expected_rows == 0:
            return 100.0
        return 100.0 * self.completed_rows / self.expected_rows


ProgressCallback = Callable[[ProgressUpdate], None]


class ProgressTracker:
    """Twórz testowalne zdarzenia postępu bez zależności od stdout."""

    def __init__(
        self,
        *,
        operation: str,
        expected_rows: int,
        existing_rows: int,
        is_resume: bool,
        callback: ProgressCallback | None,
        previous_runtimes: list[float] | None = None,
    ) -> None:
        self.operation = operation
        self.expected_rows = expected_rows
        self.existing_rows = existing_rows
        self.is_resume = is_resume
        self.callback = callback
        self.completed_rows = existing_rows
        self.runtimes = list(previous_runtimes or ())
        self.started = perf_counter()

    def _eta(self) -> float | None:
        remaining = max(0, self.expected_rows - self.completed_rows)
        if not self.runtimes:
            return None
        return fmean(self.runtimes) * remaining

    def start(self) -> None:
        self._emit(
            phase="start",
            last_runtime_sec=None,
            context={},
        )

    def complete(
        self,
        *,
        runtime_sec: float,
        context: Mapping[str, str | int],
    ) -> None:
        self.completed_rows += 1
        self.runtimes.append(runtime_sec)
        self._emit(
            phase="completed",
            last_runtime_sec=runtime_sec,
            context=context,
        )

    def _emit(
        self,
        *,
        phase: str,
        last_runtime_sec: float | None,
        context: Mapping[str, str | int],
    ) -> None:
        if self.callback is None:
            return
        self.callback(
            ProgressUpdate(
                operation=self.operation,
                phase=phase,
                completed_rows=self.completed_rows,
                expected_rows=self.expected_rows,
                existing_rows=self.existing_rows,
                is_resume=self.is_resume,
                elapsed_sec=perf_counter() - self.started,
                last_runtime_sec=last_runtime_sec,
                eta_sec=self._eta(),
                context=dict(context),
            )
        )
