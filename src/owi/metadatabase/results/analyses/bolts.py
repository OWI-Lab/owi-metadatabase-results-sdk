"""Analysis contract for bolt measurement result series.

This module defines the SDK-facing shape of bolt measurement data after any
external file has already been parsed and backend references have been
resolved. File-specific concerns such as CSV/XLSX parsing belong in
``owi.metadatabase.results.processing``. API orchestration belongs in
``owi.metadatabase.results.services``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from ..models import AnalysisKind, PlotRequest, PlotResponse, RelatedObject, ResultScope, ResultSeries
from ..registry import register_analysis
from .base import BaseAnalysis

BOLT_MEASUREMENTS_ANALYSIS_NAME = "BoltMeasurements"
DEFAULT_BOLT_METRIC_COLUMNS = (
    "Load/kN",
    "PhaseShift",
    "RefTOF/ns",
    "ActTOF/ns",
    "Act CableTOF/ns",
    "Act Temp/degC",
    "Torque/Nm",
)


class BoltMeasurementRow(BaseModel):
    """One normalized bolt measurement row ready for result conversion.

    Expected behavior:
    - ``ref_timestamp`` is the measurement reference timestamp.
    - ``metrics`` stores normalized metric names mapped to numeric or missing
      values.
    - ``metric_units`` stores the unit for each metric name.
    - ``related_object`` points to the resolved bolt backend object when known.
    """

    model_config = ConfigDict(extra="forbid")

    ref_timestamp: datetime
    bolt_number: int
    joint_id: int
    metrics: Mapping[str, float | None] = Field(default_factory=dict)
    metric_units: Mapping[str, str] = Field(default_factory=dict)
    application: str | None = None
    site_id: int | None = None
    location_id: int | None = None
    related_object: RelatedObject | None = None


class BoltMeasurementsInput(BaseModel):
    """Validated input payload for the bolt measurements analysis."""

    model_config = ConfigDict(extra="forbid")

    rows: list[BoltMeasurementRow] = Field(default_factory=list)


@register_analysis
class BoltMeasurements(BaseAnalysis):
    """Time-series analysis contract for bolt measurements.

    Intended behavior:
    - group rows by ``joint_id``, ``bolt_number``, and metric;
    - store reference timestamps as epoch seconds in column 1;
    - store the metric values in column 2, preserving missing values as
      ``None``;
    - link result rows to the resolved bolt through ``related_object``;
    - reconstruct a long dataframe from persisted result rows.
    """

    analysis_name = BOLT_MEASUREMENTS_ANALYSIS_NAME
    analysis_kind = AnalysisKind.TIME_SERIES.value
    result_scope = ResultScope.LOCATION.value
    default_plot_type = "time_series"

    def validate_inputs(self, payload: Any) -> BoltMeasurementsInput:
        """Validate bolt measurement rows.

        Future implementation should accept dictionaries, pandas records, and
        existing ``BoltMeasurementsInput`` instances, returning one validated
        model.
        """
        raise NotImplementedError

    def compute(self, payload: Any) -> pd.DataFrame:
        """Normalize bolt measurement input into a long dataframe."""
        raise NotImplementedError

    def to_results(self, payload: Any) -> list[ResultSeries]:
        """Convert validated bolt measurements to SDK ``ResultSeries`` rows."""
        raise NotImplementedError

    def from_results(self, results: Sequence[ResultSeries]) -> pd.DataFrame:
        """Reconstruct normalized bolt measurement rows from stored results."""
        raise NotImplementedError

    def plot(
        self,
        results: Sequence[ResultSeries],
        request: PlotRequest | None = None,
        plot_strategy: Any | None = None,
    ) -> PlotResponse:
        """Render bolt measurement results.

        Initial implementation may delegate to the generic time-series plot.
        Dedicated bolt plots can be added after the persisted data contract is
        stable.
        """
        raise NotImplementedError


__all__ = [
    "BOLT_MEASUREMENTS_ANALYSIS_NAME",
    "DEFAULT_BOLT_METRIC_COLUMNS",
    "BoltMeasurementRow",
    "BoltMeasurements",
    "BoltMeasurementsInput",
]
