"""Dry-run upload transport for results persistence.

The classes in this module are protocol-compatible stand-ins for the live
``ResultsAPI`` mutation surface used by result upload workflows. They are
intended to record lookup, create, and patch operations without calling a
backend.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

DryRunAction = Literal["lookup", "create", "patch"]
DryRunPayload = Mapping[str, Any] | Sequence[Mapping[str, Any]]


@dataclass(frozen=True)
class DryRunOperation:
    """One backend-facing operation captured by a dry-run results client.

    Parameters
    ----------
    action
        Kind of operation the upload workflow requested.
    resource
        Results resource name, such as ``"analysis"``, ``"result"``, or
        ``"result_bulk"``.
    payload
        Mutation payload for create or patch operations.
    filters
        Lookup filters for list or get-style operations.
    object_id
        Detail id for patch-style operations.
    """

    action: DryRunAction
    resource: str
    payload: DryRunPayload | None = None
    filters: Mapping[str, Any] | None = None
    object_id: int | None = None


class DryRunResultsAPI:
    """Operation-recorder surface for dry-run result uploads.

    Parameters
    ----------
    starting_id
        First synthetic id to assign during dry-run creation.
    analyses
        Seed rows used by analysis list and get operations.
    results
        Seed rows used by result list and get operations.
    """

    def __init__(
        self,
        *,
        starting_id: int = 1,
        analyses: Sequence[Mapping[str, Any]] = (),
        results: Sequence[Mapping[str, Any]] = (),
    ) -> None:
        self.starting_id = starting_id
        self.analyses = tuple(dict(row) for row in analyses)
        self.results = tuple(dict(row) for row in results)
        self._operations: list[DryRunOperation] = []

    @property
    def operations(self) -> tuple[DryRunOperation, ...]:
        """Recorded operations in upload execution order."""
        return tuple(self._operations)

    def ping(self) -> str:
        """Return a basic health response without contacting a backend."""
        return "ok"

    def summary(self) -> Mapping[str, int]:
        """Return operation counts grouped by resource.

        Follow-up implementation will populate this from recorded operations.
        """
        self._not_implemented("summary")

    def list_analyses(self, name: str | None = None, **kwargs: Any) -> dict[str, Any]:
        """Resolve seeded analysis rows during dry-run upload."""
        self._not_implemented("list_analyses")

    def get_analysis(self, **kwargs: Any) -> dict[str, Any]:
        """Resolve one seeded analysis row during dry-run upload."""
        self._not_implemented("get_analysis")

    def list_results(self, **kwargs: Any) -> dict[str, Any]:
        """Resolve seeded result rows during dry-run upload."""
        self._not_implemented("list_results")

    def get_results_raw(self, **kwargs: Any) -> dict[str, Any]:
        """Resolve one seeded result row during dry-run upload."""
        self._not_implemented("get_results_raw")

    def create_analysis(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Record an analysis create operation."""
        self._not_implemented("create_analysis")

    def create_result(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Record a single result create operation."""
        self._not_implemented("create_result")

    def create_results_bulk(self, payloads: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        """Record a bulk result create operation."""
        self._not_implemented("create_results_bulk")

    def create_or_update_results_bulk(self, payloads: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        """Record result lookup, create, and patch operations for an upsert upload."""
        self._not_implemented("create_or_update_results_bulk")

    def update_result(self, result_id: int, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Record a single result patch operation."""
        self._not_implemented("update_result")

    def _not_implemented(self, method_name: str) -> None:
        raise NotImplementedError(
            f"{self.__class__.__name__}.{method_name} recording behavior is not implemented yet."
        )


__all__ = [
    "DryRunAction",
    "DryRunOperation",
    "DryRunPayload",
    "DryRunResultsAPI",
]
