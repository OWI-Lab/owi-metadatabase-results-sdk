"""Generic dry-run and upload contracts for processed external data."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..io import ResultsAPI
from ..models import ResultSeries


@dataclass(frozen=True)
class UnresolvedReference:
    """Reference that could not be resolved before upload."""

    kind: str
    key: dict[str, Any]
    reason: str


@dataclass(frozen=True)
class ProcessingDryRun:
    """Generic dry-run state produced from an external file.

    Expected behavior:
    - expose source metadata and the backend analysis payload;
    - expose result series that would be serialized and uploaded;
    - collect unresolved references and skipped source records;
    - perform no writes until ``upload`` is called by a concrete workflow.
    """

    source_path: Path
    analysis_name: str
    analysis_payload: dict[str, Any] = field(default_factory=dict)
    result_series: list[ResultSeries] = field(default_factory=list)
    unresolved_references: list[UnresolvedReference] = field(default_factory=list)
    skipped_records: list[dict[str, Any]] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        """Return a compact, serializable summary for review before upload."""
        raise NotImplementedError

    def upload(self, api: ResultsAPI | None = None, *, allow_unresolved: bool = False) -> dict[str, Any]:
        """Create or reuse the analysis and create/update result rows."""
        raise NotImplementedError


__all__ = [
    "ProcessingDryRun",
    "UnresolvedReference",
]
