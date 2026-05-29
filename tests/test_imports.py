"""Test basic package imports."""

from owi.metadatabase.results import BoltMeasurements, __version__
from owi.metadatabase.results.processing import load_bolt_measurements_from_csv
from owi.metadatabase.results.services import prepare_bolt_measurement_upload


def test_version() -> None:
    """Test that version is accessible."""
    assert __version__ == "0.2.8"


def test_bolt_processing_public_import() -> None:
    """Test that the bolt processing skeleton is available."""
    assert callable(load_bolt_measurements_from_csv)


def test_bolt_upload_service_public_import() -> None:
    """Test that the bolt upload service skeleton is available."""
    assert callable(prepare_bolt_measurement_upload)


def test_bolt_analysis_public_import() -> None:
    """Test that the bolt analysis contract is available."""
    assert BoltMeasurements.analysis_name == "BoltMeasurements"
