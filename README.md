# AnnotateR

[![License: BSD-3-Clause](https://img.shields.io/badge/License-BSD--3--Clause-blue.svg)](https://opensource.org/license/bsd-3-clause)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![Tests](https://github.com/pyrevo/annotater/actions/workflows/python-tests.yml/badge.svg)](https://github.com/pyrevo/annotater/actions/workflows/python-tests.yml)
[![Release: v0.1.1](https://img.shields.io/badge/release-v0.1.1-blue.svg)](https://github.com/pyrevo/annotater/releases/tag/v0.1.1)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25419686.svg)](https://doi.org/10.5281/zenodo.25419686)

**Genomic coordinate annotation and high-throughput interval overlap engine.**

AnnotateR is a web application and a command-line tool for reproducible
annotation of genomic intervals. It maps a set of query coordinates (BED,
VCF, or custom CSV/TSV tables) against a gene or feature annotation set
(GFF3, GTF, BED, or custom CSV/TSV tables) and produces a canonical result
table that can be exported as CSV, TSV, Excel, or (for VCF queries)
annotated VCF. Interval arithmetic runs on Bedtools or Polars-Bio; the two
are interchangeable execution backends under AnnotateR's canonical
semantics. The `annotater` CLI runs the same scientific core
noninteractively ([CLI manual](docs/cli/overview.md)).

![Animated walkthrough of AnnotateR v0.1.0: uploading the bundled example BED and GFF3 files, running the default Overlap annotation, and viewing the result table, summary charts, gene list, and download buttons](docs/assets/screenshots/demo.gif)

## Get started

AnnotateR v0.1.1 is the current stable release. It can be used in four
ways: the hosted SciLifeLab Serve deployment (a project-restricted
pre-release beta running the Streamlit-generation `0.1.0-rc2` image), a
local Docker container on your own machine (the published v0.1.1
multi-arch image or a local build), the `annotater` command-line interface
(no PyPI package; install the GitHub Release wheel or build from the
repository), or from source for development. The two primary routes are
the published Web UI image and the CLI wheel. The user manual is published
at <https://pyrevo.github.io/annotater/>.

### Web UI: run the published Docker image

The published `ghcr.io/pyrevo/annotater:0.1.1` image serves the React web
interface and the FastAPI backend on port 8000. It is a Web UI/API image:
it does not ship the `annotater` CLI (use the Python wheel below for the
command line).

```bash
docker pull ghcr.io/pyrevo/annotater:0.1.1
docker run --rm -p 8000:8000 ghcr.io/pyrevo/annotater:0.1.1
# -> http://localhost:8000
#    health: http://localhost:8000/health
```

Open <http://localhost:8000>, upload a query file and an annotation file,
choose an operation and options, run the annotation, and export the
result. The image is one multi-architecture manifest (`linux/amd64` and
`linux/arm64`), published from the frozen release commit
`6c51989ae0adb21168457105eee7dc13998184c5` (git tag `v0.1.1`) with tags
`ghcr.io/pyrevo/annotater:0.1.1` and
`ghcr.io/pyrevo/annotater:sha-6c51989` (manifest digest
`sha256:7f84fafc5c121a4399d62532373f46359b30d811541f8c19d4f3772a51ab3cdc`);
there is no floating `latest` tag, so always use an explicit tag. No
v0.1.1 image has been deployed to SciLifeLab Serve; the hosted Serve beta
runs the legacy Streamlit generation (`0.1.0-rc2`). Deployment details are
in [docs/deployment.md](docs/deployment.md).

The [quick start](docs/getting-started/quick-start.md) walks through the
bundled example files. The upload and results screens look like this:

![The AnnotateR v0.1.0 Upload section with example_coordinates.bed as the query and example_annotations.gff3 as the annotation loaded and previewed, with the default Overlap operation and left join ready to run](docs/assets/screenshots/upload.png)

![The AnnotateR v0.1.0 Results view after the example run: provenance badge, four summary metrics, and the result table with three matched and three unmatched query regions](docs/assets/screenshots/results.png)

### CLI: install the GitHub Release wheel in a Python 3.12 virtual environment

The wheel installs the `annotater` command and the shared scientific
core; the web application stack is the separate `annotater[app]` extra.
Python 3.12 is the only verified runtime.

```bash
python3.12 -m venv .venv-cli
source .venv-cli/bin/activate
python -m pip install https://github.com/pyrevo/annotater/releases/download/v0.1.1/annotater-0.1.1-py3-none-any.whl
annotater --version
```

> **Do not run `pip install annotater`.** No AnnotateR package is
> published on PyPI, and PyPI publication is not authorized. The name
> `annotater` on PyPI is currently an unrelated project, so
> `pip install annotater`, `pipx install annotater` and
> `uv tool install annotater` would **not** install AnnotateR. Install the
> GitHub Release wheel or a wheel built from the repository.

Building the wheel from source (`uv build`) and `pipx` / `uv tool`
installation of a local wheel are documented in the
[CLI overview](docs/cli/overview.md#installation).

The `bedtools` engine requires a `bedtools` binary on `PATH`; the
`polars-bio` engine needs no external binary. Windows is not supported
natively, and Windows Docker execution has not been verified (see the
[CLI manual](docs/cli/overview.md) and the
[verified compatibility matrix](docs/cli/compatibility.md)).

## Overview

AnnotateR takes two files: a query file of genomic coordinates and an
annotation file of genomic features. For each query it reports the
annotation features that satisfy the selected relation mode
(overlap, contains, within, or closest), with optional explicit
strand-aware matching and a minimum query-overlap fraction (overlap
mode only). Results are computed and exported in a
single canonical coordinate model (0-based half-open intervals), so
output is independent of the source format's coordinate convention.

The execution backend is a runtime choice, not a scientific one: for the
supported operations, Bedtools and Polars-Bio produce equivalent
canonical results for the same input and options, and this parity is
enforced by the test suite rather than assumed.

## Features

- Five input formats: BED, GFF3 and GTF (annotation-only in v0.1.1),
  VCF (query-only in v0.1.1), and custom CSV/TSV tables (a custom query
  table uses explicit column mapping).
- Four relation modes: overlap, contains, within, closest; optional
  modifiers: minimum query-overlap fraction (overlap mode only),
  same-strand matching, and left/inner join behavior.
- Assembly-aware chromosome naming: choose a genome assembly and a naming
  system (UCSC, Assembly, Ensembl, NCBI RefSeq or GenBank), and each
  chromosome identifier is looked up in that assembly's registry and
  renamed only to a verified name of the same sequence. 64 genome
  assemblies of 46 species are bundled offline with pinned, checked
  registries; identifiers that are unknown to the assembly, or that have
  no verified name in the chosen naming, are kept and reported, never
  guessed. For other assemblies, upload a custom chromosome mapping
  (structurally checked, not biologically verified). Only chromosome
  names change, never coordinates, and VCF `##contig` headers follow the
  same renaming.
- A single canonical coordinate model: 1-based formats (GFF3, GTF, VCF)
  are converted at parse time; every operation and export uses
  0-based half-open intervals.
- Interchangeable backends: Bedtools and Polars-Bio produce equivalent
  canonical results on the supported operations (parity is test-enforced).
- CSV, TSV, and Excel export of results; annotated VCF export for VCF
  queries (original record fields and `##` header lines are carried
  forward; `ANNOT_*` INFO fields are added).
- React web interface served by a FastAPI backend, containerized with
  Docker for local use and deployment. The `0.1.1` and `0.1.0` releases
  and the `0.1.0-rc4` candidate image use this generation; the
  `0.1.0-rc1`–`0.1.0-rc3` images use the legacy Streamlit generation.
- **Command-line interface (`annotater`)**: the same scientific core and
  canonical semantics without a browser, with an explicit engine
  (`--engine`, no default, no fallback), output safety defaults, CSV/TSV/XLSX/VCF
  exports and an optional versioned JSON reproducibility record
  (`--provenance`). See the [CLI overview](docs/cli/overview.md),
  [command reference](docs/cli/command-reference.md),
  [provenance record](docs/cli/provenance.md) and
  [verified compatibility matrix](docs/cli/compatibility.md). No
  AnnotateR package is published on PyPI, and PyPI publication is not
  authorized: the name `annotater` there is currently an unrelated project,
  so `pip install annotater` would not install AnnotateR. Install from the
  repository or the wheel/sdist release artifacts attached to the GitHub
  Release.

## Relation modes and modifiers

All relation modes are supported by both backends; the backend is an
execution choice and does not change the semantics:

| Relation mode | Canonical semantics |
|---|---|
| Overlap | positive half-open overlap |
| Contains | query contains annotation |
| Within | query within annotation |
| Closest | canonical gap distance; all tied-nearest annotations returned |

Modifiers are orthogonal options, not additional relation modes:
`min_overlap` (the minimum query-overlap fraction, overlap mode only),
strand-aware matching (every relation mode; it filters to the same
explicit strand, and a missing strand is never treated as a wildcard), and
left/inner join behavior (result visibility only).
The normative definition of each mode is in
[docs/engine-contract.md](docs/engine-contract.md).

## CLI and provenance example

Run this from the repository root, where the bundled example files live
in `data/examples/` (from elsewhere, download them from the
[v0.1.1 tag](https://github.com/pyrevo/annotater/tree/v0.1.1/data/examples)).
It uses the Bedtools engine and writes both the TSV result (`result.tsv`)
and a versioned JSON reproducibility record (`run.json`):

```bash
annotater annotate \
  --query data/examples/example_coordinates.bed \
  --annotation data/examples/example_annotations.gff3 \
  --engine bedtools \
  --output result.tsv \
  --provenance run.json
```

With the bundled example files and default options, `result.tsv` has six
rows: `region1`, `region3` and `regionX` match a gene, while `region2`,
`region4` and `regionY` are kept as unmatched rows by the default left
join. `run.json` is the `annotater-run-record/1` JSON record of the run —
package and engine versions, effective parameters, SHA-256 digests of the
inputs and output, and statistics. If you do not have the `bedtools`
binary on `PATH`, change `--engine bedtools` to `--engine polars-bio`; both
engines produce equivalent canonical results. See the
[CLI overview](docs/cli/overview.md) and
[provenance record](docs/cli/provenance.md) for details.

## Verified compatibility

AnnotateR's support policy is **verified support only**: a platform is
listed as supported only after an installed wheel has been built and
executed there with the real engines. Python 3.12 is the only verified
runtime; the package metadata allows `>=3.12,<3.15`, but Python 3.13 and
3.14 are not verified.

| Configuration | Engines verified | Status |
|---|---|---|
| Linux x86_64, Python 3.12 | Bedtools, Polars-Bio | **Verified** (installed wheel, both engines) |
| macOS arm64 (Apple Silicon), Python 3.12 | Bedtools, Polars-Bio | **Verified** (installed wheel, both engines) |
| macOS x86_64 (Intel), Python 3.12 | Bedtools, Polars-Bio | **Verified** (installed wheel, both engines) |
| Linux arm64 (aarch64), Python 3.12 | Bedtools, Polars-Bio | **Verified** for installed-wheel CLI/core compatibility in a native `linux/arm64` container; the native arm64 container image passed the Docker smokes locally and in CI |
| Windows x86_64 | — | **Unsupported** (`pysam`, a `pybedtools` dependency, has no Windows wheels); Windows native is not supported and Windows Docker execution has not been verified |
| Python 3.13 / 3.14 | — | **Not verified** (no CI or installed-wheel verification; only the Python 3.12 classifier is claimed) |

The full matrix, evidence and verification method are in the
[verified compatibility matrix](docs/cli/compatibility.md).

## Documentation

The user manual is published at <https://pyrevo.github.io/annotater/>
(also in this repository, rooted at [docs/index.md](docs/index.md)).
Notable pages:

- [Quick start](docs/getting-started/quick-start.md)
- [CLI overview and installation](docs/cli/overview.md)
- [CLI command reference](docs/cli/command-reference.md)
- [CLI provenance record](docs/cli/provenance.md)
- [Verified compatibility matrix](docs/cli/compatibility.md)
- [Supported file formats](docs/preparing-your-data/supported-formats.md)
- [Choosing an operation](docs/operations/choosing-an-operation.md)
- [Coordinate systems](docs/preparing-your-data/coordinate-systems.md)
- [Result columns](docs/results/result-columns.md)
- [Limitations](docs/limitations.md)

Technical reference: [SPEC](SPEC.md) (normative contract),
[architecture](docs/architecture.md),
[engine contract](docs/engine-contract.md),
[deployment](docs/deployment.md) (Docker and SciLifeLab Serve).

## Citation

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23415801.svg)](https://doi.org/10.5281/zenodo.23415801)

AnnotateR is archived on Zenodo. To cite the project in general, use the
Concept DOI, which is version-independent and always resolves to the
latest published release:

> Das, J., & Volpe, M. (2026). AnnotateR [Computer software]. Zenodo.
> <https://doi.org/10.5281/zenodo.23415801>

To cite one specific version, use a version DOI; the newest
version-specific citation recorded in this repository identifies the
stable `v0.1.1` release with version DOI `10.5281/zenodo.25419686`:

> Das, J., & Volpe, M. (2026). AnnotateR (Version v0.1.1)
> [Computer software]. Zenodo.
> <https://doi.org/10.5281/zenodo.25419686>

The in-app **Cite AnnotateR** button copies the Concept DOI form. The
`v0.1.1` release is archived on Zenodo in record `25419686` inside the
existing concept (the previous stable `v0.1.0` remains archived in
record `25406141` under version DOI `10.5281/zenodo.25406141`, and the
earlier pre-release `v0.1.0-rc3` remains archived under version DOI
`10.5281/zenodo.23415802`); the built-in citation
(`frontend/src/citation.js`) and this version-specific citation identify
`v0.1.1`. The Concept DOI is unaffected. Machine-readable metadata is
maintained in [CITATION.cff](CITATION.cff): it identifies the `v0.1.1`
patch release via `version` and `date-released` (`2026-12-19`), and
release DOIs stay out of the CFF (the verified release records are in
the
[v0.1.0 release plan](https://github.com/pyrevo/annotater/blob/main/docs/release-plan-0.1.0.md)
and the
[v0.1.1 release plan](https://github.com/pyrevo/annotater/blob/main/docs/release-plan-0.1.1.md)).

## Limitations

v0.1.1 is the current stable release line, latest-only. The canonical
result schema and the scientific semantics are stable by contract; UI
labels, page structure, and convenience features may change in later
versions without migration guides. In particular:

- **Two files per run** — one query, one annotation; no batch mode, no
  accounts, no stored analyses or history.
- **Role-restricted formats** — VCF is query-only; GFF3 and GTF are
  annotation-only.
- **Feature filtering applies to GFF/GTF only** and defaults to `gene`.
- **Chromosome normalization needs an explicit genome assembly** (bundled
  or custom mapping); custom mappings are structurally checked, not
  biologically verified; no liftover is performed and no names are guessed.
- **No feature selection or operation chaining** — every qualifying
  annotation produces a row, and one interval operation runs per run.
- **Closest has no distance limit** — every query gets its nearest
  same-chromosome annotation(s), however far.
- **Strand matching is an equality filter** on explicit `+`/`-` strands
  only; missing strand is never a wildcard.
- **In-memory, single-session processing** — parsed data and results stay
  only in application memory for the active session; the server runs one
  Uvicorn worker. The default per-file upload limit is 500 MB
  (`MAX_FILE_SIZE_MB`).
- **Bedtools requires the system binary** on `PATH`; Polars-Bio needs no
  external binary.
- **Windows is not supported natively**, and Windows Docker execution has
  not been verified.

The full list is in [docs/limitations.md](docs/limitations.md).

## Release history and development

### v0.1.1 patch release (2026-12-19)

AnnotateR v0.1.1 is a patch release, cumulative over v0.1.0, published
from its frozen release commit. It adds no new scientific features and
does not upgrade dependencies; canonical scientific semantics are
unchanged. It fixes two confirmed defects. GFF3/GTF attribute extraction
now requires exact whole-key matches; previously a non-extracted key
ending with an extracted key name (such as `previous_gene_id` before
`gene_id` or `protein_ID` before `ID`) could match, so extracted
identifiers from such annotations could be wrong in v0.1.0 (coordinates
and interval relations were unaffected). An explicitly provided
malformed or duplicate VCF `INFO/END` now fails with
`MalformedFileError` naming the physical line and raw value; in v0.1.0
such values were silently truncated (first-wins) or fell back to `REF`,
so the derived query span (coordinates) of those query records could be
wrong. Valid inputs (including annotations without such key collisions
and valid VCF records) are unchanged, and **results generated by v0.1.0
are not generally invalid**. It also corrects the BEDTools `closest`
default tie documentation (`-t all` with `-k 1`), qualifies the
cross-engine parity wording (agreement checks the backend execution path
only, not independent validation), and includes the cumulative
documentation and adoption improvements since v0.1.0. The v0.1.1 release
is published from the frozen release commit
`6c51989ae0adb21168457105eee7dc13998184c5` (merge PR #118) via
`release-ghcr` (one multi-arch `linux/amd64` + `linux/arm64` manifest
tagged `ghcr.io/pyrevo/annotater:0.1.1` and
`ghcr.io/pyrevo/annotater:sha-6c51989`, manifest digest
`sha256:7f84fafc5c121a4399d62532373f46359b30d811541f8c19d4f3772a51ab3cdc`),
with git tag `v0.1.1`, a non-prerelease
[GitHub Release](https://github.com/pyrevo/annotater/releases/tag/v0.1.1)
and Zenodo archival in the existing concept (version DOI
`10.5281/zenodo.25419686`); the full verified record is in the
[v0.1.1 release plan](https://github.com/pyrevo/annotater/blob/main/docs/release-plan-0.1.1.md).
No v0.1.1 image has been deployed to SciLifeLab Serve, there is no PyPI
package (PyPI publication is not authorized), and there is no floating
`latest` tag.

### v0.1.0 stable release (2026-12-19)

AnnotateR v0.1.0 was the first stable release, superseded by v0.1.1. It
is available as a
containerized local application (one multi-arch `linux/amd64` and
`linux/arm64` image), from tagged source, and — for the Streamlit
generation — as a hosted web deployment on SciLifeLab Serve (a
project-restricted pre-release beta running the Streamlit-generation
`0.1.0-rc2` image; among formally released pre-releases, the latest
published pre-release image is `0.1.0-rc3`, also a Streamlit-generation
image). The `0.1.0` release and its `0.1.0-rc4` candidate use the
React/FastAPI interface; the `0.1.0-rc4` image is published on GHCR
(`ghcr.io/pyrevo/annotater:0.1.0-rc4`, also
`ghcr.io/pyrevo/annotater:sha-dac7f77`; source commit
`dac7f77d4ec83e1c76ee3ef1c63ba7e5e25f6dac`, digest
`sha256:29de5267db07d4bc39419e9e4c475667b9d82cd12040a342f1798a86d555c6cc`)
as an image-only release candidate that is never tagged or released. The
v0.1.0 release is published from the frozen release commit
`5ec39ef864998119ef569faaaec673ceff8a1a51` via `release-ghcr` (multi-arch
tags `ghcr.io/pyrevo/annotater:0.1.0` and
`ghcr.io/pyrevo/annotater:sha-5ec39ef`, manifest digest
`sha256:c8664c54260f3166f1dce4bf63f4f4407f8a9c1bb2bdafd985e8059c23aa5702`,
git tag `v0.1.0`, non-prerelease
[GitHub Release](https://github.com/pyrevo/annotater/releases/tag/v0.1.0),
Zenodo version DOI `10.5281/zenodo.25406141`; the full verified record is
in the [release plan](docs/release-plan-0.1.0.md)). There is no
floating `latest` tag, no PyPI package
(PyPI publication is not authorized), and no SciLifeLab Serve deployment of
v0.1.0.

### Historical: legacy Streamlit generation (`0.1.0-rc3` and earlier)

SciLifeLab Serve is **not required** to use AnnotateR. Users who prefer
to keep their genomic files within their own computing environment can
run the latest formally published pre-release image locally:

```bash
docker pull ghcr.io/pyrevo/annotater:0.1.0-rc3

docker run --rm \
  -p 8501:8501 \
  ghcr.io/pyrevo/annotater:0.1.0-rc3
```

`0.1.0-rc3` is the latest *published* pre-release image (source commit
`7592b9de803ea19cc10042c2a10515c350d4fbfc`, digest
`sha256:d4ea46ae879c60c34f98fcabd3545e04281dea40ab56f432c0aa2a10a021f661`;
the same digest is also tagged `sha-7592b9d`). It is the **Streamlit**
generation, not the React/FastAPI application described on this branch.
`main` may contain changes made after it, and there is no `latest` tag.
The stable `v0.1.0` release is published from the frozen release commit
`5ec39ef864998119ef569faaaec673ceff8a1a51` as a multi-arch `0.1.0` image
(tags `ghcr.io/pyrevo/annotater:0.1.0` and
`ghcr.io/pyrevo/annotater:sha-5ec39ef`; manifest digest
`sha256:c8664c54260f3166f1dce4bf63f4f4407f8a9c1bb2bdafd985e8059c23aa5702`),
with git tag `v0.1.0`, non-prerelease
[GitHub Release](https://github.com/pyrevo/annotater/releases/tag/v0.1.0)
and Zenodo version DOI `10.5281/zenodo.25406141` (the verified record is
in the [release plan](docs/release-plan-0.1.0.md)). The earlier `0.1.0-rc1`
and `0.1.0-rc2` remain published as historical release candidates. Always
use an explicit tag.

Then open <http://localhost:8501>. For local Docker execution, uploaded
files are processed by the AnnotateR container running on the user's own
machine; SciLifeLab Serve is not involved. The published `0.1.0-rc3` image
is `linux/amd64`; the v0.1.0 release and images built from the current
source (the React/FastAPI generation below) support both `linux/amd64` and
`linux/arm64`, and the release workflow publishes them as one multi-arch
manifest per tag. The stable `v0.1.0` release uses the immutable `0.1.0`
image tag (plus its `sha-<shortsha>` tag) instead of a release-candidate
tag (image tags and container deployment are documented in
[docs/deployment.md](docs/deployment.md)).

The legacy Streamlit generation (the published RC1–RC3 images) can still
be run from source:

```bash
streamlit run streamlit_app/streamlit_app.py
# -> http://localhost:8501
```

### Current source build (React/FastAPI; v0.1.1 generation)

The `main` branch builds the React/FastAPI application. The stable `v0.1.1`
release is published from the frozen release commit
`6c51989ae0adb21168457105eee7dc13998184c5` as a multi-architecture
(`linux/amd64` and `linux/arm64`) image with tags
`ghcr.io/pyrevo/annotater:0.1.1` and
`ghcr.io/pyrevo/annotater:sha-6c51989` (manifest digest
`sha256:7f84fafc5c121a4399d62532373f46359b30d811541f8c19d4f3772a51ab3cdc`),
the `v0.1.1` git tag, a non-prerelease
[GitHub Release](https://github.com/pyrevo/annotater/releases/tag/v0.1.1)
with the wheel and sdist artifacts, and Zenodo archival in the existing
concept (version DOI `10.5281/zenodo.25419686`); the full verified record
is in the
[v0.1.1 release plan](https://github.com/pyrevo/annotater/blob/main/docs/release-plan-0.1.1.md).
The previous stable `v0.1.0` release was published from
the frozen release commit
`5ec39ef864998119ef569faaaec673ceff8a1a51` as a multi-architecture
(`linux/amd64` and `linux/arm64`) image with tags
`ghcr.io/pyrevo/annotater:0.1.0` and
`ghcr.io/pyrevo/annotater:sha-5ec39ef` (manifest digest
`sha256:c8664c54260f3166f1dce4bf63f4f4407f8a9c1bb2bdafd985e8059c23aa5702`),
the `v0.1.0` git tag, a non-prerelease
[GitHub Release](https://github.com/pyrevo/annotater/releases/tag/v0.1.0)
with the wheel and sdist artifacts, and Zenodo archival with version DOI
`10.5281/zenodo.25406141` (the full verified record, including the
per-architecture digests, is in the
[release plan](docs/release-plan-0.1.0.md)). The earlier `0.1.0-rc4`
candidate image remains on GHCR
(`ghcr.io/pyrevo/annotater:0.1.0-rc4`, also
`ghcr.io/pyrevo/annotater:sha-dac7f77`; source commit
`dac7f77d4ec83e1c76ee3ef1c63ba7e5e25f6dac`, digest
`sha256:29de5267db07d4bc39419e9e4c475667b9d82cd12040a342f1798a86d555c6cc`)
as an image-only release candidate that is never tagged or released. Build
and run it locally with Docker Compose:

```bash
docker compose up --build
# -> http://localhost:8000
#    health: http://localhost:8000/health
```

Or build the production image directly. The image is multi-architecture
(`linux/amd64` and `linux/arm64`); a plain `docker build` builds the
host-native architecture (arm64 on Apple Silicon, amd64 on x86_64 Linux),
and `--platform linux/amd64` or `--platform linux/arm64` targets the other:

```bash
docker build -t annotater:dev .
docker run --rm -p 8000:8000 annotater:dev
```

This is the React/FastAPI generation; the v0.1.1 and v0.1.0 images are
multi-architecture (`linux/amd64` and `linux/arm64`), and no
React/FastAPI image (including v0.1.1 or v0.1.0) has been deployed to
SciLifeLab Serve — the Serve beta continues to run the legacy Streamlit
generation (`0.1.0-rc2`), and Serve deployment is not authorized for
v0.1.1.

### From source (development)

Python 3.12 and Node.js 22 are required. The Bedtools backend additionally
requires the `bedtools` system binary; the Polars-Bio backend does not.

```bash
git clone https://github.com/pyrevo/annotater.git
cd annotater
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt   # fully pinned, generated from uv.lock
# or, to install exactly uv.lock: uv sync --frozen --extra dev
(cd frontend && npm ci && npm run build)
uvicorn streamlit_app.api_server:app --host 0.0.0.0 --port 8000
# -> http://localhost:8000
```

For frontend hot reload, keep the API running and start Vite in a second
terminal; Vite serves the interface on port 3000 and proxies `/api` to
port 8000:

```bash
cd frontend
npm ci
npm run dev
# -> http://localhost:3000
```

Full local-installation and container instructions:
[QUICKSTART.md](QUICKSTART.md) (developers) and the manual
([quick start](docs/getting-started/quick-start.md)).

## Reproducibility and testing

AnnotateR defines a canonical coordinate model and a canonical result
schema; every backend adapter must map its raw output onto that schema,
and the parity harness verifies that both backends return equivalent
canonical results for each supported operation. The full suite (unit,
integration, parity) runs with a single command from the repository
root:

```bash
pytest
```

Continuous integration (
[.github/workflows/python-tests.yml](.github/workflows/python-tests.yml))
runs the full suite on Ubuntu and macOS (Python 3.12), builds the
production image, runs an in-container smoke test, runs a deterministic,
parity-gated benchmark smoke, and verifies the built wheel in a clean
environment without the `app` extra on Linux x86_64, macOS arm64 and the
Intel macOS candidate runner.

Backend runtime performance is workload-dependent. The benchmark
characterizes both backends under controlled synthetic workloads, with
row counts checked per repetition and strict canonical parity checked
on the final result:
[docs/benchmark.md](docs/benchmark.md) (methodology, environment,
results, reproduction) and `benchmarks/benchmark_engines.py`
(deterministic script).

## License

AnnotateR is licensed under the BSD 3-Clause License — see
[LICENSE](LICENSE).

## Authors and contact

- Jyotirmoy Das, Ph.D. — [jyotirmoy.das@liu.se](mailto:jyotirmoy.das@liu.se)
- Massimiliano Volpe, Ph.D. — [massimiliano.volpe@scilifelab.se](mailto:massimiliano.volpe@scilifelab.se)

Questions, bug reports, and feature requests: [GitHub Issues](https://github.com/pyrevo/annotater/issues).
