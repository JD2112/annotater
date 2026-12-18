# CLI command reference

The `annotater` command exposes the shared AnnotateR scientific core as a
noninteractive terminal interface. Results go only to the destination file
(or stdout with `--output -`); all diagnostics, warnings and errors go to
stderr.

## Grammar

```text
annotater --version
annotater --help
annotater annotate [options]
annotater annotate --help
```

`annotater annotate --help` prints the same option list as this reference.
The command is noninteractive: it never prompts, reads stdin, or opens a
browser.

## Core options

Required options (`--query`, `--annotation`, `--engine`, `--output`) must
be given explicitly on every run.

| Option | Default | Behavior |
|---|---|---|
| `--query FILE` | required | Query interval file (BED, VCF, or a custom table). Parsed through the shared core loaders. |
| `--annotation FILE` | required | Annotation interval file (GFF3, GTF, BED, or a custom table exposing canonical `chr`, `start`, `end` columns). |
| `--engine {bedtools,polars-bio}` | **required, no default** | Execution engine. An unavailable engine fails with exit 2; there is **no silent fallback** to the other engine. |
| `--mode {overlap,contains,within,closest}` | `overlap` | Relation mode. See [Choosing an operation](../operations/choosing-an-operation.md). |
| `--join {left,inner}` | `left` | Join direction: keep every query row (`left`) or only matched query rows (`inner`). See [Join behavior](../operations/join-behavior.md). |
| `--feature-type NAME` | `gene` when omitted | Annotation feature type to keep for GFF/GTF annotations. Repeatable. See [Feature filtering](#feature-filtering). |
| `--no-feature-filter` | off | Disable the GFF/GTF feature filter (equivalent to an empty selection: all features participate). Mutually exclusive with `--feature-type`. |
| `--use-strand` | off | Require query and annotation rows to carry the same explicit `+`/`-` strand. Missing or unknown strand is never a wildcard. See [Strand information](../preparing-your-data/strand-information.md). |
| `--min-overlap FLOAT` | omitted (no minimum) | Minimum fraction of the **query** interval covered by one annotation interval, in `[0, 1]`; `0` means no minimum. Valid only with `--mode overlap`; `--min-overlap` with any other mode is a usage error (exit 2). See [Minimum overlap](../operations/min-overlap.md). |
| `--query-coordinates {auto,0-based,1-based}` | `auto` | Coordinate-system declaration for the query parse. |
| `--annotation-coordinates {auto,0-based,1-based}` | `auto` | Coordinate-system declaration for the annotation parse. |
| `--query-chr-col NAME` | none | Custom query chromosome column. Required together with `--query-start-col` when the query is a custom table. |
| `--query-start-col NAME` | none | Custom query start (or single-position) column. |
| `--query-end-col NAME` | none | Custom query end column. Omit for single-position tables; the position becomes a one-base interval (see [Custom query column mapping](#custom-query-column-mapping)). |
| `--query-strand-col NAME` | none | Optional custom query strand column. |
| `--assembly ID` | none (keep names as provided) | Bundled assembly canonical id or alias. Requires `--chr-naming`; mutually exclusive with `--chrom-mapping`. |
| `--chrom-mapping FILE` | none (keep names as provided) | Custom chromosome mapping file in the existing custom-registry format. Requires `--chr-naming`; mutually exclusive with `--assembly`. |
| `--chr-naming {ensembl,ucsc,refseq,genbank,assembly}` | none | Chromosome naming target. Omit to keep identifiers as provided. |
| `--output PATH` or `-` | required | File destination (format inferred from `.csv`, `.tsv`, `.xlsx`, `.vcf`) or `-` for stdout (textual formats only). |
| `--output-format {csv,tsv,vcf}` | required with `--output -` | Text format for stdout. Refused for file destinations (files infer format from the extension). |
| `--filter {all,matched,unmatched}` | `all` | Export row filter applied to the canonical result. Does not change the operation. |
| `--provenance PATH` | none | Write the `annotater-run-record/1` JSON record to `PATH`. File only, never stdout. See [Provenance record](provenance.md). |
| `--force` | off | Allow replacing existing output or provenance destinations. Never overrides alias refusal. |
| `--version` | — | Print the installed package version from distribution metadata (never hardcoded). |
| `--help` | — | Show the root or `annotate` help and exit 0. |

## Operations

All four operations are available on both engines and produce equivalent
canonical results; `--engine` changes execution, not scientific semantics.

| `--mode` | Meaning | Manual |
|---|---|---|
| `overlap` | positive half-open overlap; optional `--min-overlap` fraction | [Overlap](../operations/overlap.md) |
| `contains` | query interval fully contains the annotation interval | [Contains](../operations/contains.md) |
| `within` | query interval is fully contained within the annotation interval | [Within](../operations/within.md) |
| `closest` | nearest annotation(s) by canonical gap distance; all tied-nearest annotations retained | [Closest](../operations/closest.md) |

`--min-overlap` applies only in `overlap` mode. `contains`, `within` and
`closest` do not apply `min_overlap`; passing `--min-overlap` outside
`overlap` is rejected with exit 2 instead of being silently ignored.
`--use-strand` composes with the operation by logical AND.

## Coordinate conventions and declarations

The canonical model is **0-based half-open** intervals; every operation
and export uses canonical coordinates. Source formats with an
authoritative extension are converted from their format specification
(GFF3/GTF/VCF are 1-based; BED is 0-based). For extension-neutral files
and custom tables, an explicit `--query-coordinates`/`--annotation-coordinates`
declaration takes precedence over content sniffing; `auto` keeps the
sniffed semantics and defaults custom tables to 0-based. See
[Coordinate systems](../preparing-your-data/coordinate-systems.md).

The provenance record records both the declared option
(`inputs.*.coordinate_system.declared`) and the system the parser
actually applied (`applied`).

## Custom query column mapping

A custom query table has no canonical column names, so it requires an
explicit mapping:

- `--query-chr-col NAME` and `--query-start-col NAME` are both required
  for a custom query; one without the other is a usage error (exit 2).
- `--query-end-col NAME` supplies the end column. When omitted, each
  start value is a **single position** and becomes a one-base interval:
  under the default/0-based declaration `[start, start + 1)`, under an
  explicit `--query-coordinates 1-based` declaration `[start - 1, start)`.
- `--query-strand-col NAME` is optional; without it the mapped query has
  no strand, and `--use-strand` then matches nothing rather than treating
  the strand as a wildcard.
- A custom query run without mapping flags exits 2 and lists the detected
  columns in the error message.
- Mapping flags on a non-custom query are refused (exit 2) rather than
  ignored. This is a validation-only interface difference from the web
  API; the canonical result is unaffected.
- Custom **annotations** are not column-mapped: a custom annotation table
  must already expose the canonical `chr`, `start`, `end` columns (see
  [Supported file formats](../preparing-your-data/supported-formats.md)).

## Feature filtering

The feature filter applies to GFF3/GTF annotations only and matches the
annotation's `feature` value exactly, case-sensitively.

- Default: `gene` only.
- `--feature-type NAME` (repeatable) selects one or more feature types.
  The documented UI labels `transcript`, `5' UTR` and `3' UTR` expand to
  their documented source-value lists; other names match literally (no
  substring, regular-expression or ontology expansion).
- `--no-feature-filter` disables filtering so all annotation features
  participate. It is mutually exclusive with `--feature-type`.
- If the filter leaves no annotation features, the run fails with exit 2
  and the message `No annotations match the selected feature types`.
- For non-GFF/GTF annotations the filter is not applied; the provenance
  record explains this in `parameters.feature_filter.reason`.

See [Feature filtering](../using/feature-filtering.md) for the accepted
values and examples.

## Chromosome naming and registry selection

Chromosome normalization is opt-in and never guessed.

- Omit both `--assembly` and `--chrom-mapping` to keep chromosome names
  as provided (`--chr-naming` is then not needed).
- `--assembly ID` selects one of the bundled genome assemblies (canonical
  id or alias) and **requires** `--chr-naming` with one of `ensembl`,
  `ucsc`, `refseq`, `genbank` or `assembly`.
- `--chrom-mapping FILE` loads a custom mapping file in the documented
  five-column registry format and **requires** `--chr-naming`. Custom
  mappings are structurally checked, not biologically verified.
- `--assembly` and `--chrom-mapping` are mutually exclusive; naming both
  exits 2. Supplying `--chr-naming` without either source is refused by
  the execution layer (exit 2) because no registry is selected.
- Unknown assembly ids exit 2 with a message naming the requested id and
  the supported assemblies. This is a validation-only difference from the
  web API (different error text/status mapping); the scientific result is
  unaffected.
- Identifiers unknown to the selected registry, or without a verified
  name in the chosen naming, are kept as provided and reported in the
  provenance record. No liftover is performed and no name is guessed.
- VCF `##contig` header declarations are renamed through the same
  registry and naming target.

See
[Chromosome identifiers and genome assemblies](../preparing-your-data/chromosome-identifiers.md)
and [Bundled genome assemblies](../preparing-your-data/bundled-assemblies.md).

## Engine selection and no fallback

`--engine` is mandatory on every run. There is no default engine and no
automatic switch to the other engine:

- `--engine polars-bio` runs the in-process dataframe engine; `polars-bio`
  is part of the base install and needs no external binary.
- `--engine bedtools` runs the Bedtools engine; it requires a `bedtools`
  binary on `PATH` and a writable temporary directory. Its actual
  `bedtools --version` output is recorded in
  `runtime.bedtools.version_output` in the provenance record.
- If the selected engine is unavailable, the CLI exits with status 2 and
  an actionable message naming the backend; the output destination is not
  modified. See [Choosing an annotation engine](../using/engines.md).

## Output formats and export filters

- **File destinations** infer the format from the extension:
  `.csv` (CSV), `.tsv` (TSV), `.xlsx` (Excel workbook, sheet
  `Annotated`) or `.vcf` (annotated VCF). Any other or missing extension
  exits 2 and lists the supported extensions.
- **`--output -`** writes textual results to stdout and requires
  `--output-format {csv,tsv,vcf}`. XLSX is not written to stdout, and
  `--output-format` is refused for file destinations.
- **VCF export** is available only when the query input is VCF; requesting
  it for other query formats exits 2 (the existing VCF-query restriction).
  Original `##` metadata and record fields are carried forward as
  documented in [Downloading and exporting results](../results/export.md).
- **Export filters**: `--filter all` (default) exports every result row
  (including unmatched query rows in a left join); `matched` and
  `unmatched` export only rows with `has_overlap = True` or `False`.
  Filtering changes the exported rows and the provenance statistics
  `exported_rows`, not the canonical result or `result_rows`.
- CSV/TSV/VCF outputs are text bytes; XLSX embeds internal timestamps, so
  XLSX reproducibility is semantic (sheet, header, values) and its exact
  produced bytes are still hashed in the provenance record. VCF
  `##date` uses `SOURCE_DATE_EPOCH` when set (UTC) and otherwise the
  current date; pin it when byte-identical VCF reruns across days matter.

## Streams and exit codes

- **stdout**: result bytes only (with `--output -`). Nothing else is
  written to stdout.
- **stderr**: warnings and error messages only, prefixed `annotater:
  warning:` or `annotater: error:`. Machine-readable output is never
  mixed with diagnostics.
- **Exit codes** (stable across releases):

| Code | Meaning |
|---|---|
| `0` | Success. |
| `2` | Usage or validation errors (argparse usage errors, invalid option combinations, invalid input/parse/coordinate/mapping errors, `AnnotationError` including warning-severity `no_feature_match` from an empty feature-filter result, VCF export restriction, and engine unavailable), with no output published. |
| `1` | Execution or environment/I/O failures: backend execution failures (`AnnotationExecutionError`), unreadable input, unwritable destination, failed publication or failed rollback. |

A failed run leaves existing destinations untouched (see below).

## Overwrite protection and publication safety

- A destination (`--output` file or `--provenance` file) that already
  exists is **refused with exit 2** unless `--force` is passed. There is
  no automatic overwrite of previous results.
- With `--force`, a file destination is replaced atomically via a
  temporary file in the destination directory. With `--provenance` both
  artifacts are fully staged before either is published; see the
  [provenance publication contract](provenance.md#two-file-publication-and-rollback).
- Output and provenance paths that alias an input file (query,
  annotation, or `--chrom-mapping`), alias each other, or alias via
  symlink/hard link are refused with exit 2 **even with `--force`**. Path
  comparison uses resolved real paths and same-file identity. Directories
  are refused as destinations.
- `--provenance -` (stdout) and empty provenance paths are refused with
  exit 2; the provenance record is always a file.
- Temporary staging files are cleaned up on both success and failure.

## Troubleshooting and known limitations

| Symptom / message | Cause and action |
|---|---|
| `the following arguments are required: --engine` | The engine is mandatory. Pass `--engine bedtools` or `--engine polars-bio`. |
| `cannot read query file` / `cannot read annotation file` | Exit 1; check the path and permissions. |
| custom query error listing detected columns | The query is a custom table. Pass `--query-chr-col` and `--query-start-col` (plus optional `--query-end-col` / `--query-strand-col`). |
| `custom query mapping requires both --query-chr-col and --query-start-col` | Both required mapping flags must be present. |
| mapping flag refused on this query | Mapping flags are valid only for a custom query file; remove them for BED/GFF/GTF/VCF input. |
| `--assembly and --chrom-mapping require --chr-naming` | Naming target omitted. Add `--chr-naming` or remove both chromosome-source options to keep names as provided. |
| `no chromosome registry for assembly ...` | Unknown assembly id or alias; use a bundled assembly id/alias or `--chrom-mapping`. |
| `No annotations match the selected feature types` | Exit 2 (warning-severity core error). Adjust `--feature-type`/`--no-feature-filter`. |
| `... already exists; pass --force to overwrite it` | Destination exists. Choose a new path or pass `--force`; aliases of inputs are refused even with `--force`. |
| `--output - requires --output-format` | Stdout needs an explicit textual format (`csv`, `tsv`, or `vcf`); XLSX is file-only. |
| `--min-overlap is only valid with --mode overlap` | Remove `--min-overlap` or use `--mode overlap`. |
| `VCF export is only available when the query input is a VCF file` | Use CSV/TSV/XLSX, or supply a VCF query. |
| `No shared chromosome identifiers remain ...` | Warning on stderr (the run still succeeds); check chromosome naming/assembly selection. |
| no output or record written after a failure | Publication happens only after parsing/execution/serialization succeeds; existing destinations are restored on failed publication when rollback succeeds. |

Known limitations:

- No batch mode, no stdin input, no gzip-compressed input, no
  input-format override, no interactive prompts, no gene-list output, and
  no annotation-side custom column mapping.
- The CLI has no default engine; the web application defaults to
  Bedtools. A pipeline must state `--engine`, and an unavailable engine
  never falls back.
- `--output -` writes text through the process stdout stream. A stdout
  whose encoding cannot represent the output characters (for example a
  non-UTF-8 locale with non-ASCII metadata) fails with exit 1; use a
  UTF-8 locale or write to a file. When `--provenance` is also requested,
  the exact emitted bytes are hashed and recorded; bytes already written
  to stdout cannot be retracted.
- Publication is honest about filesystem crashes: separate renames are
  not one filesystem transaction. See the residual crash windows and
  single-writer assumption in the
  [provenance publication contract](provenance.md#two-file-publication-and-rollback).
- Validation-only differences from the web API (custom-mapping flags on a
  non-custom query; unknown `--assembly` error type/text) are documented
  above; they do not change canonical results.
- XLSX byte equality is not claimed across runs because the workbook
  embeds timestamps; semantic content parity is claimed. VCF `##date`
  varies by day unless `SOURCE_DATE_EPOCH` is set.
