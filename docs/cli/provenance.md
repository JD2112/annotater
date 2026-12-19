# Provenance record (`--provenance`)

`annotater annotate --provenance FILE` writes a versioned JSON record
describing the run that actually happened: actual package and engine
versions, requested vs effective scientific parameters, declared vs
applied coordinate conventions, SHA-256 digests of the exact bytes
consumed and emitted, chromosome registry/custom mapping identity,
normalization and feature-filter reports, statistics, warnings and output
details. It is separate from the result file and is never written to
stdout.

The record is a **description of the run that happened**, not a promise
of absolute reproducibility. Environment drift, timestamps embedded in
XLSX, elapsed time, and filesystem crashes outside the documented
publication contract remain outside what the record can guarantee.

## Schema identity and location

- Schema identity: `annotater-run-record/1` (also the schema `$id`).
- JSON Schema dialect: Draft 2020-12
  (`https://json-schema.org/draft/2020-12/schema`).
- The schema ships inside the package/wheel as
  `streamlit_app/core/annotater_run_record_v1.schema.json`.
- Locate the installed schema with `importlib.resources`:

```python
from importlib import resources

print(
    resources.files("streamlit_app.core")
    .joinpath("annotater_run_record_v1.schema.json")
)
```

or as a one-liner:

```bash
python -c 'from importlib import resources; print(resources.files("streamlit_app.core").joinpath("annotater_run_record_v1.schema.json"))'
```

The record validates against this shipped schema (Draft 2020-12). The
schema file is included in the wheel and the source distribution; the
packaging-contract smoke checks its presence and validates real records
without extra dependencies.

## Example run record

The command below is a real run against the bundled example files (run
from the repository root, or with a copy of `data/examples/` in the
working directory). It uses the Bedtools engine and writes both the TSV
result and `run.json`:

<!-- cli-file-example: provenance -->
```bash
annotater annotate \
  --query data/examples/example_coordinates.bed \
  --annotation data/examples/example_annotations.gff3 \
  --engine bedtools \
  --output result.tsv \
  --provenance run.json
```
<!-- cli-file-record: provenance -->
```json
{
  "schema": "annotater-run-record/1",
  "annotater": {
    "version": "0.1.1",
    "version_source": "installed-metadata"
  },
  "runtime": {
    "python_version": "3.12.13",
    "python_implementation": "CPython",
    "engine_packages": {
      "polars-bio": "0.38.0",
      "pybedtools": "0.12.1",
      "pysam": "0.24.1"
    },
    "bedtools": {
      "version_output": "bedtools v2.31.1",
      "unavailable_reason": null
    }
  },
  "engine": {
    "requested": "bedtools",
    "executed": "bedtools",
    "label": "Bedtools"
  },
  "parameters": {
    "mode": "overlap",
    "join": "left",
    "use_strand": false,
    "min_overlap": {
      "requested": null,
      "effective": null
    },
    "feature_filter": {
      "requested": {
        "option": "default",
        "feature_types": [
          "gene"
        ]
      },
      "effective": {
        "applied": true,
        "total_rows": 8,
        "used_rows": 3,
        "selected": [
          "gene"
        ]
      },
      "reason": null
    }
  },
  "inputs": {
    "query": {
      "path": "data/examples/example_coordinates.bed",
      "sha256": "bc9592c67f9bc5a7ec1b027f5ff6a0aafb7541254abd4f0dda92c4d25655b888",
      "format": "bed",
      "coordinate_system": {
        "declared": "auto",
        "applied": "0-based",
        "applied_reason": null
      },
      "custom_column_mapping": null
    },
    "annotation": {
      "path": "data/examples/example_annotations.gff3",
      "sha256": "eb3711e31e0483267c399ba00a86f91a83c8d6bdcac960bde634de0aea4cc1e1",
      "format": "gff",
      "coordinate_system": {
        "declared": "auto",
        "applied": "1-based",
        "applied_reason": null
      },
      "custom_column_mapping": null
    }
  },
  "chromosome_source": {
    "kind": "none",
    "chr_naming": null,
    "assembly": null,
    "custom_mapping": null
  },
  "chromosome_normalization": null,
  "statistics": {
    "query_rows": 6,
    "annotation_rows": 3,
    "result_rows": 6,
    "matched_query_count": 3,
    "exported_rows": 6,
    "elapsed_seconds": 0.028900375007651746
  },
  "warnings": [],
  "output": {
    "format": "tsv",
    "filter": "all",
    "destination": "result.tsv",
    "sha256": "e644d41732cf00e4bb4c93bc0d483bec72869f63265b0368e180ebccca487781",
    "bytes": 921
  }
}
```
<!-- /cli-file-example -->

