from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import pandas as pd
import pytest

from owi.metadatabase.results.importers.bolts import (
    BoltCsvImportError,
    ResolvedBolt,
    ResolvedLocation,
    ResolvedModelDefinition,
    ResolvedProject,
    parse_bolt_measurement_csv,
    prepare_bolt_csv_import,
    prepare_bolt_csv_import_payloads,
)


def test_parse_bolt_measurement_csv_accepts_time_before_date_timestamps(tmp_path: Path) -> None:
    path = _write_csv(
        tmp_path,
        "\n".join(
            [
                "Project: WTG-GA1 AFTER TENSIONING;;;;",
                "Date: 2000-07-31 09:45;;;;",
                "Bolt Number;JointID;Application;Load/kN;Ref Timestamp",
                "1;1000;M50x500 Batch 2;2431;12:31:49 2000-07-25",
            ]
        ),
    )

    parsed = parse_bolt_measurement_csv(path)

    assert parsed.project_text == "WTG-GA1 AFTER TENSIONING"
    assert parsed.file_date.isoformat() == "2000-07-31T09:45:00+00:00"
    assert len(parsed.rows) == 1
    assert parsed.rows[0].ref_timestamp.isoformat() == "2000-07-25T12:31:49+00:00"


def test_prepare_bolt_csv_import_payloads_builds_analysis_and_results(tmp_path: Path) -> None:
    path = _write_valid_csv(tmp_path)

    dry_run = prepare_bolt_csv_import_payloads(
        path,
        project=ResolvedProject(id=33, title="Norther"),
        model_definition=ResolvedModelDefinition(id=7, model_definition="as-inspected"),
        location=ResolvedLocation(id=392, title="WTG-GA1"),
        bolts_by_key={(1000, 1): ResolvedBolt(id=5284, joint_id=1000, bolt_number=1)},
    )

    assert dry_run.analysis_payload["name"] == "Bolts_AfterTensioning_20000731094500"
    assert dry_run.analysis_payload["model_definition"] == 7
    assert dry_run.analysis_payload["location"] == 392
    assert "description" not in dry_run.analysis_payload
    assert "timestamp" not in dry_run.analysis_payload
    assert dry_run.unresolved_bolts == []

    load_payload = next(payload for payload in dry_run.result_payloads if payload["name_col2"] == "Load")
    assert load_payload["value_col2"] == [None, 2431.0]
    assert load_payload["units_col2"] == "kN"
    assert load_payload["related_object"] == {"type": "bolts.intellifast", "id": 5284}
    assert load_payload["additional_data"]["applications"] == ["M50x500 Batch 2"]
    assert "description" not in load_payload
    assert "name_col3" not in load_payload
    assert "units_col3" not in load_payload
    assert "value_col3" not in load_payload
    assert "metric" not in load_payload["additional_data"]
    assert "series_key" not in load_payload["additional_data"]
    assert "related_object_id" not in load_payload["additional_data"]
    assert "location_title" not in load_payload["additional_data"]


def test_prepare_bolt_csv_import_payloads_reports_unresolved_bolts(tmp_path: Path) -> None:
    path = _write_csv(
        tmp_path,
        "\n".join(
            [
                "Project: WTG-GA1 AFTER TENSIONING;;;;",
                "Date: 2000-07-31 09:45:00;;;;",
                "Bolt Number;JointID;Application;Load/kN;Ref Timestamp",
                "2;2000;M50x500 Batch 3;2623;2000-07-25 11:24:52",
            ]
        ),
    )

    dry_run = prepare_bolt_csv_import_payloads(
        path,
        project=ResolvedProject(id=33, title="Norther"),
        model_definition=ResolvedModelDefinition(id=7, model_definition="as-inspected"),
        location=ResolvedLocation(id=392, title="WTG-GA1"),
        bolts_by_key={},
    )

    assert dry_run.result_count == 0
    assert len(dry_run.unresolved_bolts) == 1
    assert dry_run.unresolved_bolts[0].bolt_number == 2
    assert dry_run.unresolved_bolts[0].joint_id == 2000


