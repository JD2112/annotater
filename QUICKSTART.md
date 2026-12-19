# Quick Start Guide - AnnotateR

> This guide is for **developers** who install and run the code.
> If you have a running app (locally or deployed) and want to use it —
> upload files, choose an operation, read and export results — follow
> the **user manual** instead:
> [docs/getting-started/quick-start.md](docs/getting-started/quick-start.md)
> (or online at `https://pyrevo.github.io/annotater/`).

## 🚀 Get Started in 5 Minutes

### Option 1: Published image (no build)

Run the published v0.1.1 image (React web interface and FastAPI backend;
the image does not include the `annotater` CLI — see Option 5 for the CLI):

```bash
# 1. Pull the immutable v0.1.1 release image
docker pull ghcr.io/pyrevo/annotater:0.1.1

# 2. Start the React/FastAPI application
docker run --rm -p 8000:8000 ghcr.io/pyrevo/annotater:0.1.1

# 3. Open your browser
# Go to: http://localhost:8000
# Health: http://localhost:8000/health

# 4. Stop the application
# Press Ctrl+C
```

The `0.1.1` image is one multi-architecture manifest (`linux/amd64` and
`linux/arm64`), published from the frozen release commit
`6c51989ae0adb21168457105eee7dc13998184c5` (git tag `v0.1.1`) with tags
`ghcr.io/pyrevo/annotater:0.1.1` and
`ghcr.io/pyrevo/annotater:sha-6c51989` (manifest digest
`sha256:7f84fafc5c121a4399d62532373f46359b30d811541f8c19d4f3772a51ab3cdc`);
there is no floating `latest` tag. No v0.1.1 image has been deployed to
SciLifeLab Serve, and Windows is not supported natively (Windows Docker
execution has not been verified). Container deployment details are in
[docs/deployment.md](docs/deployment.md).

### Option 2: Docker build from this checkout (Recommended for development)

```bash
# 1. Navigate to the repository root
cd /path/to/annotater

# 2. Build and start the React/FastAPI application
docker compose up --build

# 3. Open your browser
# Go to: http://localhost:8000
# Health: http://localhost:8000/health

# 4. Stop the application
# Press Ctrl+C
```

