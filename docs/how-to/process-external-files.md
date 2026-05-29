# Process External Files

This page describes the intended SDK architecture for processing external raw
data files into Results analyses.  

## Intended Boundaries

External file workflows are split across three layers.

| Layer | Module pattern | Responsibility |
|-------|----------------|----------------|
| Analysis | `owi.metadatabase.results.analyses.<analysis>` | Owns the canonical result contract and conversion to/from `ResultSeries`. |
| Processing | `owi.metadatabase.results.processing.<domain>` | Reads source files such as CSV/XLSX/JSON/... and returns normalized analysis inputs. |
| Service | `owi.metadatabase.results.services.<domain>` | Resolves backend references, builds dry-run state, and uploads after review. |

Generic dry-run and metadata contracts live in
`owi.metadatabase.results.services.processing_workflow`. Domain-specific
services should import those contracts instead of putting all logic in one
shared workflow module.

This keeps:

- file-format parsing out of analysis classes;
- domain-specific processing out of `ResultsAPI`;
- reusable dry-run concepts available for future workflows;
- analysis-specific behavior close to the corresponding `analyses/` module.

## Target Flow

Every external-file workflow should follow the same shape:

```python
from owi.metadatabase.results import ResultsAPI

api = ResultsAPI(token="your-api-token")

dry_run = prepare_domain_upload(
    api,
    "source-file.csv",
    project="Project title",
)

print(dry_run.summary())
dry_run.upload()
```

The concrete function name depends on the domain. For bolt measurements, the
 function is:

```python
from owi.metadatabase.results.services import prepare_bolt_measurement_upload
```

## Future Workflows

The same structure should be used for future external data pipelines.

Each workflow should add only the domain-specific processing and service module
it needs while reusing the generic dry-run concepts.
