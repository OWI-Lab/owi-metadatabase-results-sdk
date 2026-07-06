from __future__ import annotations

import datetime as dt

import pytest

from owi.metadatabase.results import DryRunResultsAPI


def test_dry_run_results_api_exposes_seeded_operation_log_structure() -> None:
    dry_api = DryRunResultsAPI(
        starting_id=100,
        analyses=[{"id": 10, "name": "LifetimeDesignFrequencies"}],
        results=[{"id": 20, "analysis": 10, "short_description": "existing"}],
    )

    assert dry_api.ping() == "ok"
    assert dry_api.starting_id == 100
    assert dry_api.operations == ()
    assert dry_api.analyses == ({"id": 10, "name": "LifetimeDesignFrequencies"},)
    assert dry_api.results == ({"id": 20, "analysis": 10, "short_description": "existing"},)


@pytest.mark.xfail(
    raises=NotImplementedError,
    reason="Dry-run analysis and bulk result recording is implemented in a follow-up PR.",
    strict=True,
)
def test_dry_run_results_api_records_create_operations() -> None:
    dry_api = DryRunResultsAPI(starting_id=100)

    analysis = dry_api.create_analysis(
        {
            "name": "LifetimeDesignFrequencies",
            "model_definition_id": 4,
            "timestamp": dt.datetime(2026, 3, 24, 8, 0, tzinfo=dt.timezone.utc),
            "source": "file:///tmp/results.ipynb",
        }
    )
    result = dry_api.create_results_bulk(
        [
            {"analysis": analysis["id"], "short_description": "A", "name_col1": "frequency"},
            {"analysis": analysis["id"], "short_description": "B", "name_col1": "frequency"},
        ]
    )

    assert analysis["id"] == 100
    assert analysis["response"] is None
    assert list(result["data"]["id"]) == [101, 102]
    assert result["response"] is None
    assert [(operation.action, operation.resource) for operation in dry_api.operations] == [
        ("create", "analysis"),
        ("create", "result_bulk"),
    ]


@pytest.mark.xfail(
    raises=NotImplementedError,
    reason="Dry-run create-or-update recording is implemented in a follow-up PR.",
    strict=True,
)
def test_dry_run_results_api_records_create_or_update_operations() -> None:
    dry_api = DryRunResultsAPI(
        starting_id=100,
        results=[{"id": 7, "analysis": 10, "short_description": "existing", "name_col1": "frequency"}],
    )
    payloads = [
        {"analysis": 10, "short_description": "existing", "name_col1": "frequency"},
        {"analysis": 10, "short_description": "new", "name_col1": "frequency"},
    ]

    result = dry_api.create_or_update_results_bulk(payloads)

    assert result["summary"] == [
        {"analysis": 10, "short_description": "existing", "result_id": 7, "action": "updated"},
        {"analysis": 10, "short_description": "new", "result_id": 100, "action": "created"},
    ]
    assert result["response"] is None
    assert [(operation.action, operation.resource) for operation in dry_api.operations] == [
        ("lookup", "result"),
        ("create", "result_bulk"),
        ("patch", "result"),
    ]
    assert dry_api.operations[0].filters == {"analysis": 10}
    assert dry_api.operations[-1].object_id == 7
