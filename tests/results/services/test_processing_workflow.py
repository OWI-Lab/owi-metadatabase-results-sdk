from pathlib import Path

import pytest

from owi.metadatabase.results.services.processing_workflow import (
    ProcessingDryRun,
    ResolvedProject,
    UnresolvedReference,
)


def test_processing_dry_run_documents_generic_shape(tmp_path: Path) -> None:
    dry_run = ProcessingDryRun(source_path=tmp_path / "source.csv", analysis_name="ExampleAnalysis")

    assert dry_run.source_path.name == "source.csv"
    assert dry_run.analysis_name == "ExampleAnalysis"
    assert dry_run.result_series == []


def test_processing_dry_run_methods_are_skeletons(tmp_path: Path) -> None:
    dry_run = ProcessingDryRun(source_path=tmp_path / "source.csv", analysis_name="ExampleAnalysis")

    with pytest.raises(NotImplementedError):
        dry_run.summary()


def test_resolved_project_documents_generic_metadata_shape() -> None:
    project = ResolvedProject(id=33, title="Example Project")

    assert project.id == 33
    assert project.title == "Example Project"


def test_unresolved_reference_documents_generic_diagnostics_shape() -> None:
    unresolved = UnresolvedReference(
        kind="location",
        key={"source_label": "GA1"},
        reason="No matching location.",
    )

    assert unresolved.kind == "location"
    assert unresolved.key["source_label"] == "GA1"