def test_prepare_bolt_csv_import_payloads_allows_user_extensions(tmp_path: Path) -> None:
    path = _write_valid_csv(tmp_path)

    dry_run = prepare_bolt_csv_import_payloads(
        path,
        project=ResolvedProject(id=33, title="Norther"),
        model_definition=ResolvedModelDefinition(id=7, model_definition="as-inspected"),
        location=ResolvedLocation(id=392, title="WTG-GA1"),
        bolts_by_key={(1000, 1): ResolvedBolt(id=5284, joint_id=1000, bolt_number=1)},
        analysis_overrides={"description": "user supplied"},
        analysis_additional_data={"campaign": "Q1"},
        result_overrides={"description": "user result description"},
        result_additional_data={"operator": "external"},
    )

    assert dry_run.analysis_payload["description"] == "user supplied"
    assert dry_run.analysis_payload["additional_data"]["campaign"] == "Q1"
    assert dry_run.result_payloads[0]["description"] == "user result description"
    assert dry_run.result_payloads[0]["additional_data"]["operator"] == "external"


def test_parse_bolt_measurement_csv_rejects_xlsx(tmp_path: Path) -> None:
    path = tmp_path / "loadview.xlsx"
    path.write_bytes(b"not csv")

    with pytest.raises(BoltCsvImportError, match="Unsupported measurement file extension"):
        parse_bolt_measurement_csv(path)


def test_prepare_bolt_csv_import_resolves_metadata_and_prepares_dry_run(tmp_path: Path) -> None:
    path = _write_valid_csv(tmp_path)
    api = FakeResultsAPI()

    dry_run = prepare_bolt_csv_import(api, path, project="Norther")

    assert dry_run.project == ResolvedProject(id=33, title="Norther")
    assert dry_run.location == ResolvedLocation(id=392, title="WTG-GA1")
    assert dry_run.model_definition == ResolvedModelDefinition(
        id=7,
        model_definition="as-inspected",
        title="as-inspected",
    )
    assert dry_run.result_count > 0
    assert dry_run.unresolved_bolts == []
    intellifast_requests = [
        request for request in api.requests if urlparse(request["url"]).path.endswith("/bolts/userroutes/intellifasts/")
    ]
    assert len(intellifast_requests) == 1


def test_prepare_bolt_csv_import_uses_location_mapping(tmp_path: Path) -> None:
    path = _write_csv(
        tmp_path,
        "\n".join(
            [
                "Project: FILE-GA1 AFTER TENSIONING;;;;",
                "Date: 2000-07-31 09:45:00;;;;",
                "Bolt Number;JointID;Application;Load/kN;Ref Timestamp",
                "1;1000;M50x500 Batch 2;2431;2000-07-25 12:31:49",
            ]
        ),
    )
    api = FakeResultsAPI()

    dry_run = prepare_bolt_csv_import(api, path, project="Norther", location_mapping={"FILE-GA1": "WTG-GA1"})

    assert dry_run.location.title == "WTG-GA1"


def test_bolt_csv_import_upload_creates_analysis_and_results(tmp_path: Path) -> None:
    path = _write_valid_csv(tmp_path)
    api = FakeResultsAPI()
    dry_run = prepare_bolt_csv_import(api, path, project="Norther")

    upload = dry_run.upload()

    assert upload["analysis_id"] == 101
    assert api.created_analyses[0]["name"] == "Bolts_AfterTensioning_20000731094500"
    assert "description" not in api.created_analyses[0]
    assert "timestamp" not in api.created_analyses[0]
    assert len(api.uploaded_results) == dry_run.result_count
    assert {payload["analysis"] for payload in api.uploaded_results} == {101}
    assert all("name_col3" not in payload for payload in api.uploaded_results)


def test_bolt_csv_import_upload_requires_resolved_bolts(tmp_path: Path) -> None:
    path = _write_valid_csv(tmp_path)
    api = FakeResultsAPI(resolve_bolts=False)
    dry_run = prepare_bolt_csv_import(api, path, project="Norther")

    with pytest.raises(BoltCsvImportError, match="unresolved"):
        dry_run.upload()


