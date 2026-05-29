from pathlib import Path

import pytest

from owi.metadatabase.results.services import prepare_bolt_measurement_upload as public_prepare_upload
from owi.metadatabase.results.services.bolts import (
    BoltMetadataResolver,
    ResolvedBolt,
    prepare_bolt_measurement_upload,
)
from owi.metadatabase.results.services.metadata import LocationResolver, ModelDefinitionResolver, ProjectResolver


class DummyAPI:
    """Minimal placeholder for service skeleton tests."""


def test_resolved_bolt_documents_bolt_metadata_shape() -> None:
    bolt = ResolvedBolt(id=1, joint_id=2, bolt_number=3)

    assert bolt.id == 1
    assert bolt.joint_id == 2
    assert bolt.bolt_number == 3


def test_bolt_metadata_resolver_composes_required_capabilities() -> None:
    assert issubclass(BoltMetadataResolver, ProjectResolver)
    assert issubclass(BoltMetadataResolver, LocationResolver)
    assert issubclass(BoltMetadataResolver, ModelDefinitionResolver)


def test_prepare_bolt_measurement_upload_is_skeleton(tmp_path: Path) -> None:
    path = tmp_path / "measurements.csv"
    path.write_text("placeholder", encoding="utf-8")

    assert public_prepare_upload is prepare_bolt_measurement_upload
    with pytest.raises(NotImplementedError):
        prepare_bolt_measurement_upload(DummyAPI(), path, project="Example Project")  # type: ignore[arg-type]
