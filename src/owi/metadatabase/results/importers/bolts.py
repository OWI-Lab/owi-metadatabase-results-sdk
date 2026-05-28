"""Importer for IntelliFast bolt measurement CSV files."""

from __future__ import annotations

import csv
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone, tzinfo
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urljoin

import pandas as pd

from ..io import ResultsAPI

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
PROJECTS_ENDPOINT = "/locations/projectsites/"
LOCATIONS_ENDPOINT = "/locations/assetlocations/"
MODEL_DEFINITIONS_ENDPOINT = "/geometry/userroutes/modeldefinitions/"
INTELLIFASTS_ENDPOINT = "/bolts/userroutes/intellifasts/"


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
    api: ResultsAPI | None = field(default=None, repr=False, compare=False)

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

    def upload(self, api: ResultsAPI | None = None, *, allow_unresolved: bool = False) -> dict[str, Any]:
        """Create or reuse the analysis and create/update the prepared results."""
        upload_api = api or self.api
        if upload_api is None:
            raise BoltCsvImportError("An API client is required to upload a dry run.")
        if self.unresolved_bolts and not allow_unresolved:
            raise BoltCsvImportError(
                f"{len(self.unresolved_bolts)} bolt row(s) are unresolved. "
                "Resolve them or call upload(allow_unresolved=True)."
            )

        analysis = _get_or_create_analysis(upload_api, self)
        analysis_id = analysis["id"]
        result_payloads = [{**payload, "analysis": analysis_id} for payload in self.result_payloads]
        result = upload_api.create_or_update_results_bulk(result_payloads)
        return {
            "analysis": analysis,
            "analysis_id": analysis_id,
            "result_count": len(result_payloads),
            "results": result,
            "unresolved_bolt_count": len(self.unresolved_bolts),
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
    return _prepare_bolt_csv_import_payloads_from_parsed(
        parsed_file,
        project=project,
        model_definition=model_definition,
        location=location,
        bolts_by_key=bolts_by_key,
        import_timezone=import_timezone,
        analysis_overrides=analysis_overrides,
        analysis_additional_data=analysis_additional_data,
        result_overrides=result_overrides,
        result_additional_data=result_additional_data,
    )


def prepare_bolt_csv_import(
    api: ResultsAPI,
    path: str | Path,
    *,
    project: str | int | ResolvedProject,
    model_definition: str | int | ResolvedModelDefinition | None = None,
    location: str | int | ResolvedLocation | None = None,
    location_mapping: Mapping[str, str] | None = None,
    delimiter: str = ";",
    metric_columns: Sequence[str] = DEFAULT_BOLT_METRIC_COLUMNS,
    import_timezone: tzinfo = timezone.utc,
    analysis_overrides: Mapping[str, Any] | None = None,
    analysis_additional_data: Mapping[str, Any] | None = None,
    result_overrides: Mapping[str, Any] | None = None,
    result_additional_data: Mapping[str, Any] | None = None,
) -> BoltCsvImportDryRun:
    """Resolve metadata through the REST API and prepare a dry-run import."""
    parsed_file = parse_bolt_measurement_csv(
        path,
        delimiter=delimiter,
        metric_columns=metric_columns,
        import_timezone=import_timezone,
    )
    resolver = BoltCsvImportResolver(api)
    resolved_project = resolver.resolve_project(project)
    resolved_location = resolver.resolve_location(
        resolved_project,
        location=location,
        parsed_project_text=parsed_file.project_text,
        location_mapping=location_mapping,
    )
    resolved_model_definition = resolver.resolve_model_definition(resolved_project, model_definition)
    bolts_by_key = resolver.resolve_bolts(parsed_file.rows, resolved_project, resolved_location)
    return _prepare_bolt_csv_import_payloads_from_parsed(
        parsed_file,
        project=resolved_project,
        model_definition=resolved_model_definition,
        location=resolved_location,
        bolts_by_key=bolts_by_key,
        import_timezone=import_timezone,
        analysis_overrides=analysis_overrides,
        analysis_additional_data=analysis_additional_data,
        result_overrides=result_overrides,
        result_additional_data=result_additional_data,
        api=api,
    )


class BoltCsvImportResolver:
    """Resolve bolt import references through the public REST API."""

    def __init__(self, api: ResultsAPI) -> None:
        self.api = api

    def resolve_project(self, project: str | int | ResolvedProject) -> ResolvedProject:
        """Resolve a project title or id."""
        if isinstance(project, ResolvedProject):
            return project

        records = self._project_records(project)
        record = _single_record(records, f"project {project!r}")
        return ResolvedProject(id=_required_int(record, "id"), title=_required_text(record, "title"))

    def resolve_location(
        self,
        project: ResolvedProject,
        *,
        location: str | int | ResolvedLocation | None,
        parsed_project_text: str | None,
        location_mapping: Mapping[str, str] | None = None,
    ) -> ResolvedLocation:
        """Resolve an explicit or file-derived asset location."""
        if isinstance(location, ResolvedLocation):
            return location

        candidates: list[str | int]
        if location is None:
            candidates = _location_candidates(parsed_project_text, location_mapping)
        else:
            mapped = _apply_location_mapping(str(location), location_mapping) if isinstance(location, str) else None
            candidates = [mapped, location] if mapped and mapped != location else [location]

        errors = []
        for candidate in candidates:
            records = self._location_records(project, candidate)
            if len(records) == 1:
                record = records[0]
                return ResolvedLocation(
                    id=_required_int(record, "location", "id"),
                    title=_required_text(record, "title"),
                )
            if len(records) > 1:
                raise BoltCsvImportError(f"Multiple locations matched {candidate!r} in project {project.title!r}.")
            errors.append(str(candidate))
        attempted = ", ".join(errors) if errors else "no candidates"
        raise BoltCsvImportError(f"Could not resolve a location for project {project.title!r}; tried {attempted}.")

    def resolve_model_definition(
        self,
        project: ResolvedProject,
        model_definition: str | int | ResolvedModelDefinition | None,
    ) -> ResolvedModelDefinition:
        """Resolve the requested model definition or apply the default preference."""
        if isinstance(model_definition, ResolvedModelDefinition):
            return model_definition

        records = _get_api_records(
            self.api,
            MODEL_DEFINITIONS_ENDPOINT,
            {"site": project.title},
        )
        if not records:
            raise BoltCsvImportError(f"No model definitions were found for project {project.title!r}.")

        if model_definition is None:
            record = _preferred_model_definition(records)
        elif isinstance(model_definition, int):
            record = _matching_record(records, lambda item: _optional_int(item, "id") == model_definition)
        else:
            record = _matching_record(
                records,
                lambda item: _optional_text_field(item, "title", "model_definition").casefold()
                == model_definition.casefold(),
            )
        if record is None:
            raise BoltCsvImportError(
                f"Model definition {model_definition!r} was not found for project {project.title!r}."
            )
        title = _required_text(record, "title", "model_definition")
        return ResolvedModelDefinition(id=_required_int(record, "id"), model_definition=title, title=title)

    def resolve_bolts(
        self,
        rows: Sequence[ParsedBoltMeasurementRow],
        project: ResolvedProject,
        location: ResolvedLocation,
    ) -> dict[tuple[int, int], ResolvedBolt]:
        """Resolve unique bolt keys one request at a time."""
        bolts_by_key: dict[tuple[int, int], ResolvedBolt] = {}
        for joint_id, bolt_number in sorted({(row.joint_id, row.bolt_number) for row in rows}):
            records = _get_api_records(
                self.api,
                INTELLIFASTS_ENDPOINT,
                {
                    "project": project.title,
                    "location": location.title,
                    "joint_id": joint_id,
                    "bolt_number": bolt_number,
                },
            )
            if not records:
                continue
            if len(records) > 1:
                raise BoltCsvImportError(
                    f"Multiple IntelliFast bolts matched joint_id={joint_id}, bolt_number={bolt_number}."
                )
            record = records[0]
            bolts_by_key[(joint_id, bolt_number)] = ResolvedBolt(
                id=_required_int(record, "id"),
                joint_id=_required_int(record, "joint_id"),
                bolt_number=_required_int(record, "bolt_id", "bolt_number"),
            )
        return bolts_by_key

    def _project_records(self, project: str | int) -> list[Mapping[str, Any]]:
        if isinstance(project, int):
            return _get_api_records(self.api, PROJECTS_ENDPOINT, {"id": project})
        records = _get_api_records(self.api, PROJECTS_ENDPOINT, {"projectsite": project})
        if not records:
            records = _get_api_records(self.api, PROJECTS_ENDPOINT, {"title__iexact": project})
        return records

    def _location_records(self, project: ResolvedProject, location: str | int) -> list[Mapping[str, Any]]:
        if isinstance(location, int):
            return _get_api_records(self.api, LOCATIONS_ENDPOINT, {"projectsite": project.title, "id": location})
        records = _get_api_records(
            self.api,
            LOCATIONS_ENDPOINT,
            {"projectsite": project.title, "assetlocation": location},
        )
        if not records:
            records = _get_api_records(
                self.api,
                LOCATIONS_ENDPOINT,
                {"projectsite__title__iexact": project.title, "title__iexact": location},
            )
        return records


def _prepare_bolt_csv_import_payloads_from_parsed(
    parsed_file: ParsedBoltMeasurementFile,
    *,
    project: ResolvedProject,
    model_definition: ResolvedModelDefinition,
    location: ResolvedLocation,
    bolts_by_key: Mapping[tuple[int, int], ResolvedBolt],
    import_timezone: tzinfo,
    analysis_overrides: Mapping[str, Any] | None = None,
    analysis_additional_data: Mapping[str, Any] | None = None,
    result_overrides: Mapping[str, Any] | None = None,
    result_additional_data: Mapping[str, Any] | None = None,
    api: ResultsAPI | None = None,
) -> BoltCsvImportDryRun:
    """Prepare Results payloads from parsed CSV data and resolved metadata."""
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
        api=api,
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


def _get_or_create_analysis(api: ResultsAPI, dry_run: BoltCsvImportDryRun) -> dict[str, Any]:
    existing = api.list_analyses(
        name=dry_run.analysis_payload["name"],
        model_definition__id=dry_run.model_definition.id,
        location__id=dry_run.location.id,
    )
    frame = existing["data"]
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        created = api.create_analysis(dry_run.analysis_payload)
        if created.get("id") is None:
            raise BoltCsvImportError("The analysis was created but no analysis id was returned.")
        return {
            "id": int(created["id"]),
            "created": True,
            "data": created.get("data"),
            "response": created.get("response"),
        }
    if len(frame) > 1:
        raise BoltCsvImportError(
            "Multiple analyses already exist for this bolt import identity. "
            "Please resolve duplicates before uploading."
        )
    analysis_id = int(frame["id"].iloc[0])
    return {"id": analysis_id, "created": False, "data": frame, "response": existing.get("response")}


def _get_api_records(api: ResultsAPI, endpoint: str, params: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    records: list[Mapping[str, Any]] = []
    next_url: str | None = _api_url(api, endpoint, params)
    while next_url:
        response = api._authenticated_request("get", next_url, None)
        payload = response.json()
        page_records, next_url = _page_records(api, payload)
        records.extend(page_records)
    return records


def _api_url(api: ResultsAPI, endpoint: str, params: Mapping[str, Any]) -> str:
    root = api.base_api_root.rstrip("/")
    path = "/" + endpoint.strip("/")
    query_params = {key: value for key, value in params.items() if value not in (None, "")}
    query = urlencode(query_params, doseq=True)
    if query:
        return f"{root}{path}/?{query}"
    return f"{root}{path}/"


def _page_records(api: ResultsAPI, payload: Any) -> tuple[list[Mapping[str, Any]], str | None]:
    if isinstance(payload, list):
        return [record for record in payload if isinstance(record, Mapping)], None
    if isinstance(payload, dict):
        results = payload.get("results")
        if isinstance(results, list):
            next_url = payload.get("next")
            if isinstance(next_url, str) and next_url.startswith("/"):
                next_url = urljoin(api.base_api_root.rstrip("/") + "/", next_url.lstrip("/"))
            return [record for record in results if isinstance(record, Mapping)], next_url
        return [payload], None
    return [], None


def _single_record(records: Sequence[Mapping[str, Any]], label: str) -> Mapping[str, Any]:
    if not records:
        raise BoltCsvImportError(f"Could not resolve {label}.")
    if len(records) > 1:
        raise BoltCsvImportError(f"Multiple records matched {label}.")
    return records[0]


def _preferred_model_definition(records: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
    for preferred_title in ("as-inspected", "as-designed"):
        record = _matching_record(
            records,
            lambda item, title=preferred_title: _optional_text_field(item, "title", "model_definition").casefold()
            == title,
        )
        if record is not None:
            return record
    return sorted(records, key=lambda item: _optional_int(item, "id") or 0)[0]


def _matching_record(
    records: Sequence[Mapping[str, Any]],
    predicate: Callable[[Mapping[str, Any]], bool],
) -> Mapping[str, Any] | None:
    matches = [record for record in records if predicate(record)]
    if len(matches) > 1:
        raise BoltCsvImportError("Multiple records matched the requested metadata.")
    return matches[0] if matches else None


def _location_candidates(
    parsed_project_text: str | None,
    location_mapping: Mapping[str, str] | None,
) -> list[str]:
    if not parsed_project_text:
        return []
    project_text = parsed_project_text.strip()
    first_token = project_text.split()[0] if project_text.split() else project_text
    suffix_token = first_token.split("-", 1)[1] if "-" in first_token else None
    raw_candidates = [project_text, first_token, suffix_token]
    candidates = []
    for candidate in raw_candidates:
        if not candidate:
            continue
        mapped = _apply_location_mapping(candidate, location_mapping)
        for value in (mapped, candidate):
            if value and value.casefold() not in {existing.casefold() for existing in candidates}:
                candidates.append(value)
    return candidates


def _apply_location_mapping(value: str, location_mapping: Mapping[str, str] | None) -> str | None:
    if not location_mapping:
        return None
    mapping = {str(key).casefold(): mapped for key, mapped in location_mapping.items()}
    return mapping.get(value.casefold())


def _required_text(record: Mapping[str, Any], *fields: str) -> str:
    value = _optional_text_field(record, *fields)
    if not value:
        raise BoltCsvImportError(f"Resolved metadata is missing required field(s): {', '.join(fields)}.")
    return value


def _optional_text_field(record: Mapping[str, Any], *fields: str) -> str:
    for field_name in fields:
        value = record.get(field_name)
        if value not in (None, ""):
            return str(value)
    return ""


def _required_int(record: Mapping[str, Any], *fields: str) -> int:
    value = _optional_int(record, *fields)
    if value is None:
        raise BoltCsvImportError(f"Resolved metadata is missing required integer field(s): {', '.join(fields)}.")
    return value


def _optional_int(record: Mapping[str, Any], *fields: str) -> int | None:
    for field_name in fields:
        value = record.get(field_name)
        if value in (None, ""):
            continue
        try:
            return int(value)
        except (TypeError, ValueError) as exc:
            raise BoltCsvImportError(f"Resolved field {field_name!r} is not an integer: {value!r}.") from exc
    return None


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
