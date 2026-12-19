# Limitations

An honest list of what AnnotateR does not do in v0.1.1, the current stable
release line (the latest published pre-release image is `0.1.0-rc3`, and
these pages describe the current `main`). If a workflow needs any of
these, plan around them.

## Scope and data

- **Two files per run** — one query, one annotation. No batch mode, no
  stored analyses, no account, no history.
- **No intentional persistence** — parsed data and results exist only in
  application memory for the active session; download what you need
  ([Data handling](#data-handling)).
- **File size limit: 500 MB per file by default** in the current
  React/FastAPI application. The limit is the API's own `MAX_FILE_SIZE_MB`
  setting, which the server publishes in `GET /api/meta` and the uploader
  enforces (a larger file is rejected, never truncated); an operator can
  change it with `MAX_FILE_SIZE_MB`
  ([Uploading files](using/uploading-files.md#file-limits),
  [Deployment](deployment.md#environment-configuration)). The older
  Streamlit generation has its own, separate limit of 200 MB (Streamlit's
  `server.maxUploadSize`), which does not apply to the current application.
  SciLifeLab Serve documents a **100 MB upload limit** for both Streamlit
  and other/custom app types, but does not state whether it is per file or
  per request. Setting `MAX_FILE_SIZE_MB=100` is a recommended validation
  setting, not a verified Serve requirement; a platform or proxy rejection
  may occur before AnnotateR's own error can be shown.
- **In-memory, single-session processing** — there is no job queue;
  very large runs are bounded by the deployment's resources and any
  deployment timeout. In the [AnnotateR benchmark](benchmark.md),
  Polars-Bio was faster for pair-producing operations (`overlap`,
  `contains`, `within`) on the measured workloads; `closest` uses the
  shared canonical implementation and has similar runtime across
  backends, and it is the most expensive operation at large scale.

## Data handling

- Uploaded files are processed by the running AnnotateR server.
- A temporary on-disk copy of each upload may be created for parsing. It
  is deleted immediately after parsing, whether parsing succeeds or
  fails.
- Parsed data and results remain only in application memory for the
  active session. AnnotateR does not intentionally persist uploaded files
  or results after that lifecycle.
- Local Docker execution processes uploads in the AnnotateR container
  running on your own machine; SciLifeLab Serve is not involved.
- This page makes no statement about the infrastructure that hosts a
  deployment (for example its logs, caches, proxies or node storage);
  consult the operator of the deployment you use.

## Format and semantics

- **VCF is query-only** — you cannot annotate against a VCF in v0.1.1.
- **Feature filtering applies to GFF/GTF only**, matches the feature
  type string exactly, and defaults to `gene` only
  ([Feature filtering](using/feature-filtering.md)).
- **Chromosome normalization needs an explicit genome assembly.**
  Identifiers are resolved inside the selected assembly's registry; the
  bundled registries cover 64 assemblies, other assemblies need a
  [custom chromosome mapping](preparing-your-data/chromosome-identifiers.md#custom-chromosome-mapping),
  which AnnotateR checks for structure but cannot verify biologically.
  Not every sequence has a name in every naming system: identifiers that
  are unknown to the assembly, or have no verified name in the chosen
  naming, are kept as provided and reported. No liftover is performed
  and no names are guessed
  ([Chromosome identifiers and genome assemblies](preparing-your-data/chromosome-identifiers.md)).
- **Custom chromosome mappings are limited to 500,000 rows and 64 MiB**
  and are held in memory per session.
- **GFF3 and GTF are annotation-only inputs.** The query uploader does
  not accept them ([Supported file formats](preparing-your-data/supported-formats.md)).
- **Strand is an equality filter only** — no strand flip, no
  reverse-complement, no sense/antisense beyond `+`/`-`
  ([Strand information](preparing-your-data/strand-information.md)).
- **No feature "selection"** — every qualifying annotation produces a
  row. There is no "best gene" logic, no merging of duplicates, no
  deduplication: input rows are preserved, never collapsed.
- **No operation chaining** — one interval operation per run; combine
  steps in your downstream pipeline.
- **Closest has no distance limit** — every query gets its nearest
  same-chromosome annotation(s), however far, unless left-join
  unmatched rows are all you get (e.g. strand mismatch).
- **v0.1.0 parser defects (corrected in v0.1.1):** two affected input
  classes existed in v0.1.0. GFF3/GTF annotations whose attribute strings
  contain a non-extracted key ending with an extracted key name (for
  example `previous_gene_id` before or without `gene_id`, or `protein_ID`
  before or without `ID`) could yield wrong extracted identifiers;
  coordinates and interval relations were unaffected. VCF query records
  with an explicitly provided malformed or duplicate `INFO/END` could
  have a wrong derived query span (coordinates): malformed values were
  truncated or first-wins, or fell back to `REF`, and those records now
  fail explicitly with a physical-line error. Valid inputs are
  unaffected, and results generated by v0.1.0 are not generally invalid.

## Environments

- **Bedtools requires a system binary** on PATH with a writable
  `TMPDIR`; if missing, the run fails loudly and Polars-Bio is the
  alternative ([Deployment](deployment.md),
  [Troubleshooting → engine unavailable](troubleshooting.md#engine-unavailable)).
- **Excel export requires openpyxl** in the app environment.
- **Windows is not supported** natively (`pysam`, a `pybedtools`
  dependency, has no Windows wheels), and Windows Docker execution has not
  been verified.

## Version

- This manual documents **AnnotateR v0.1.1**, the current stable release
  line (the latest published pre-release image is `0.1.0-rc3`, and `main`
  may be ahead of it), latest-only. The application remains on the 0.x
  version series: the *canonical result schema and the scientific
  semantics* are stable by contract
  ([Technical Reference](technical/scientific-contract.md)), but UI
  labels, page structure, and convenience features may change in later
  versions without migration guides. The `v0.1.1` release is published
  from the frozen release commit
  `6c51989ae0adb21168457105eee7dc13998184c5` (merge PR #118) as a
  multi-architecture (`linux/amd64` and `linux/arm64`) container image
  with tags `ghcr.io/pyrevo/annotater:0.1.1` and
  `ghcr.io/pyrevo/annotater:sha-6c51989` (manifest digest
  `sha256:7f84fafc5c121a4399d62532373f46359b30d811541f8c19d4f3772a51ab3cdc`),
  git tag `v0.1.1`, a non-prerelease
  [GitHub Release](https://github.com/pyrevo/annotater/releases/tag/v0.1.1)
  and Zenodo archival in the existing concept (version DOI
  `10.5281/zenodo.25419686`); the full verified record is in
  [release-plan-0.1.1.md](https://github.com/pyrevo/annotater/blob/main/docs/release-plan-0.1.1.md). The previous stable `v0.1.0` release was published
  from the frozen release commit
  `5ec39ef864998119ef569faaaec673ceff8a1a51` as a multi-architecture
  (`linux/amd64` and `linux/arm64`) container image with tags
  `ghcr.io/pyrevo/annotater:0.1.0` and
  `ghcr.io/pyrevo/annotater:sha-5ec39ef` (manifest digest
  `sha256:c8664c54260f3166f1dce4bf63f4f4407f8a9c1bb2bdafd985e8059c23aa5702`),
  git tag `v0.1.0`, non-prerelease
  [GitHub Release](https://github.com/pyrevo/annotater/releases/tag/v0.1.0)
  and Zenodo archival in the existing concept (version DOI
  `10.5281/zenodo.25406141`). No PyPI package is
  published (the name `annotater` on PyPI is an unrelated project; PyPI
  publication is not authorized), and no `v0.1.1` service is deployed to
  SciLifeLab Serve — the hosted beta runs the legacy Streamlit generation.