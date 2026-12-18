# ADR 0003 — CLI command contract, output safety and reproducibility record (Level 2)

- **Status:** Approved with maintainer corrections (2026-12-18 — AnnotateR M3.3 design freeze)
- **Baseline:** `main` @ `aea1928b2d85016d009de85791d3a5996ea20742`
- **Context:** M3.3 CLI design; this record freezes the normative contract for M3.3d/M3.3e
- **Related:** ADR 0001 (packaging), ADR 0002 (shared internal I/O)

## Scope ceiling

Level 2: a first-class terminal interface to the existing scientific
execution layer. Four existing operations (`overlap`, `contains`,
`within`, `closest`), both engines, coordinate declarations, chromosome
normalization (bundled assemblies and custom mappings), custom query
column mapping, strand and `min_overlap`, CSV/TSV/XLSX/VCF export,
reproducible provenance. **Excluded:** new algorithms, native batch
processing, gene-list output (presentation payload), stdin input,
gzip input, input-format override, interactive prompts, any new public
Python API.

## Command grammar

```text
annotater --version
annotater annotate [options]
```

One subcommand. All examples below are normative for M3.3d acceptance, with one exception: `--provenance` is implemented and accepted in M3.3e. M3.3d publishes the output file only; the two-file publication and rollback contract below applies from M3.3e.

```text
annotater annotate \
  --query regions.bed \
  --annotation genes.gff3 \
  --engine polars-bio \
  --mode overlap --join left \
  --feature-type gene \
  --output results.tsv
```

