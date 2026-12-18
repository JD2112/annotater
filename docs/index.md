# AnnotateR

**AnnotateR** is a free web application and command-line tool that maps
genomic coordinates to gene features. Upload your genomic coordinates in
the browser or annotate files with the `annotater` CLI against gene
annotation files, gaining insights into genomic regions of interest.

- **File formats:** BED · GFF3 · GTF · VCF · CSV/TSV (custom tables)
- **Relation modes:** overlap, contains, within, closest —
  with optional minimum query-overlap fraction and strand-aware
  matching
- **Backends:** Bedtools (command-line) and Polars-Bio (dataframe),
  interchangeable and producing the same canonical result
- **Runs locally or as a deployed service** — uploaded files are
  processed by the running AnnotateR server; temporary parsing files are
  deleted immediately after parsing, and parsed data and results remain
  only in application memory for the active session
  ([data handling](limitations.md#data-handling))

## Where to start

- **New here?** Read [What is AnnotateR?](getting-started/what-is-annotater.md)
  and then the [Quick start](getting-started/quick-start.md).
- **Prefer the terminal or a pipeline?** Use the
  [command-line interface](cli/overview.md): explicit engine selection,
  script-friendly output, and an optional [provenance record](cli/provenance.md).
  The [verified compatibility matrix](cli/compatibility.md) lists the
  platforms and Python versions with executed installed-wheel evidence.
- **Running it locally?** Developers should follow
  [QUICKSTART.md](https://github.com/pyrevo/annotater/blob/main/QUICKSTART.md)
  in the repository.

## The three topics users land on most

| You want to… | Go to |
|---|---|
| Know which files you can upload | [Supported file formats](preparing-your-data/supported-formats.md) |
| Pick the right annotation operation | [Choosing an operation](operations/choosing-an-operation.md) |
| Read the result table | [Understanding the results page](results/results-page.md) |

## Example

The repository ships tiny example files you can use to try the app:

- [`data/examples/example_coordinates.bed`](https://github.com/pyrevo/annotater/blob/main/data/examples/example_coordinates.bed)
  (query regions) and
  [`data/examples/example_annotations.gff3`](https://github.com/pyrevo/annotater/blob/main/data/examples/example_annotations.gff3)
  (gene/exon annotations).

See the [Examples](examples/bed-vs-gff3.md) section for five complete,
deterministic walkthroughs.

## Documentation

This site is the user manual for the upcoming AnnotateR v0.1.0 release
(currently in beta testing; the latest formally published pre-release
image is `0.1.0-rc3`, and these pages describe the current `main`, which
may be ahead of it). The `0.1.0-rc4` software version is the React/FastAPI
generation; the legacy Streamlit generation remains runnable from source,
and the published `0.1.0-rc1`–`0.1.0-rc3` images use it. The RC4 container
image is published on GHCR as `ghcr.io/pyrevo/annotater:0.1.0-rc4` (also
`ghcr.io/pyrevo/annotater:sha-dac7f77`; source commit
`dac7f77d4ec83e1c76ee3ef1c63ba7e5e25f6dac`, digest
`sha256:29de5267db07d4bc39419e9e4c475667b9d82cd12040a342f1798a86d555c6cc`),
but its `v0.1.0-rc4` Git tag, GitHub Release, Zenodo DOI, and SciLifeLab
Serve deployment do not exist yet. `0.1.0-rc3` remains the latest
formally published pre-release.
Technical and developer material (architecture, engine contract,
benchmark, deployment) lives in the
[Technical Reference](technical/scientific-contract.md) section and in
the [repository](https://github.com/pyrevo/annotater). The command-line
interface is documented in the [CLI overview](cli/overview.md),
[command reference](cli/command-reference.md),
[provenance record](cli/provenance.md) and
[verified compatibility matrix](cli/compatibility.md). No AnnotateR
package is published on PyPI, and the name `annotater` there is currently
occupied by an unrelated project, so `pip install annotater` would not
install AnnotateR; install the local wheel until a release-identity
decision establishes the distribution name.

## Citing AnnotateR

If AnnotateR supports your work, please cite it. The project is archived
on Zenodo; the Concept DOI always resolves to the latest published
release:

> Das, J., & Volpe, M. (2026). AnnotateR [Computer software]. Zenodo.
> <https://doi.org/10.5281/zenodo.23415801>

To cite the current release candidate specifically, use the version DOI
`10.5281/zenodo.23415802`
(<https://doi.org/10.5281/zenodo.23415802>). The in-app **Cite
AnnotateR** button copies the Concept DOI form. The built-in citation
continues to identify RC3 until a version DOI is assigned to RC4; the
Concept DOI is unaffected. Machine-readable metadata is maintained in
[`CITATION.cff`](https://github.com/pyrevo/annotater/blob/main/CITATION.cff).
