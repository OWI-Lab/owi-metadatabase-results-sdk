"""Importer for IntelliFast bolt measurement CSV files."""

from __future__ import annotations

import csv
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone, tzinfo
from pathlib import Path
from typing import Any

DEFAULT_BOLT_METRIC_COLUMNS = (
    "Load/kN",
    "PhaseShift",
    "RefTOF/ns",
    "ActTOF/ns",
    "Act CableTOF/ns",
    "Act Temp/\u00b0C",
    "Torque/Nm",
)
REQUIRED_COLUMNS = ("Bolt Number", "JointID", "Ref Timestamp")
APPLICATION_COLUMN = "Application"
SOURCE_TYPE = "csv"
PARSER_VERSION = "1"


class BoltCsvImportError(ValueError):
    """Raised when a bolt measurement CSV cannot be imported."""


@dataclass(frozen=True)
class MetricDefinition:
    """A metric column selected for import."""

    source_column: str
    name: str
    unit: str


@dataclass(frozen=True)
class ParsedBoltMeasurementRow:
    """One parsed source row."""

    row_number: int
    bolt_number: int
    joint_id: int
    ref_timestamp: datetime
    application: str | None
    metrics: dict[str, float | None]


@dataclass(frozen=True)
class SkippedRow:
    """A source row skipped during parsing."""

    row_number: int
    reason: str


@dataclass(frozen=True)
class UnresolvedBolt:
    """A parsed row that could not be linked to bolt metadata."""

    row_number: int
    bolt_number: int
    joint_id: int
    reason: str


@dataclass(frozen=True)
class ParsedBoltMeasurementFile:
    """A parsed IntelliFast CSV file."""

    path: Path
    project_text: str | None
    file_date: datetime
    header_row_number: int
    metric_definitions: list[MetricDefinition]
    rows: list[ParsedBoltMeasurementRow]
    skipped_rows: list[SkippedRow] = field(default_factory=list)


@dataclass(frozen=True)
class ResolvedProject:
    """Project metadata resolved through the REST API or user input."""

    id: int
    title: str


@dataclass(frozen=True)
class ResolvedModelDefinition:
    """Model definition metadata resolved through the REST API or user input."""

    id: int
    model_definition: str
    title: str | None = None


@dataclass(frozen=True)
class ResolvedLocation:
    """Location metadata resolved through the REST API or user input."""

    id: int
    title: str


@dataclass(frozen=True)
class ResolvedBolt:
    """IntelliFast bolt metadata resolved through the REST API or user input."""

    id: int
    joint_id: int
    bolt_number: int


@dataclass(frozen=True)
class BoltCsvImportDryRun:
    """Prepared bolt import payloads before upload."""

    source_path: Path
    project: ResolvedProject
    model_definition: ResolvedModelDefinition
    location: ResolvedLocation
    analysis_payload: dict[str, Any]
    result_payloads: list[dict[str, Any]]
    unresolved_bolts: list[UnresolvedBolt]
    skipped_rows: list[SkippedRow]
    skipped_metric_series: int
    parsed_project_text: str | None
    parsed_file_date: datetime

    @property
    def result_count(self) -> int:
        """Number of prepared result payloads."""
        return len(self.result_payloads)

    def summary(self) -> dict[str, Any]:
        """Return a compact dry-run summary."""
        return {
            "source_path": str(self.source_path),
            "project": {"id": self.project.id, "title": self.project.title},
            "model_definition": {
                "id": self.model_definition.id,
                "model_definition": self.model_definition.model_definition,
            },
            "location": {"id": self.location.id, "title": self.location.title},
            "analysis": self.analysis_payload,
            "result_count": self.result_count,
            "unresolved_bolt_count": len(self.unresolved_bolts),
            "skipped_row_count": len(self.skipped_rows),
            "skipped_metric_series": self.skipped_metric_series,
        }