This builds the current React/FastAPI application from this checkout. The
stable `v0.1.1` release is published from the frozen release commit
`6c51989ae0adb21168457105eee7dc13998184c5` as one multi-architecture
(`linux/amd64` and `linux/arm64`) container image with tags
`ghcr.io/pyrevo/annotater:0.1.1` and
`ghcr.io/pyrevo/annotater:sha-6c51989` (manifest digest
`sha256:7f84fafc5c121a4399d62532373f46359b30d811541f8c19d4f3772a51ab3cdc`;
no floating `latest` tag), git tag `v0.1.1`, non-prerelease
[GitHub Release](https://github.com/pyrevo/annotater/releases/tag/v0.1.1)
and Zenodo archival in the existing concept (version DOI
`10.5281/zenodo.25419686`); the full verified record is in the
[v0.1.1 release plan](https://github.com/pyrevo/annotater/blob/main/docs/release-plan-0.1.1.md).
The previous stable `v0.1.0` release was published from
the frozen release commit
`5ec39ef864998119ef569faaaec673ceff8a1a51` as one multi-architecture
(`linux/amd64` and `linux/arm64`) container image with tags
`ghcr.io/pyrevo/annotater:0.1.0` and
`ghcr.io/pyrevo/annotater:sha-5ec39ef` (manifest digest
`sha256:c8664c54260f3166f1dce4bf63f4f4407f8a9c1bb2bdafd985e8059c23aa5702`;
no floating `latest` tag), git tag `v0.1.0`, non-prerelease
[GitHub Release](https://github.com/pyrevo/annotater/releases/tag/v0.1.0)
and Zenodo archival in the existing concept (version DOI
`10.5281/zenodo.25406141`); the full verified record is in the
[release plan](docs/release-plan-0.1.0.md). The earlier
`0.1.0-rc4` candidate image remains on GHCR as
`ghcr.io/pyrevo/annotater:0.1.0-rc4` and
`ghcr.io/pyrevo/annotater:sha-dac7f77` (source commit
`dac7f77d4ec83e1c76ee3ef1c63ba7e5e25f6dac`, manifest digest
`sha256:29de5267db07d4bc39419e9e4c475667b9d82cd12040a342f1798a86d555c6cc`)
as an image-only release candidate that is never tagged or released. The
`0.1.0-rc1`–`0.1.0-rc3` images are the legacy Streamlit generation.
Windows is not supported natively and Windows Docker execution has not
been verified. No v0.1.1 image has been deployed to SciLifeLab Serve.

Note: `docker-compose.yml` maps port `8000` and mounts your local
`streamlit_app/` and `data/` directories into the container. Python changes
require a container restart to be re-read (`docker compose restart
annotater`); reload is not enabled by default. Frontend assets are built into
the image, so frontend changes need a rebuild (`docker compose up --build`).
(For an exact production-like run, build and run the image instead — see
[docs/deployment.md](docs/deployment.md).)

### Option 3: Local Installation (React/FastAPI)

```bash
# 1. Install bedtools (only if you want the Bedtools backend)
brew install bedtools

# 2. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 3. Install Python dependencies
pip install -r requirements.txt

# 4. Build the React frontend (requires Node.js 22)
(cd frontend && npm ci && npm run build)

# 5. Run the FastAPI application
uvicorn streamlit_app.api_server:app --host 0.0.0.0 --port 8000

# 6. Open your browser
# Go to: http://localhost:8000
# Health: http://localhost:8000/health
```

For frontend hot reload, run the API as above and, in a second terminal,
start Vite from `frontend/` with `npm ci && npm run dev`; open
<http://localhost:3000>. Vite proxies `/api` to port 8000.

### Option 4: Legacy Streamlit generation (published RC1–RC3)

The latest formally released pre-release image (`0.1.0-rc3`) and the
hosted beta use the Streamlit generation. To run that generation from source:

```bash
pip install -r requirements.txt
streamlit run streamlit_app/streamlit_app.py
# -> http://localhost:8501
```

### Option 5: Command-line interface (no PyPI package; install the GitHub Release wheel or build from source)

The `annotater` CLI uses the same scientific core. **No AnnotateR package
is published on PyPI, and PyPI publication is not authorized.** The name
`annotater` is currently occupied on PyPI by an unrelated project, so
`pip install annotater`, `pipx install annotater` and `uv tool install
annotater` would not install AnnotateR — do not use them.

Install the published v0.1.1 wheel from the GitHub Release into a
Python 3.12 virtual environment:

```bash
python3.12 -m venv .venv-cli
source .venv-cli/bin/activate
python -m pip install https://github.com/pyrevo/annotater/releases/download/v0.1.1/annotater-0.1.1-py3-none-any.whl
annotater --version
```

Or build the wheel from the repository and install it into an isolated
environment:

```bash
uv build
python -m venv .venv-cli
.venv-cli/bin/python -m pip install dist/annotater-*.whl
.venv-cli/bin/annotater --version
```

`pipx` / `uv tool` are recommended for an isolated CLI installation
because AnnotateR's dependencies are exact-pinned; adapt the build
commands above to a downloaded GitHub Release artifact when installing
from the release.

See the [CLI overview](docs/cli/overview.md),
[command reference](docs/cli/command-reference.md),
[provenance record](docs/cli/provenance.md) and
[verified compatibility matrix](docs/cli/compatibility.md).

---

## 📝 Try It Out

### Using Example Files

The project includes example files in `data/examples/`:
- `example_coordinates.bed` - 6 genomic regions
- `example_annotations.gff3` - Gene and exon annotations

**Steps:**
1. Open the app (http://localhost:8000; use 8501 only for the legacy Streamlit generation)
2. In **1. Upload**, choose `example_coordinates.bed` under **Query coordinates**
3. Choose `example_annotations.gff3` under **Annotation features**
4. In **2. Run annotation**, click **Run annotation**
5. View and download results!

---

## 🧪 Development Environment and Tests

### System dependencies (external binaries, separate from Python packages)

| Dependency | Why it is needed | macOS | Linux (Debian/Ubuntu) |
| --- | --- | --- | --- |
| `bedtools` (v2.x) | `BedtoolsEngine` (via `pybedtools`) shells out to the `bedtools` binary; without it, Bedtools-backed tests cannot run | `brew install bedtools` | `sudo apt-get install bedtools` |

`PolarsBioEngine` needs **no** external binary — the Polars-Bio engine is distributed inside the Python package. Install `bedtools` only if you use (or test) the Bedtools backend.

### Python dependencies

```bash
# 1. Create virtual environment (recommended)
python3 -m venv .venv
source .venv/bin/activate

# 2. Install Python dependencies (runtime only)
pip install -r requirements.txt

# For development (adds pytest, pytest-cov, black, ruff — as used by CI):
pip install -r requirements-dev.txt
```

`requirements*.txt` are generated from `uv.lock` (fully pinned, including
transitive dependencies); do not edit them by hand. Alternatively,
`uv sync --frozen --extra dev` installs exactly `uv.lock`. See
`docs/deployment.md` (Dependency management).

### Run the test suite (single documented command, from the repository root)

```bash
pytest
```

- Collection and imports are independent of the working directory and of `PYTHONPATH` (`pytest.ini` pins `testpaths = tests` and `pythonpath = .`). Do not launch Python from inside `streamlit_app/`.
- Verbose: `pytest tests/ -v`
- Coverage: `pytest --cov=streamlit_app --cov-report=html` (report in `htmlcov/index.html`)
- Smoke tests (core imports + engine construction, no interval operations): `pytest tests/test_smoke.py -v`
- Frontend lint, unit tests and production build: `(cd frontend && npm ci && npm test)`

---

## 📂 Using Your Own Files

### Query coordinates (required)
Upload one of:
- BED file (`.bed`)
- VCF file (`.vcf`)
- Custom CSV/TSV table: after upload you map the chromosome, start and
  (optionally) end columns in the app

### Annotation features (required)
Upload one of:
- GFF/GTF file (`.gff`, `.gtf`, `.gff3`)
- BED file as annotations
- Custom CSV/TSV annotation table. It is **not** read directly from an
  arbitrary export: it must already have columns named exactly `chr`,
  `start` and `end` (other columns are kept as metadata), so rename the
  columns of a BioMart or UCSC Table Browser export first, and drop
  `track`/`browser` lines. Set **Annotation coordinates** to the
  coordinate system of the source data; the default for custom tables
  is 0-based half-open, and no system is guessed for you. A UCSC export
  that is BED-shaped (`.bed`, tab-separated, no header) is read as BED.

---

## ⚙️ Configuration Options

### Annotation Engine
- **Bedtools** (default): the reference implementation; requires the `bedtools` system binary
- **Polars-Bio**: the in-process implementation; ships inside the Python package (no external binary)

Both engines are interchangeable execution backends: the same input and options produce the same canonical result, schema, and exports on either. Selecting an unavailable backend shows a clear error instead of silently falling back to the other.

### Coordinate Systems
- **Auto-detect**: keeps the format's own system for known formats;
  custom tables are treated as 0-based half-open, so declare 1-based
  explicitly if your table is 1-based
- **0-based (BED)**: For BED, BAM files
- **1-based (GFF/GTF/VCF)**: For GFF, GTF, VCF, SAM files

### Chromosome naming
- **Genome assembly**: choose the assembly your files were made with (a bundled one, or *Custom chromosome mapping…* to upload your own `.tsv`); nothing is preselected or guessed
- **Chromosome naming**: *Keep original names* (default; no assembly needed), or UCSC, Assembly, Ensembl, NCBI RefSeq or GenBank names
- Identifiers the assembly does not know, or that have no verified name in the chosen naming, are kept as provided and reported; coordinates never change

### Annotation Modes
- **Overlap**: Find any overlapping annotations (default); optional minimum overlap fraction (0 = any positive overlap)
- **Contains**: Return annotations fully contained within each query interval (query contains annotation)
- **Within**: Return annotations that fully contain each query interval (query is contained within annotation)
- **Closest**: Return the nearest annotation interval(s); tied nearest annotations are all returned, with a canonical `distance` column (0 for overlapping/touching intervals)

### Strand
- **Off (default)**: strand is not required for a match
- **On**: a pair qualifies only if both intervals carry an explicit strand (+ or -) and the strands are equal; missing strand values do not act as wildcards

---

## 🐛 Troubleshooting

### Port Already in Use
```bash
# Kill process on port 8000 (React/FastAPI application)
lsof -ti:8000 | xargs kill -9

# Or use a different port
uvicorn streamlit_app.api_server:app --host 0.0.0.0 --port 8001

# Legacy Streamlit generation
lsof -ti:8501 | xargs kill -9
streamlit run streamlit_app/streamlit_app.py --server.port=8502
```

### Import Errors
```bash
# Make sure you're in the repository root
# (the directory that contains requirements.txt)

# Install dependencies again
pip install -r requirements.txt

# Run from the repository root
uvicorn streamlit_app.api_server:app --host 0.0.0.0 --port 8000

# Legacy Streamlit generation
streamlit run streamlit_app/streamlit_app.py
```

### Docker Issues
```bash
# Rebuild without cache
docker compose build --no-cache

# Check logs
docker compose logs

# Remove all containers and rebuild
docker compose down
docker compose up --build
```

---

## 📚 Next Steps

1. **Read the Specification**: See [SPEC.md](SPEC.md) (normative product/scientific contract)
2. **Understand the Architecture**: See [docs/architecture.md](docs/architecture.md) and [docs/engine-contract.md](docs/engine-contract.md)
3. **Deploy it**: See [docs/deployment.md](docs/deployment.md)
4. **Compare the backends**: See [docs/benchmark.md](docs/benchmark.md)

---

## 💬 Need Help?

- **Email**: jyotirmoy.das@liu.se
- **Documentation**: See README.md
- **Issues**: Check troubleshooting section

---

**Happy Annotating! 🧬**
