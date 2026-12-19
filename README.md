# AnnotateR

[![License: BSD-3-Clause](https://img.shields.io/badge/License-BSD--3--Clause-blue.svg)](https://opensource.org/license/bsd-3-clause)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![Tests](https://github.com/pyrevo/annotater/actions/workflows/python-tests.yml/badge.svg)](https://github.com/pyrevo/annotater/actions/workflows/python-tests.yml)

AnnotateR is a web application and a command-line tool for reproducible
annotation of genomic intervals. It maps a set of query coordinates (BED,
VCF, or custom CSV/TSV tables) against a gene or feature annotation set
(GFF3, GTF, BED, or custom CSV/TSV tables) and produces a canonical result
table that can be exported as CSV, TSV, Excel, or (for VCF queries) annotated
VCF. Interval arithmetic runs on Bedtools or Polars-Bio; the two are
interchangeable execution backends under AnnotateR's canonical semantics.
The `annotater` CLI runs the same scientific core noninteractively
([CLI manual](docs/cli/overview.md)).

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

AnnotateR v0.1.0 is the current stable release. It is available as a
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

## Features

- Five input formats: BED, GFF3 and GTF (annotation-only in v0.1.0),
  VCF (query-only in v0.1.0), and custom CSV/TSV tables (a custom query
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
  Docker for local use and deployment. The `0.1.0` release and the
  `0.1.0-rc4` candidate image use this generation; the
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
explicit strand, and a missing strand is never treated as a
wildcard), and left/inner join behavior (result visibility only).
The normative definition of each mode is in
[docs/engine-contract.md](docs/engine-contract.md).

## Getting started

AnnotateR can be used in four ways: the hosted SciLifeLab Serve
deployment (a project-restricted pre-release beta running the
Streamlit-generation `0.1.0-rc2` image), a local Docker container on your
own machine (the v0.1.0 multi-arch image or a local build), the `annotater`
command-line interface (no PyPI package; install from the repository or
the GitHub Release artifacts), or from source for development.

### Latest formally published pre-release image (Streamlit generation)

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
and `0.1.0-rc2` remain published as
historical release candidates. Always use an explicit tag.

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

### Current source build (React/FastAPI; v0.1.0 generation)

The `main` branch builds the React/FastAPI application. The stable `v0.1.0`
release is published from the frozen release commit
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

This is the React/FastAPI generation; the v0.1.0 image is multi-architecture
(`linux/amd64` and `linux/arm64`), and no React/FastAPI image (including
`0.1.0`) has been deployed to SciLifeLab Serve — the Serve beta continues
to run the legacy Streamlit generation (`0.1.0-rc2`), and Serve deployment
is not authorized for v0.1.0.

### Command-line interface (no PyPI package; install from source or GitHub Release)

The base distribution contains the `annotater` CLI and the scientific
runtime only; the web stack is the optional `annotater[app]` extra.
**No AnnotateR package is published on PyPI, and PyPI publication is not
authorized.** The name `annotater` is currently occupied on PyPI by an
unrelated project, so `pip install annotater`, `pipx install annotater`
and `uv tool install annotater` would **not** install AnnotateR — do not
use them. Build the wheel from the repository or install the wheel/sdist
release artifacts attached to the GitHub Release, in an isolated
environment:

```bash
uv build
python -m venv .venv-cli
.venv-cli/bin/python -m pip install dist/annotater-*.whl
.venv-cli/bin/annotater --version
```

`pipx` / `uv tool` are recommended for an isolated CLI installation
because AnnotateR's dependencies are exact-pinned; adapt the commands
above to a downloaded GitHub Release artifact when installing from the
release.

The `bedtools` engine requires a `bedtools` binary on `PATH`; the
`polars-bio` engine needs no external binary. Python 3.12 is the only
verified runtime; Windows is not supported natively and Windows Docker
execution has not been verified (see the [CLI manual](docs/cli/overview.md)
and the [verified compatibility matrix](docs/cli/compatibility.md)).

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

The legacy Streamlit generation (the published RC1–RC3 images) can still
be run from source:

```bash
streamlit run streamlit_app/streamlit_app.py
# -> http://localhost:8501
```

Then upload a query file and an annotation file, choose an operation and
options, run the annotation, and export the result. Full local-installation
and container instructions: [QUICKSTART.md](QUICKSTART.md) (developers) and
the manual ([quick start](docs/getting-started/quick-start.md)).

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

## Citation

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23415801.svg)](https://doi.org/10.5281/zenodo.23415801)

AnnotateR is archived on Zenodo. To cite the project in general, use the
Concept DOI, which is version-independent and always resolves to the
latest published release:

> Das, J., & Volpe, M. (2026). AnnotateR [Computer software]. Zenodo.
> <https://doi.org/10.5281/zenodo.23415801>

To cite one specific version, use a version DOI; the newest
version-specific citation recorded in this repository identifies the
stable `v0.1.0` release with version DOI `10.5281/zenodo.25406141`:

> Das, J., & Volpe, M. (2026). AnnotateR (Version v0.1.0)
> [Computer software]. Zenodo.
> <https://doi.org/10.5281/zenodo.25406141>

The in-app **Cite AnnotateR** button copies the Concept DOI form. The
`v0.1.0` release is archived on Zenodo in record `25406141` inside the
existing concept (the earlier pre-release `v0.1.0-rc3` remains archived
under version DOI `10.5281/zenodo.23415802`); the built-in citation
(`frontend/src/citation.js`) and this version-specific citation identify
`v0.1.0`. The Concept DOI is unaffected. Machine-readable metadata is
maintained in [CITATION.cff](CITATION.cff): it identifies the `v0.1.0`
stable release via `version` and `date-released` (`2026-12-19`), and
release DOIs stay out of the CFF (the verified release record is in the
[release plan](docs/release-plan-0.1.0.md)).

## License

AnnotateR is licensed under the BSD 3-Clause License — see
[LICENSE](LICENSE).

## Authors and contact

- Jyotirmoy Das, Ph.D. — [jyotirmoy.das@liu.se](mailto:jyotirmoy.das@liu.se)
- Massimiliano Volpe, Ph.D. — [massimiliano.volpe@scilifelab.se](mailto:massimiliano.volpe@scilifelab.se)

Questions, bug reports, and feature requests: [GitHub Issues](https://github.com/pyrevo/annotater/issues).