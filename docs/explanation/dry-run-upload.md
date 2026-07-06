# Optional Upload Dry Runs

Dry-run upload support is an optional validation aid. It uses the same result
upload method names as a live upload, but replaces the backend transport with
an in-memory client.

## Goal

The dry-run path answers two questions before a real backend mutation:

- which create, patch, and lookup operations would the upload workflow execute;
- which payloads would be sent for each operation.

It should not add a `dry_run` flag to `ResultsAPI` or the service layer. Result
upload workflows already depend on API-shaped transport methods, so dry-run
behavior belongs in a transport replacement.

## Shape

Users construct a dry-run client and pass it to the upload workflow that would
normally receive `ResultsAPI`:

```python
dry_api = DryRunResultsAPI(...)

upload_result = dry_api.create_or_update_results_bulk(payloads)
operations = dry_api.operations
```

Analysis creation follows the same pattern:

```python
created = dry_api.create_analysis(analysis_payload)
analysis_id = created["id"]
```

## Expected Behavior

A dry-run client:

- never calls `requests` or any live backend transport;
- assigns deterministic synthetic ids to records it creates;
- records operations in execution order;
- exposes recorded payloads grouped by resource type;
- returns response dictionaries shaped like `ResultsAPI` mutation and lookup results;
- requires explicit seed data for lookups that depend on existing backend rows.

Analysis dry-run lookup seeds cover existing analyses. Result dry-run lookup
seeds cover existing result rows used by create-or-update workflows.

## Boundaries

Dry-run upload support is not a second upload implementation. Payload
construction, validation, analysis serialization, and result serialization
should continue to live in the existing workflow code.

The dry-run client is responsible only for replacing backend mutation and lookup
methods with deterministic recording behavior.
