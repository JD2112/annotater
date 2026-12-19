# AnnotateR

**Stable release v0.1.1 (2026-12-19)** · [Version DOI 10.5281/zenodo.25419686](https://doi.org/10.5281/zenodo.25419686) · [BSD-3-Clause License](https://github.com/pyrevo/annotater/blob/main/LICENSE) · [GitHub Release v0.1.1](https://github.com/pyrevo/annotater/releases/tag/v0.1.1)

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

![Animated walkthrough of AnnotateR v0.1.0: uploading the bundled example BED and GFF3 files, running the default Overlap annotation, and viewing the result table, summary charts, gene list, and download buttons](assets/screenshots/demo.gif)

## Use the app in 5 minutes

New here? Read [What is AnnotateR?](getting-started/what-is-annotater.md)
and then the [Quick start](getting-started/quick-start.md): download two
tiny example files, upload them, run the default annotation, and download
the result table. Developers who need to install and run the code should
follow [QUICKSTART.md](https://github.com/pyrevo/annotater/blob/main/QUICKSTART.md)
in the repository instead.

| You want to… | Go to |
|---|---|
| Know which files you can upload | [Supported file formats](preparing-your-data/supported-formats.md) |
| Pick the right annotation operation | [Choosing an operation](operations/choosing-an-operation.md) |
| Read the result table | [Understanding the results page](results/results-page.md) |

## Run it locally (Docker)

The published `ghcr.io/pyrevo/annotater:0.1.1` image serves the React web
interface and FastAPI backend on port 8000. It is a Web UI/API image and
does not include the `annotater` CLI (use the wheel below for the command
line):

```bash
docker pull ghcr.io/pyrevo/annotater:0.1.1
docker run --rm -p 8000:8000 ghcr.io/pyrevo/annotater:0.1.1
# -> http://localhost:8000   (health: http://localhost:8000/health)
```

The image is one multi-architecture manifest (`linux/amd64` and
`linux/arm64`), published from the frozen release commit
`6c51989ae0adb21168457105eee7dc13998184c5` (git tag `v0.1.1`) with tags
`ghcr.io/pyrevo/annotater:0.1.1` and
`ghcr.io/pyrevo/annotater:sha-6c51989` (manifest digest
`sha256:7f84fafc5c121a4399d62532373f46359b30d811541f8c19d4f3772a51ab3cdc`);
there is no floating `latest` tag. No v0.1.1 image has been deployed to
SciLifeLab Serve. Container tags, environment variables and deployment
are documented in [Deployment](deployment.md).

## CLI

The `annotater` CLI runs the same scientific core without a browser.
Python 3.12 is the only verified runtime. Install the published v0.1.1
wheel from the GitHub Release in an isolated virtual environment:

```bash
python3.12 -m venv .venv-cli
source .venv-cli/bin/activate
python -m pip install https://github.com/pyrevo/annotater/releases/download/v0.1.1/annotater-0.1.1-py3-none-any.whl
annotater --version
```

The [CLI overview](cli/overview.md) has a quick-start example, explicit
engine selection and script-friendly output; the
[command reference](cli/command-reference.md),
[provenance record](cli/provenance.md) and
[verified compatibility matrix](cli/compatibility.md) document the flags,
the optional reproducibility record, and the platforms and Python
versions with executed installed-wheel evidence. No AnnotateR package is
published on PyPI, and the name `annotater` there is currently occupied
by an unrelated project, so `pip install annotater` would not install
AnnotateR; PyPI publication is not authorized — install from the
repository or the wheel/sdist release artifacts attached to the GitHub
Release.

## Build from source / developer setup

To build and run the current source or develop AnnotateR, follow
[QUICKSTART.md](https://github.com/pyrevo/annotater/blob/main/QUICKSTART.md)
in the repository. Technical and developer material (architecture, engine
contract, benchmark, deployment) lives in the
[Technical Reference](technical/scientific-contract.md) section and in
the [repository](https://github.com/pyrevo/annotater).

## Example

The repository ships tiny example files you can use to try the app:

- [`data/examples/example_coordinates.bed`](https://github.com/pyrevo/annotater/blob/main/data/examples/example_coordinates.bed)
  (query regions) and
  [`data/examples/example_annotations.gff3`](https://github.com/pyrevo/annotater/blob/main/data/examples/example_annotations.gff3)
  (gene/exon annotations).

See the [Examples](examples/bed-vs-gff3.md) section for five complete,
deterministic walkthroughs.

## Documentation

This site is the user manual for AnnotateR v0.1.1, the current stable
release line (the latest formally published pre-release image is
`0.1.0-rc3`, and these pages describe the current `main`, which may be
ahead of the latest tag). The v0.1.1 and v0.1.0 releases and the
`0.1.0-rc4` candidate use the React/FastAPI generation; the legacy
Streamlit generation remains runnable from source, and the published
`0.1.0-rc1`–`0.1.0-rc3` images use it. The `0.1.0-rc4` candidate remains
an image-only release candidate on GHCR as
`ghcr.io/pyrevo/annotater:0.1.0-rc4` (also
`ghcr.io/pyrevo/annotater:sha-dac7f77`; source commit
`dac7f77d4ec83e1c76ee3ef1c63ba7e5e25f6dac`, digest
`sha256:29de5267db07d4bc39419e9e4c475667b9d82cd12040a342f1798a86d555c6cc`),
never tagged or released. `0.1.0-rc3` remains the latest formally published
pre-release. The v0.1.1 stable release is published from the frozen
release commit `6c51989ae0adb21168457105eee7dc13998184c5` as a
multi-architecture (`linux/amd64` and `linux/arm64`) container image with
tags `ghcr.io/pyrevo/annotater:0.1.1` and
`ghcr.io/pyrevo/annotater:sha-6c51989` (manifest digest
`sha256:7f84fafc5c121a4399d62532373f46359b30d811541f8c19d4f3772a51ab3cdc`),
a `v0.1.1` git tag, a non-prerelease
[GitHub Release](https://github.com/pyrevo/annotater/releases/tag/v0.1.1)
and a Zenodo archival version in the existing concept (version DOI
`10.5281/zenodo.25419686`; the full verified record is in the
[release plan](https://github.com/pyrevo/annotater/blob/main/docs/release-plan-0.1.1.md)).
The previous stable v0.1.0 release was published from
the frozen release commit `5ec39ef864998119ef569faaaec673ceff8a1a51` as a
multi-architecture (`linux/amd64` and `linux/arm64`) container image with
tags `ghcr.io/pyrevo/annotater:0.1.0` and
`ghcr.io/pyrevo/annotater:sha-5ec39ef` (manifest digest
`sha256:c8664c54260f3166f1dce4bf63f4f4407f8a9c1bb2bdafd985e8059c23aa5702`),
a `v0.1.0` git tag, a non-prerelease
[GitHub Release](https://github.com/pyrevo/annotater/releases/tag/v0.1.0)
and a Zenodo archival version in the existing concept (version DOI
`10.5281/zenodo.25406141`; the verified identifiers are recorded in the
[release plan](https://github.com/pyrevo/annotater/blob/main/docs/release-plan-0.1.0.md)).
No v0.1.1
image has been deployed to SciLifeLab Serve, and
Windows is not supported natively (nor verified under Docker).
Technical and developer material (architecture, engine contract,
benchmark, deployment) lives in the
[Technical Reference](technical/scientific-contract.md) section and in
the [repository](https://github.com/pyrevo/annotater).

## Citing AnnotateR

If AnnotateR supports your work, please cite it. The project is archived
on Zenodo; the Concept DOI always resolves to the latest published
release:

> Das, J., & Volpe, M. (2026). AnnotateR [Computer software]. Zenodo.
> <https://doi.org/10.5281/zenodo.23415801>

To cite one specific version, use a version DOI; the newest
version-specific citation recorded in this repository identifies the
stable `v0.1.1` release with version DOI `10.5281/zenodo.25419686`
(<https://doi.org/10.5281/zenodo.25419686>, Zenodo record `25419686`).
The previous stable `v0.1.0` release remains archived under version DOI
`10.5281/zenodo.25406141` (<https://doi.org/10.5281/zenodo.25406141>,
Zenodo record `25406141`), and the earlier pre-release `v0.1.0-rc3`
remains archived under version DOI `10.5281/zenodo.23415802`
(<https://doi.org/10.5281/zenodo.23415802>). The in-app
**Cite AnnotateR** button copies the Concept DOI form. The Concept DOI is
unaffected. Machine-readable metadata is maintained in
[`CITATION.cff`](https://github.com/pyrevo/annotater/blob/main/CITATION.cff),
which identifies the `v0.1.1` patch release and keeps release DOIs out of
the CFF (the verified release records are in the
[v0.1.0 release plan](https://github.com/pyrevo/annotater/blob/main/docs/release-plan-0.1.0.md)
and the
[v0.1.1 release plan](https://github.com/pyrevo/annotater/blob/main/docs/release-plan-0.1.1.md)).
