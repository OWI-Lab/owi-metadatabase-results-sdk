"""Bolt-specific processing workflow contracts."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..analyses.bolts import BoltMeasurementsInput
from ..io import ResultsAPI
from ..processing.bolts import BoltCsvProcessingOptions, ParsedBoltMeasurementFile
from .metadata import (
    LocationResolver,
    ModelDefinitionResolver,
    ProjectResolver,
    ResolvedLocation,
    ResolvedModelDefinition,
    ResolvedProject,
)
from .workflows import ProcessingDryRun


@dataclass(frozen=True)
class ResolvedBolt:
    """Bolt metadata resolved from the REST API or caller input."""

    id: int
    joint_id: int
    bolt_number: int


@dataclass(frozen=True)
class BoltMeasurementDryRun(ProcessingDryRun):
    """Dry-run state for one processed bolt measurement file."""

    parsed_file: ParsedBoltMeasurementFile | None = None
    project: ResolvedProject | None = None
    model_definition: ResolvedModelDefinition | None = None
    location: ResolvedLocation | None = None


class BoltMetadataResolver(ProjectResolver, LocationResolver, ModelDefinitionResolver):
    """Resolve bolt workflow metadata and bolt object references."""

    def __init__(self, api: ResultsAPI) -> None:
        self.api = api

    def resolve_bolts(
        self,
        measurements: BoltMeasurementsInput,
        project: ResolvedProject,
        location: ResolvedLocation,
    ) -> dict[tuple[int, int], ResolvedBolt]:
        """Resolve unique ``(joint_id, bolt_number)`` references."""
        raise NotImplementedError


def prepare_bolt_measurement_upload(
    api: ResultsAPI,
    path: str | Path,
    *,
    project: str | int | ResolvedProject,
    model_definition: str | int | ResolvedModelDefinition | None = None,
    location: str | int | ResolvedLocation | None = None,
    location_mapping: dict[str, str] | None = None,
    processing_options: BoltCsvProcessingOptions | None = None,
) -> BoltMeasurementDryRun:
    """Process a bolt file, resolve references, and return a dry run.

    Intended behavior:
    - call ``processing.bolts`` for file parsing;
    - call ``analyses.bolts`` for result-series conversion;
    - resolve project, location, model definition, and bolt references;
    - return a dry-run object without writing to the backend.
    """
    raise NotImplementedError


__all__ = [
    "BoltMeasurementDryRun",
    "BoltMetadataResolver",
    "ResolvedBolt",
    "prepare_bolt_measurement_upload",
]