def parse_bolt_measurement_csv(
    path: str | Path,
    *,
    delimiter: str = ";",
    metric_columns: Sequence[str] = DEFAULT_BOLT_METRIC_COLUMNS,
    import_timezone: tzinfo = timezone.utc,
) -> ParsedBoltMeasurementFile:
    """Parse an IntelliFast bolt measurement CSV file."""
    source_path = Path(path)
    if not source_path.exists():
        raise BoltCsvImportError(f"Measurement file '{source_path}' does not exist.")
    if not source_path.is_file():
        raise BoltCsvImportError(f"Measurement path '{source_path}' is not a file.")
    if source_path.suffix.lower() not in {".csv", ".txt", ""}:
        raise BoltCsvImportError(f"Unsupported measurement file extension '{source_path.suffix}'.")

    raw_rows = _read_csv_rows(source_path, delimiter=delimiter)
    if not raw_rows:
        raise BoltCsvImportError("The measurement file is empty.")

    header_index, header = _find_header(raw_rows)
    project_text, file_date = _parse_metadata(raw_rows[:header_index], import_timezone)
    column_indices = {_cell_text(column): index for index, column in enumerate(header) if _cell_text(column)}
    missing_required = [column for column in REQUIRED_COLUMNS if column not in column_indices]
    if missing_required:
        raise BoltCsvImportError(f"Missing required columns: {', '.join(missing_required)}.")

    metric_definitions = [_metric_definition(column) for column in metric_columns if column in column_indices]
    if not metric_definitions:
        raise BoltCsvImportError("None of the configured metric columns were found.")

    parsed_rows: list[ParsedBoltMeasurementRow] = []
    skipped_rows: list[SkippedRow] = []
    for row_index, raw_row in enumerate(raw_rows[header_index + 1 :], start=header_index + 2):
        if _is_blank_row(raw_row):
            continue
        try:
            bolt_number = _parse_int(_get_cell(raw_row, column_indices["Bolt Number"]))
            joint_id = _parse_int(_get_cell(raw_row, column_indices["JointID"]))
            ref_timestamp = _parse_datetime(
                _get_cell(raw_row, column_indices["Ref Timestamp"]),
                import_timezone,
            )
        except BoltCsvImportError as exc:
            skipped_rows.append(SkippedRow(row_number=row_index, reason=str(exc)))
            continue

        application = None
        if APPLICATION_COLUMN in column_indices:
            application = _optional_text(_get_cell(raw_row, column_indices[APPLICATION_COLUMN]))

        metrics = {
            definition.source_column: _parse_optional_float(
                _get_cell(raw_row, column_indices[definition.source_column])
            )
            for definition in metric_definitions
        }
        parsed_rows.append(
            ParsedBoltMeasurementRow(
                row_number=row_index,
                bolt_number=bolt_number,
                joint_id=joint_id,
                ref_timestamp=ref_timestamp,
                application=application,
                metrics=metrics,
            )
        )

    if not parsed_rows:
        raise BoltCsvImportError("No valid measurement rows were found.")

    return ParsedBoltMeasurementFile(
        path=source_path,
        project_text=project_text,
        file_date=file_date,
        header_row_number=header_index + 1,
        metric_definitions=metric_definitions,
        rows=parsed_rows,
        skipped_rows=skipped_rows,
    )


def prepare_bolt_csv_import_payloads(
    path: str | Path,
    *,
    project: ResolvedProject,
    model_definition: ResolvedModelDefinition,
    location: ResolvedLocation,
    bolts_by_key: Mapping[tuple[int, int], ResolvedBolt],
    delimiter: str = ";",
    metric_columns: Sequence[str] = DEFAULT_BOLT_METRIC_COLUMNS,
    import_timezone: tzinfo = timezone.utc,
    analysis_overrides: Mapping[str, Any] | None = None,
    analysis_additional_data: Mapping[str, Any] | None = None,
    result_overrides: Mapping[str, Any] | None = None,
    result_additional_data: Mapping[str, Any] | None = None,
) -> BoltCsvImportDryRun:
    """Prepare Results payloads from a CSV file and already-resolved metadata."""
    parsed_file = parse_bolt_measurement_csv(
        path,
        delimiter=delimiter,
        metric_columns=metric_columns,
        import_timezone=import_timezone,
    )
    analysis_name = build_bolt_analysis_name(parsed_file.project_text, location.title, parsed_file.file_date)
    analysis_payload = {
        "name": analysis_name,
        "model_definition": model_definition.id,
        "location": location.id,
        "source_type": SOURCE_TYPE,
        "source": None,
        "additional_data": {
            "domain": "bolts",
            "source_system": "IntelliFast",
            "source_file": parsed_file.path.name,
            "source_project_text": parsed_file.project_text,
            "file_date": parsed_file.file_date.isoformat(),
            "parser_version": PARSER_VERSION,
            **dict(analysis_additional_data or {}),
        },
        **dict(analysis_overrides or {}),
    }

    resolved_rows, unresolved_bolts = _resolve_rows_to_bolts(parsed_file.rows, bolts_by_key)
    result_payloads, skipped_metric_series = _build_result_payloads(
        parsed_file=parsed_file,
        project=project,
        location=location,
        resolved_rows=resolved_rows,
        import_timezone=import_timezone,
        result_overrides=result_overrides or {},
        result_additional_data=result_additional_data or {},
    )

    return BoltCsvImportDryRun(
        source_path=parsed_file.path,
        project=project,
        model_definition=model_definition,
        location=location,
        analysis_payload=analysis_payload,
        result_payloads=result_payloads,
        unresolved_bolts=unresolved_bolts,
        skipped_rows=parsed_file.skipped_rows,
        skipped_metric_series=skipped_metric_series,
        parsed_project_text=parsed_file.project_text,
        parsed_file_date=parsed_file.file_date,
    )


