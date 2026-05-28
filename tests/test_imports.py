"""Test basic package imports."""

from owi.metadatabase.results import __version__
from owi.metadatabase.results.importers import prepare_bolt_csv_import


def test_version() -> None:
    """Test that version is accessible."""
    assert __version__ == "0.2.8"


def test_bolt_importer_public_import() -> None:
    """Test that the bolt importer is available from the importers package."""
    assert callable(prepare_bolt_csv_import)
