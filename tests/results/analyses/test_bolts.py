from datetime import datetime, timezone

import pytest

from owi.metadatabase.results import BoltMeasurements as PublicBoltMeasurements
from owi.metadatabase.results.analyses.bolts import (
    BOLT_MEASUREMENTS_ANALYSIS_NAME,
    BoltMeasurementRow,
    BoltMeasurements,
)
from owi.metadatabase.results.registry import default_registry


def test_bolt_measurements_analysis_is_registered() -> None:
    assert BOLT_MEASUREMENTS_ANALYSIS_NAME in default_registry.names()
    assert PublicBoltMeasurements.analysis_name == BOLT_MEASUREMENTS_ANALYSIS_NAME


def test_bolt_measurement_row_documents_normalized_shape() -> None:
    row = BoltMeasurementRow(
        ref_timestamp=datetime(2000, 7, 25, 12, 31, 49, tzinfo=timezone.utc),
        bolt_number=1,
        joint_id=2,
        metrics={"Load": 2431.0},
        metric_units={"Load": "kN"},
    )

    assert row.bolt_number == 1
    assert row.metrics["Load"] == 2431.0


def test_bolt_measurements_analysis_methods_are_skeletons() -> None:
    analysis = BoltMeasurements()

    with pytest.raises(NotImplementedError):
        analysis.to_results({"rows": []})