`elapsed_seconds` and some runtime fields naturally differ on another run
or environment; the record always carries the values of the run that
produced it. Paths are recorded as given on the command line.

## What each part records

### Actual versions, never hardcoded

- `annotater.version` comes from installed distribution metadata
  (`importlib.metadata`). When running an uninstalled source checkout it
  is the explicit marker `source-uninstalled` with
  `version_source = "source-uninstalled"`; no version number is fabricated.
- `runtime.python_version` / `python_implementation` are observed from
  the running interpreter.
- `runtime.engine_packages` records installed metadata versions for
  `polars-bio`, `pybedtools` and `pysam`, or `null` when metadata is
  unavailable.
- `runtime.bedtools.version_output` records the actual stdout of
  `bedtools --version` **only when the Bedtools engine executed**; when the
  other engine ran or the binary is unavailable it is `null` with
  `unavailable_reason` explaining why. `engine.requested`, `executed` and
  `label` are recorded separately, so `executed` proves which engine ran
  (there is no fallback).

### Requested vs effective parameters

- `parameters.min_overlap.requested` is the option value as given (`null`
  when omitted); `effective` is what execution actually applied (`0`
  becomes `null`, and non-overlap modes do not apply it).
- `parameters.feature_filter.requested` records which option was used
  (`default` -> `gene`, `feature-type` -> the requested list, or
  `no-feature-filter` -> empty); `effective` is the feature-filter report
  from the execution layer (`applied`, `total_rows`, `used_rows`,
  `selected`) or `null` with a `reason` when no filter was applied (for
  example non-GFF/GTF annotation, filter disabled, or no report).

### Declared vs applied coordinate conventions

For each input, `coordinate_system.declared` is the CLI declaration
(`auto`, `0-based`, `1-based`) and `coordinate_system.applied` is the
system the parser actually applied (`source_coordinate_system`), with
`applied_reason` explaining a missing applied value. An authoritative
file extension fixes the format's coordinate system even when the
declaration differs; the record shows both values rather than hiding the
difference.

### Digests of the bytes actually consumed and emitted

- `inputs.query.sha256` and `inputs.annotation.sha256` are lowercase
  SHA-256 of the exact input bytes the loaders consumed. With
  `--provenance`, the CLI reads and stages each input once and hashes
  those exact bytes.
- `output.sha256` and `output.bytes` are the SHA-256 and byte length of
  the exact serialized output bytes actually published (after
  `--filter`). For `--output -` the destination is the sentinel `"-"` and
  the digest is over the exact byte stream emitted to stdout.
- Verify them independently, for example:

```bash
sha256sum data/examples/example_coordinates.bed \
          data/examples/example_annotations.gff3 \
          result.tsv
# macOS:
shasum -a 256 data/examples/example_coordinates.bed \
             data/examples/example_annotations.gff3 \
             result.tsv
```

Compare the printed digests with `inputs.query.sha256`,
`inputs.annotation.sha256` and `output.sha256` in `run.json`.

### Chromosome registry and custom mapping provenance

- `chromosome_source.kind` is `none`, `assembly` or `custom-mapping`.
- For a bundled assembly, `assembly.requested` is the id/alias as given,
  and `assembly.assembly_id`, `registry_name` and `registry_sha256` (the
  digest of the bundled registry data bytes as shipped) are recorded when
  available; `registry_sha256_reason` explains a `null` digest.
- For a custom mapping file, `custom_mapping` records the path as given,
  the SHA-256 of the mapping bytes and the row count; custom mappings are
  structurally checked, never biologically verified.
- `chromosome_normalization` carries the full normalization report per
  side (renames, unknown identifiers, no-alias identifiers, collapses,
  changed/unresolved row counts, completeness), or `null` when no
  normalization was requested.

### Canonical vs exported statistics and warnings

