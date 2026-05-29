from pathlib import Path

import pytest

from owi.metadatabase.results.services.bolts import ResolvedBolt, prepare_bolt_measurement_upload


class DummyAPI:
    """Minimal placeholder for service skeleton tests."""


def test_resolved_bolt_documents_bolt_metadata_shape() -> None:
    bolt = ResolvedBolt(id=5284, joint_id=1000, bolt_number=1)

    assert bolt.id == 5284
    assert bolt.joint_id == 1000
    assert bolt.bolt_number == 1


def test_prepare_bolt_measurement_upload_is_skeleton(tmp_path: Path) -> None:
    path = tmp_path / "measurements.csv"
    path.write_text("placeholder", encoding="utf-8")

    with pytest.raises(NotImplementedError):
        prepare_bolt_measurement_upload(DummyAPI(), path, project="Norther")  # type: ignore[arg-type]
