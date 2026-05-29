"""Composable metadata resolver contracts for service workflows."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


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


class ProjectResolver:
    """Capability for workflows that need project metadata resolution."""

    def resolve_project(self, project: str | int | ResolvedProject) -> ResolvedProject:
        """Resolve a project title/id into a project metadata record."""
        raise NotImplementedError


class LocationResolver:
    """Capability for workflows that need location metadata resolution."""

    def resolve_location(
        self,
        project: ResolvedProject | None,
        location: str | int | ResolvedLocation | None,
        *,
        source_metadata: dict[str, Any] | None = None,
        location_mapping: dict[str, str] | None = None,
    ) -> ResolvedLocation:
        """Resolve an explicit or source-derived location."""
        raise NotImplementedError


class ModelDefinitionResolver:
    """Capability for workflows that need model definition resolution."""

    def resolve_model_definition(
        self,
        project: ResolvedProject | None,
        model_definition: str | int | ResolvedModelDefinition | None,
    ) -> ResolvedModelDefinition:
        """Resolve a requested model definition or apply workflow defaults."""
        raise NotImplementedError


__all__ = [
    "LocationResolver",
    "ModelDefinitionResolver",
    "ProjectResolver",
    "ResolvedLocation",
    "ResolvedModelDefinition",
    "ResolvedProject",
]
