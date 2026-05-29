"""Processing contract for IntelliFast bolt measurement CSV files.

Processing modules are responsible for reading external file formats and
returning normalized analysis input models. They do not resolve backend object
ids, create analyses, upload results, or query the REST API.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone, tzinfo
from pathlib import Path
from typing import Any

from ..analyses.bolts import BoltMeasurementsInput

DEFAULT_INTELLIFAST_BOLT_METRIC_COLUMNS = (
    "Load/kN",
    "PhaseShift",
    "RefTOF/ns",
    "ActTOF/ns",
    "Act CableTOF/ns",
    "Act Temp/degC",
    "Torque/Nm",
)


@dataclass(frozen=True)
class BoltCsvProcessingOptions:
    """Options controlling IntelliFast CSV parsing.

    Expected behavior:
    - ``delimiter`` defaults to the IntelliFast ``;`` delimiter;
    - ``metric_columns`` limits and orders metric series extracted from the
      source file;
    - ``source_timezone`` is applied to source timestamps that have no timezone.
    """

    delimiter: str = ";"
    metric_columns: tuple[str, ...] = DEFAULT_INTELLIFAST_BOLT_METRIC_COLUMNS
    source_timezone: tzinfo = timezone.utc


@dataclass(frozen=True)
class ParsedBoltMeasurementFile:
    """Metadata and normalized rows extracted from one bolt measurement file."""

    path: Path
    project_text: str | None
    file_date: datetime | None
    analysis_name_hint: str | None = None
    rows: BoltMeasurementsInput = field(default_factory=BoltMeasurementsInput)
    skipped_rows: list[dict[str, Any]] = field(default_factory=list)


def load_bolt_measurements_from_csv(
    path: str | Path,
    *,
    options: BoltCsvProcessingOptions | None = None,
) -> ParsedBoltMeasurementFile:
    """Process an IntelliFast CSV file into ``BoltMeasurementsInput``.

    Intended implementation steps:
    1. validate that ``path`` points to a CSV/text file;
    2. parse metadata rows such as ``Project:`` and ``Date:``;
    3. locate required columns: ``Bolt Number``, ``JointID``, and
       ``Ref Timestamp``;
    4. normalize metric names and units from allowed source columns;
    5. preserve missing metric values as ``None``;
    6. return parsed metadata, normalized rows, and skipped-row diagnostics.
    """
    raise NotImplementedError


__all__ = [
    "BoltCsvProcessingOptions",
    "DEFAULT_INTELLIFAST_BOLT_METRIC_COLUMNS",
    "ParsedBoltMeasurementFile",
    "load_bolt_measurements_from_csv",
]
