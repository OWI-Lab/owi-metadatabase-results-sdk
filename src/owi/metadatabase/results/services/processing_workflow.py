"""Generic dry-run and upload contracts for processed external data."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..io import ResultsAPI
from ..models import ResultSeries


@dataclass(frozen=True)
class ResolvedProject:
    """Project metadata resolved from the REST API or caller input."""

    id: int
    title: str


@dataclass(frozen=True)
class ResolvedModelDefinition:
    """Model definition metadata resolved from the REST API or caller input."""

    id: int
    title: str


@dataclass(frozen=True)
class ResolvedLocation:
    """Location metadata resolved from the REST API or caller input."""

    id: int
    title: str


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


class MetadataResolver:
    """Generic metadata resolver contract for processing workflows."""

    def resolve_project(self, project: str | int | ResolvedProject) -> ResolvedProject:
        """Resolve a project title/id into a project metadata record."""
        raise NotImplementedError

    def resolve_location(
        self,
        project: ResolvedProject,
        location: str | int | ResolvedLocation | None,
        *,
        source_metadata: dict[str, Any] | None = None,
        location_mapping: dict[str, str] | None = None,
    ) -> ResolvedLocation:
        """Resolve an explicit or source-derived location."""
        raise NotImplementedError

    def resolve_model_definition(
        self,
        project: ResolvedProject,
        model_definition: str | int | ResolvedModelDefinition | None,
    ) -> ResolvedModelDefinition:
        """Resolve a requested model definition or apply workflow defaults."""
        raise NotImplementedError


__all__ = [
    "MetadataResolver",
    "ProcessingDryRun",
    "ResolvedLocation",
    "ResolvedModelDefinition",
    "ResolvedProject",
    "UnresolvedReference",
]
