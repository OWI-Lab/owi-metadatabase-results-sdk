from pathlib import Path

import pytest

from owi.metadatabase.results.analyses.bolts import DEFAULT_BOLT_METRIC_COLUMNS
from owi.metadatabase.results.processing.bolts import BoltCsvProcessingOptions, load_bolt_measurements_from_csv


def test_bolt_csv_processing_options_document_default_contract() -> None:
    options = BoltCsvProcessingOptions()

    assert options.delimiter == ";"
    assert options.metric_columns == DEFAULT_BOLT_METRIC_COLUMNS


def test_load_bolt_measurements_from_csv_is_skeleton(tmp_path: Path) -> None:
    path = tmp_path / "measurements.csv"
    path.write_text("placeholder", encoding="utf-8")

    with pytest.raises(NotImplementedError):
        load_bolt_measurements_from_csv(path)
