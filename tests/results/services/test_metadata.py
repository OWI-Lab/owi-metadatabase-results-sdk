import pytest

from owi.metadatabase.results.services.metadata import (
    LocationResolver,
    ModelDefinitionResolver,
    ProjectResolver,
    ResolvedLocation,
    ResolvedModelDefinition,
    ResolvedProject,
)


def test_resolved_metadata_shapes() -> None:
    project = ResolvedProject(id=1, title="Example Project")
    location = ResolvedLocation(id=2, title="Example Location")
    model_definition = ResolvedModelDefinition(id=3, title="Example Model")

    assert project.id == 1
    assert location.title == "Example Location"
    assert model_definition.title == "Example Model"


def test_resolver_capabilities_are_skeletons() -> None:
    project_resolver = ProjectResolver()
    location_resolver = LocationResolver()
    model_definition_resolver = ModelDefinitionResolver()

    with pytest.raises(NotImplementedError):
        project_resolver.resolve_project("Example Project")

    with pytest.raises(NotImplementedError):
        location_resolver.resolve_location(None, "Example Location")

    with pytest.raises(NotImplementedError):
        model_definition_resolver.resolve_model_definition(None, "Example Model")