| Argument | Contract |
|---|---|
| `--query FILE`, `--annotation FILE` | Required. Parsed through the shared core loaders (ADR 0002) with existing precedence: authoritative extension → format specification; extension-neutral content → explicit declaration wins; Auto-detect keeps sniffed semantics. |
| `--engine {bedtools,polars-bio}` | **Required. No default, no fallback.** A pipeline must state the engine it runs on. Unavailable engine → exit 2 with the actionable message from the existing `unavailable_message` (never a silent switch). |
| `--mode {overlap,contains,within,closest}` | Default `overlap`. |
| `--join {left,inner}` | Default `left`. |
| `--feature-type NAME` (repeatable) | Default `gene` — mirrors the server default, not the core's empty tuple. |
| `--no-feature-filter` | Explicitly disables the feature filter (sends `()`). Mutually exclusive with `--feature-type`. |
| `--use-strand` | Flag; default off. |
| `--min-overlap FLOAT` | Overlap mode only; `0` means no minimum (mirrors the server's `0.0 → None`). Ignored-but-declared outside overlap mode is a usage error (exit 2), not a silent no-op. |
| `--query-coordinates {auto,0-based,1-based}` | Declaration for the query parse. Default `auto`. |
| `--annotation-coordinates {auto,0-based,1-based}` | Declaration for the annotation parse. Default `auto`. |
| `--query-chr-col NAME`, `--query-start-col NAME`, `--query-end-col NAME`, `--query-strand-col NAME` | Custom query mapping, mirroring the server's `ColumnMappingRequest` exactly. Missing `--query-end-col` means single positions → one-base intervals (the documented end-from-start rule). A custom query without the mapping flags → exit 2 with the detected column names listed. No mapping-file format (new surface + new dependency). No annotation-side mapping (the API does not offer it; adding it would be new functionality). |
| `--assembly ID` | Bundled assembly (canonical id or alias). **Mutually exclusive with `--chrom-mapping`.** Naming either **requires** `--chr-naming` (refusal, exit 2 — the silently-ignored server behavior is deliberately not inherited; this is validation-only divergence, results are identical). |
| `--chrom-mapping FILE` | Custom chromosome mapping in the existing custom-registry format, loaded through the existing loader. XOR with `--assembly`; requires `--chr-naming`. |
| `--chr-naming {ensembl,ucsc,refseq,genbank,assembly}` | Naming target; omit to keep names as provided. |
| `--output PATH` or `-` | Required. File: format inferred from extension `.csv` `.tsv` `.xlsx` `.vcf`; unknown/missing extension → exit 2 listing supported extensions. `-` = stdout, textual formats only, and then `--output-format` is **required**. |
| `--output-format {csv,tsv,vcf}` | Required when `--output -`; refused for file destinations in v1 (extension inference only). |
| `--filter {all,matched,unmatched}` | Export row filter. Default `all`. |
| `--provenance PATH` | Optional reproducibility record (below). File only — never stdout. |
| `--force` | Explicit overwrite of existing destinations (below). |
| `--version` | Package version from installed metadata (never hardcoded). |

Preserved restrictions: VCF export is offered only for VCF queries
(enforced as in the server); `--mode` outside the four operations is a
usage error; both engines stay contractually equivalent (no performance
or biology claims differ).

## Output safety (data-protecting defaults)

| Situation | Behavior |
|---|---|
| Destination does not exist | Write normally (atomic temp-then-rename). |
| Destination exists (no `--force`) | **Refuse, exit 2.** No automatic overwrite of scientific results. |
| Destination exists with `--force` | Atomic overwrite in single-file mode (temp file, then rename); in two-file mode the destination is briefly moved aside — see the crash states below. |
| Execution fails before publication | No output or provenance file is created or modified; previous destinations untouched. |
| Publication failure at any step after the backup is taken (`--force` in effect) | The previous destination is restored from its pre-publish backup; the crash window below is the documented exception. |
| Output/provenance path aliases an input or the other destination (including symlink aliases, compared on resolved real paths) | **Refuse, exit 2 — even with `--force`.** |

### Two-file publication semantics (honest, non-transactional)

Both the output bytes and the provenance bytes are **fully prepared
before either is published**, each as a temporary file in its own
destination directory (same filesystem, so the final rename is atomic).

Publication order: output first, then provenance. Under `--force` the
existing destination is renamed to a temporary backup beside it *before*
the new output is published. Any publication failure after the backup step — whether the rename
publishing the new output itself fails, or the provenance publication
fails after the output was published — triggers a **best-effort
rollback**: the backup is restored (renamed back), so the previous output
survives, and the CLI exits 1 with a precise message. On success the backup is deleted.
Without `--force` there was no previous destination, so rollback simply
removes the freshly published output.

What is explicitly **not** promised: no filesystem transaction spans
the publication steps (backup rename, output rename, provenance rename,
backup deletion). A crash can therefore leave: the new output published
without the provenance record; the destination briefly absent with the
backup beside it (a crash between the backup and the output publish); or
an orphaned backup file after a successful publication (a crash before
cleanup). In every crash case the backup file survives on disk next to
the destination, so the previous output can be recovered by hand. The
window is minimal and documented rather than hidden. Separate renames
are not an atomic transaction and this contract does not claim they
are; an implementation MAY keep the destination present throughout by
taking the backup as a hard link (`os.link`) instead of a rename-aside —
that is an M3.3e implementation option to evaluate, not a promise of
this contract.

### stdout semantics

Bytes already written to stdout cannot be retracted; a broken pipe
terminates with the appropriate signal/exit, and the run is a failure: the provenance record is not published for an incomplete publication. The provenance record for a
stdout run still records the SHA-256 of the exact byte stream emitted,
with `"path": "-"` as the sentinel. `--provenance` is never written to
stdout.

### Residual limitations (documented, not hidden)

- The existence check and the publish rename are not one atomic
  operation; concurrent writers to the same destination are outside the
  contract (single-writer assumption, standard for pipeline workloads).
- XLSX export carries internal timestamps; CLI parity for XLSX is
  **semantic** (sheet name, header, values), never byte-level. CSV/TSV/VCF
  are byte-equal, with the VCF `##date` pinned in tests via
  `SOURCE_DATE_EPOCH` / the existing date-stamp mechanism.

## Streams, logging, exit codes

- Results: destination file or stdout only. All diagnostics — progress,
  logging, warnings — go to **stderr only**. Machine-readable output is
  never mixed with human diagnostics.
- Exit codes: `0` success · `2` usage, validation, and `AnnotationError`
  (including warning-severity `no_feature_match`, mirroring the server's
  HTTP 400) and **engine-unavailable** (actionable message) · `1`
  `AnnotationExecutionError`, backend failures, and environment/I/O
  failures (unreadable input, unwritable destination, failed publication
  or failed rollback), each with an actionable message. Stable across
  releases; noninteractive by default (Snakemake/Nextflow-safe).

## Scientific parity contract (three distinct properties)

1. **Interface parity, same engine:** CLI vs Web API vs core produce the
   **identical canonical result frame — including row order and dtypes**,
   identical provenance semantics, and byte-identical CSV/TSV/VCF export.
2. **Cross-engine equivalence:** the existing engine parity contract
   (SPEC, `docs/engine-contract.md`, `tests/parity/`). No artificial
   result ordering is introduced for testing convenience.
3. **Run-to-run reproducibility:** same inputs + options + engine +
   environment → same output; verified empirically per engine in the
   harness; no production-code cost.

Presentation-only (explicitly outside parity): JSON previews and
pagination, UI captions, `elapsed_seconds`, Content-Disposition
filenames, stderr wording, chart payloads, gene-list.

## Testing strategy (approved)

One parametrized interface-parity harness (e.g.
`tests/interface_parity/`), the shared core as reference, one adapter
per interface (core in-process; API via TestClient; CLI in-process plus
one installed-console-script subprocess smoke). Case matrix:
bed/gff/gtf/vcf/custom-with-mapping × modes × joins × strand ×
min_overlap (incl. 0) × chromosome source (none/assembly/custom) ×
export filter. Error parity by class: HTTP 400 ↔ exit 2; HTTP 5xx ↔
exit 1. Engine absent → explicit skip with reason. Interface-specific
thin suites: argparse, exit codes, atomic writes, alias refusal,
rollback (the rollback suite lands with M3.3e).

## Reproducibility record (`--provenance run.json`)

A versioned JSON record plus a **versioned JSON Schema**
(`annotater-run-record/1`, draft 2020-12; the schema file ships with the
package and the record validates against it in tests). Requirements:

- **Actual versions, never hardcoded:** AnnotateR version from installed
  package metadata (`importlib.metadata`); when running from an
  uninstalled source checkout, the record carries an explicit
  `source-uninstalled` marker — never a fabricated number. Actual engine
  package version; `bedtools --version` output when that engine runs.
- **Requested vs applied, both recorded:** declared coordinate systems
  per side AND the parser's applied `source_coordinate_system`; requested
  scientific parameters AND their effective values (e.g.
  `--min-overlap 0` → effective `null`; feature filter requested vs
  actually applied — GFF/GTF only).
- **Digests of data actually consumed and emitted:** SHA-256 of the input
  bytes parsed; SHA-256 of the serialized output bytes (with the stdout
  sentinel rule above); identity of the chromosome registry used —
  bundled assembly id + registry name + digest of the bundled registry
  bytes, or custom mapping file digest + row count.
- **Full observability:** chromosome normalization reports (renames,
  unknown, collapses), feature filter report, statistics
  (`matched_query_count`, row counts, elapsed), warning codes.
- **No fabrication:** any value genuinely unavailable from the current
  execution is recorded as `null` (with a reason field where useful).
  The record describes the run that happened, never a run that could
  have happened.

The record is pure serialization over what the execution layer and the
shared loaders already produce (ADR 0002); acquisition logic (hashing,
version introspection) lives in the CLI layer and is small, tested, and
free of scientific behavior.

## Implementation milestones (approved order; each its own PR, TDD, adversarial review)

- **M3.3a — Design freeze (this record):** PLAN.md active task, ADRs,
  CONTEXT.md, contract freeze. Planning-only; no code.
- **M3.3b — Packaging foundation:** dependency split per ADR 0001, Docker/
  export-scripts/lock acceptance checks, packaging contract CI job,
  sdist configuration. **No console entry point in this increment.**
- **M3.3c — Shared internal I/O:** module per ADR 0002 + mechanical
  `api_server` refactor; API parity verified before any CLI exists.
- **M3.3d — CLI implementation:** `streamlit_app/cli.py`, console entry
  point, full grammar above, exit codes, streams; single-file output
  safety only (`--provenance` excluded); parity harness CLI adapter.
- **M3.3e — Reproducibility record:** `--provenance` + JSON Schema +
  version/digest acquisition logic + validation tests, plus the two-file
  publication/backup/rollback contract with its tests.
- **M3.3f — Integration and release readiness:** full parity matrix,
  installed-wheel verification on the primary platforms, public CLI
  documentation, PyPI name verification only, sdist/wheel inspection.
  **No automatic publication.** Final release identity (GitHub/PyPI/
  GHCR/Zenodo) is a separate maintainer decision.

Acceptance criteria for each milestone are the binding tables of this
ADR plus ADR 0001/0002 verification hooks; an increment is done when
its criteria hold under independent adversarial review.