- `statistics.result_rows` is the canonical (unfiltered) result row
  count; `statistics.exported_rows` is the number of rows actually
  exported after `--filter`. `query_rows`, `annotation_rows` (after
  feature filtering), `matched_query_count` and `elapsed_seconds` describe
  the executed run.
- `warnings` is a structured list of `{code, message}` objects (for
  example `no_shared_identifiers`) emitted by the execution layer.

### Reading `null`

`null` means the value was genuinely unavailable from the current
execution — never a fabricated default. The schema provides a reason
field where useful (`applied_reason`, `unavailable_reason`,
`registry_sha256_reason`, `feature_filter.reason`). Examples:

- `runtime.bedtools.version_output` is `null` when the Polars-Bio engine
  ran or when the binary was not found; `unavailable_reason` says which.
- `runtime.engine_packages.*` is `null` when installed metadata for that
  distribution is unavailable.
- `chromosome_normalization` is `null` when no normalization was
  requested.
- `chromosome_source.assembly` / `custom_mapping` are `null` for the
  other source kind.
- `inputs.*.custom_column_mapping` is `null` for non-custom inputs.
- `output.destination` is `"-"` (not `null`) for a stdout run.

## Two-file publication and rollback

When `--provenance` is given, output and record are two destination
files. `--provenance` is always a file path; `-` (stdout) is refused, and
the record is never emitted to stdout.

- **Staging first.** Both the output bytes and the provenance bytes are
  fully prepared as temporary files in each destination's own directory
  (same filesystem) before either destination is published.
- **Publication order.** The result file is published first, then the
  provenance file.
- **Ordinary failure recovery.** If execution fails before publication,
  no output or provenance file is created or modified. If publication
  fails after the pre-publish backup step, a best-effort rollback restores
  the previous destination from its backup (or removes a newly published
  file that had no prior destination) and the CLI exits 1 with a message.
- **Overwrite backups.** Without `--force`, an existing destination is
  refused (exit 2). With `--force`, an existing destination is renamed
  aside to a temporary `.annotater-backup-*.bak` file beside it before
  publication; on success the backup is deleted.
- **Preserved backups when rollback cannot complete.** If restoring or
  removing a destination fails during rollback, the backup files are left
  in place, named in the error message, and the CLI exits 1 asking for
  manual recovery from those backup path(s).
- **Cleanup warning after success.** If both destinations were published
  but deleting a backup later fails, the publication is complete (exit 0),
  the undeleted backup remains beside the destination holding the previous
  bytes, and a best-effort warning names it. Warning emission failure
  never rolls back or fails a completed publication.
- **Honest non-transactional crash windows.** The separate filesystem
  operations (backup rename, output rename, provenance rename, backup
  deletion) are **not one atomic filesystem transaction**, and this
  contract does not describe them as one. A process or machine crash can
  leave: the new output published without the provenance record; a
  destination briefly absent while its `.annotater-backup-*.bak` backup
  sits beside it (crash between backup and publication); or an orphaned
  backup beside a successfully published destination (crash before
  cleanup). Every surviving backup holds the previous destination bytes
  for manual recovery.
- **Single-writer assumption.** The existence check and the publication
  rename are not one atomic operation. Concurrent writers to the same
  destination are outside the contract; use one writer per destination
  (standard for pipeline workloads).
- **stdout limitations.** Bytes already written to stdout cannot be
  retracted. A broken pipe or write failure is a failure (exit 1), and the
  provenance record is **not** published for an incomplete stdout run.
  For a completed `--output -` run, the record still records the SHA-256
  of the exact emitted byte stream with destination `"-"`.
- **XLSX semantic reproducibility vs actual-byte digest.** XLSX workbooks
  embed internal timestamps, so CLI reproducibility for XLSX is
  **semantic** (sheet name, header, values), not byte-for-byte, and two
  runs may produce different bytes. `output.sha256` always digests the
  exact bytes that were actually written for that run. CSV, TSV and VCF
  are byte-comparable under the same environment and options; VCF
  `##date` is pinned when `SOURCE_DATE_EPOCH` is set, otherwise it uses
  the current date.

The record describes the execution and publication that occurred; it is
not a substitute for the documented category boundaries above and does
not claim absolute reproducibility.