def build_bolt_analysis_name(project_text: str | None, location_title: str, file_date: datetime) -> str:
    """Build the deterministic analysis name for a bolt measurement import."""
    descriptor = project_text or location_title
    descriptor = _remove_leading_location(descriptor, location_title).strip(" _-")
    if not descriptor:
        descriptor = location_title
    descriptor = _camel_case(descriptor) or "Import"
    date_token = file_date.strftime("%Y%m%d%H%M%S")
    max_descriptor_length = 50 - len("Bolts__") - len(date_token)
    return f"Bolts_{descriptor[:max_descriptor_length]}_{date_token}"


def _read_csv_rows(path: Path, *, delimiter: str) -> list[list[str]]:
    for encoding in ("utf-8-sig", "ISO-8859-1"):
        try:
            with path.open(newline="", encoding=encoding) as handle:
                return list(csv.reader(handle, delimiter=delimiter))
        except UnicodeDecodeError:
            continue
    raise BoltCsvImportError("The CSV file could not be decoded.")


def _find_header(rows: list[list[Any]]) -> tuple[int, list[Any]]:
    required = set(REQUIRED_COLUMNS)
    for index, row in enumerate(rows):
        cell_values = {_cell_text(cell) for cell in row}
        if required.issubset(cell_values):
            return index, row
    raise BoltCsvImportError(f"Could not find a header row with required columns: {', '.join(REQUIRED_COLUMNS)}.")


def _parse_metadata(rows: list[list[Any]], import_timezone: tzinfo) -> tuple[str | None, datetime]:
    project_text = None
    file_date = None
    for row in rows:
        for cell in row:
            text = _cell_text(cell)
            lower_text = text.lower()
            if lower_text.startswith("project:"):
                project_text = text.split(":", 1)[1].strip()
            elif lower_text.startswith("date:"):
                file_date = _parse_datetime(text.split(":", 1)[1].strip(), import_timezone)
    if file_date is None:
        raise BoltCsvImportError("Could not find a file date in the metadata rows.")
    return project_text, file_date


def _metric_definition(source_column: str) -> MetricDefinition:
    if "/" not in source_column:
        return MetricDefinition(source_column=source_column, name=source_column.strip(), unit="unitless")
    name, unit = source_column.split("/", 1)
    return MetricDefinition(source_column=source_column, name=name.strip(), unit=unit.strip() or "unitless")


def _resolve_rows_to_bolts(
    rows: list[ParsedBoltMeasurementRow],
    bolts_by_key: Mapping[tuple[int, int], ResolvedBolt],
) -> tuple[list[tuple[ParsedBoltMeasurementRow, ResolvedBolt]], list[UnresolvedBolt]]:
    resolved_rows = []
    unresolved_bolts = []
    for row in rows:
        bolt = bolts_by_key.get((row.joint_id, row.bolt_number))
        if bolt is None:
            unresolved_bolts.append(
                UnresolvedBolt(
                    row_number=row.row_number,
                    bolt_number=row.bolt_number,
                    joint_id=row.joint_id,
                    reason="No matching IntelliFast bolt.",
                )
            )
            continue
        resolved_rows.append((row, bolt))
    return resolved_rows, unresolved_bolts