class FakeResponse:
    def __init__(self, payload: Any) -> None:
        self._payload = payload
        self.status_code = 200
        self.reason = "OK"
        self.text = ""

    def json(self) -> Any:
        return self._payload


class FakeResultsAPI:
    base_api_root = "https://example.test/api/v1"

    def __init__(self, *, resolve_bolts: bool = True) -> None:
        self.resolve_bolts = resolve_bolts
        self.requests: list[dict[str, Any]] = []
        self.created_analyses: list[dict[str, Any]] = []
        self.uploaded_results: list[dict[str, Any]] = []

    def _authenticated_request(self, method: str, url: str, payload: Any) -> FakeResponse:
        self.requests.append({"method": method, "url": url, "payload": payload})
        parsed_url = urlparse(url)
        params = {key: values[0] for key, values in parse_qs(parsed_url.query).items()}
        path = parsed_url.path
        if path.endswith("/locations/projectsites/"):
            return FakeResponse([{"id": 33, "title": "Norther"}] if params.get("projectsite") == "Norther" else [])
        if path.endswith("/locations/assetlocations/"):
            if params.get("assetlocation") == "WTG-GA1" or params.get("title__iexact") == "WTG-GA1":
                return FakeResponse([{"id": 391, "location": 392, "title": "WTG-GA1"}])
            return FakeResponse([])
        if path.endswith("/geometry/userroutes/modeldefinitions/"):
            return FakeResponse(
                [
                    {"id": 4, "title": "as-designed", "project": 33},
                    {"id": 7, "title": "as-inspected", "project": 33},
                ]
            )
        if path.endswith("/bolts/userroutes/intellifasts/"):
            if (
                self.resolve_bolts
                and params.get("joint_id") == "1000"
                and params.get("bolt_number") == "1"
                and params.get("location") == "WTG-GA1"
            ):
                return FakeResponse([{"id": 5284, "joint_id": 1000, "bolt_id": 1}])
            return FakeResponse([])
        return FakeResponse([])

    def list_analyses(self, name: str | None = None, **kwargs: Any) -> dict[str, Any]:
        return {"data": pd.DataFrame(), "exists": False, "response": None}

    def create_analysis(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.created_analyses.append(dict(payload))
        return {"id": 101, "data": pd.DataFrame([{"id": 101}]), "exists": True, "response": None}

    def create_or_update_results_bulk(self, payloads: list[dict[str, Any]]) -> dict[str, Any]:
        self.uploaded_results = [dict(payload) for payload in payloads]
        summary = [
            {
                "analysis": payload["analysis"],
                "short_description": payload["short_description"],
                "result_id": index,
                "action": "created",
            }
            for index, payload in enumerate(self.uploaded_results, start=1)
        ]
        return {"data": pd.DataFrame(summary), "exists": True, "response": None, "summary": summary}


def _write_valid_csv(tmp_path: Path) -> Path:
    return _write_csv(
        tmp_path,
        "\n".join(
            [
                "Project: WTG-GA1 AFTER TENSIONING;;;;;;;;;;;",
                "Date: 2000-07-31 09:45:00;;;;;;;;;;;",
                ";;;;;;;;;;;",
                (
                    "Bolt Number;JointID;Application;Load/kN;PhaseShift;RefTOF/ns;ActTOF/ns;"
                    "Act CableTOF/ns;Ref Timestamp;Act Timestamp;Act Temp/\u00b0C;Torque/Nm"
                ),
                "1;1000;M50x500 Batch 2;;736;206995.5;;;2000-07-25 12:31:49;;;;",
                (
                    "1;1000;M50x500 Batch 2;2431;736;206995.5;208932.3;56.8;"
                    "2000-07-25 12:31:49;2000-07-25 12:32:10;24.6;"
                ),
            ]
        ),
    )


def _write_csv(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "loadview.csv"
    path.write_text(content, encoding="utf-8")
    return path
