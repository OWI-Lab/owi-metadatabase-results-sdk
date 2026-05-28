from pathlib import Path

import pytest

from owi.metadatabase.results.importers.bolts import (
    BoltCsvImportError,
    ResolvedBolt,
    ResolvedLocation,
    ResolvedModelDefinition,
    ResolvedProject,
    parse_bolt_measurement_csv,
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