def _build_result_payloads(
    *,
    parsed_file: ParsedBoltMeasurementFile,
    project: ResolvedProject,
    location: ResolvedLocation,
    resolved_rows: list[tuple[ParsedBoltMeasurementRow, ResolvedBolt]],
    import_timezone: tzinfo,
    result_overrides: Mapping[str, Any],
    result_additional_data: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], int]:
    groups: dict[tuple[int, int], list[tuple[ParsedBoltMeasurementRow, ResolvedBolt]]] = {}
    for row, bolt in resolved_rows:
        groups.setdefault((row.joint_id, row.bolt_number), []).append((row, bolt))

    result_payloads = []
    skipped_metric_series = 0
    for (joint_id, bolt_number), group in sorted(groups.items()):
        ordered_group = sorted(group, key=lambda item: (item[0].ref_timestamp, item[0].row_number))
        bolt = ordered_group[0][1]
        applications = sorted({row.application for row, _ in ordered_group if row.application})
        timestamp_values = [row.ref_timestamp.timestamp() for row, _ in ordered_group]

        for metric in parsed_file.metric_definitions:
            metric_values = [row.metrics[metric.source_column] for row, _ in ordered_group]
            if all(value is None for value in metric_values):
                skipped_metric_series += 1
                continue
            payload = {
                "site": project.id,
                "location": location.id,
                "related_object": {"type": "bolts.intellifast", "id": bolt.id},
                "name_col1": "Ref Timestamp",
                "units_col1": "s",
                "value_col1": timestamp_values,
                "name_col2": metric.name,
                "units_col2": metric.unit,
                "value_col2": metric_values,
                "short_description": _short_description(bolt_number, joint_id, _camel_case(metric.name)),
                "additional_data": {
                    "domain": "bolts",
                    "source_system": "IntelliFast",
                    "source_file": parsed_file.path.name,
                    "source_project_text": parsed_file.project_text,
                    "file_date": parsed_file.file_date.isoformat(),
                    "import_timezone": _timezone_name(import_timezone),
                    "parser_version": PARSER_VERSION,
                    "analysis_kind": "time_series",
                    "result_scope": "location",
                    "bolt_number": bolt_number,
                    "joint_id": joint_id,
                    "source_column": metric.source_column,
                    "applications": applications,
                    **dict(result_additional_data),
                },
                **dict(result_overrides),
            }
            result_payloads.append(payload)
    return result_payloads, skipped_metric_series


def _short_description(bolt_number: int, joint_id: int, metric_token: str) -> str:
    return f"B{bolt_number:03d}_J{joint_id}_{metric_token}"[:50]


def _remove_leading_location(value: str, location_title: str) -> str:
    candidates = [location_title]
    if " " in value:
        candidates.append(value.split()[0])
    for candidate in candidates:
        if value.casefold().startswith(candidate.casefold()):
            return value[len(candidate) :]
    return value


def _camel_case(value: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", value)
    return "".join(word[:1].upper() + word[1:].lower() for word in words)


def _timezone_name(value: tzinfo) -> str:
    return value.tzname(None) or str(value)


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _optional_text(value: Any) -> str | None:
    text = _cell_text(value)
    return text or None


def _get_cell(row: list[Any], index: int) -> Any:
    if index >= len(row):
        return None
    return row[index]


def _is_blank_row(row: list[Any]) -> bool:
    return all(not _cell_text(value) for value in row)


def _parse_int(value: Any) -> int:
    text = _cell_text(value)
    if not text:
        raise BoltCsvImportError("Missing integer value.")
    try:
        return int(float(text.replace(",", ".")))
    except ValueError as exc:
        raise BoltCsvImportError(f"Invalid integer value '{text}'.") from exc


def _parse_optional_float(value: Any) -> float | None:
    text = _cell_text(value)
    if not text:
        return None
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return None


def _parse_datetime(value: Any, import_timezone: tzinfo) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        parsed = datetime.combine(value, time.min)
    else:
        text = _cell_text(value)
        if not text:
            raise BoltCsvImportError("Missing datetime value.")
        parsed = _parse_datetime_text(text)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=import_timezone)
    return parsed.astimezone(import_timezone)


def _parse_datetime_text(value: str) -> datetime:
    normalized_value = value.strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized_value)
    except ValueError:
        pass

    for date_format in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%H:%M:%S %Y-%m-%d",
        "%H:%M %Y-%m-%d",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
    ):
        try:
            return datetime.strptime(value, date_format)
        except ValueError:
            continue
    raise BoltCsvImportError(f"Invalid datetime value '{value}'.")
