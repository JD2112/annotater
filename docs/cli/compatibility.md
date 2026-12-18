# Verified compatibility matrix

AnnotateR's support policy is **verified support only**: a platform is
listed as supported only after an installed wheel has been built and
executed there with the real engines. Wheel availability is a precondition,
not a certification. This matrix records the configurations verified for
the M3.3f release-readiness increment (2026-12-18) and the ones that stay
deferred or unsupported.

## Matrix

| Configuration | Observed runtime architecture | Python | Installation method | Engines verified | Status | Evidence |
|---|---|---|---|---|---|---|
| **Linux x86_64** | `platform.system() = Linux`, `platform.machine() = x86_64`; installed wheel tags `cp310-abi3-manylinux_2_17_x86_64` / `cp310-abi3-manylinux2014_x86_64` (polars-bio) and `cp312-cp312-manylinux_2_24_x86_64` / `cp312-cp312-manylinux_2_28_x86_64` (pybedtools, pysam) | 3.12.16 (CPython) | Local candidate wheel `annotater-0.1.0-py3-none-any.whl` installed into a clean venv without the `app` extra; `annotater[app]` installed separately for the app smoke | Bedtools (`bedtools v2.31.1`) and Polars-Bio | **Verified** (executed 2026-12-18 in a `linux/amd64` `python:3.12-slim` container) | `packaging_contract_smoke.py core`, `cli` (both engines + provenance) and `app` all passed outside the checkout; `packaging-contract` CI job on `ubuntu-latest` |
| **macOS arm64 (Apple Silicon)** | `platform.system() = Darwin`, `platform.machine() = arm64` (Apple M1 Pro); installed wheel tags `cp310-abi3-macosx_11_0_arm64` (polars-bio) and `cp312-cp312-macosx_11_0_arm64` (pybedtools, pysam) | 3.12.13 (CPython) | Same local candidate wheel in a clean venv without the `app` extra; `annotater[app]` extra separately | Bedtools (`bedtools v2.31.1`) and Polars-Bio | **Verified** (executed 2026-12-18 on the arm64 host) | `packaging_contract_smoke.py core`, `cli` (both engines + provenance) and `app` all passed outside the checkout; `packaging-contract` CI job on `macos-latest` |
| **macOS x86_64 (Intel)** | Runtime architecture recorded by the smoke (`platform.machine()` + installed dependency wheel tags) when the CI row runs | 3.12 | Same wheel/clean-venv smoke | Bedtools and Polars-Bio (configured) | **Candidate — verification configured in CI, not yet observed here.** The `packaging-contract` matrix includes the standard GitHub-hosted Intel runner `macos-26-intel` (x64). No Intel macOS host was available locally for M3.3f execution; keep support conditional until a CI run records a passing result. | Second matrix row in `.github/workflows/python-tests.yml` (`packaging-contract`); smoke logs record the observed architecture |
| **Linux arm64** | Not verified | 3.12 if built from source | — | — | **Deferred**: the pinned `polars-bio` release publishes no `linux/aarch64` wheel; a Rust build from source would be required. Not supported in the first release. | ADR 0001 platform policy, `docs/references.md` |
| **Windows x86_64** | Not verified | — | — | — | **Unsupported** in the first release: `pysam` (a `pybedtools` dependency) has no Windows wheels. | ADR 0001 platform policy |
| **Python 3.13 / 3.14** | n/a | 3.13, 3.14 | — | — | **Not verified.** `requires-python` remains `>=3.12,<3.15` (the exact pins can resolve), but no CI or installed-wheel verification covers these versions and the package classifiers claim **only Python 3.12**. | `pyproject.toml`; CI matrix Python 3.12 |

For all verified configurations the runtime architecture was recorded from
the actual execution (`platform.machine()` and the `WHEEL` metadata of the
pip-downloaded binary dependency wheels), not inferred from a runner
label. The local candidate wheel is pure Python (`py3-none-any`); the
platform-specific dependency wheels establish the architecture evidence.

## Python version

- **Python 3.12 is the only verified version.** CI and the container image
  run Python 3.12, and the distributed package metadata carries the
  single classifier `Programming Language :: Python :: 3.12`.
- `requires-python = ">=3.12,<3.15"` is preserved for dependency
  resolution, but Python 3.13 and 3.14 are not tested or claimed as
  supported. Python 3.10/3.11 cannot install the exact-pinned scientific
  dependencies.

## Installation methods

- **Current (pre-release) method:** build the distribution from the
  repository (`uv build`) and install the local wheel into an isolated
  environment (venv, `pipx`, or `uv tool`) with no `app` extra. The web
  stack is the separate `annotater[app]` extra.
- **PyPI:** not yet available. The intended distribution name is
  `annotater`, but no package is registered or published and release
  identity is a separate maintainer decision. Do not present or rely on
  `pip install annotater` as an available route yet. Once a release is
  published, the intended isolated-tool commands are `pipx install
  annotater` and `uv tool install annotater`.

## Verification method and reproducibility

The [packaging-contract CI job](https://github.com/pyrevo/annotater/blob/main/.github/workflows/python-tests.yml)
builds the wheel, installs it into a clean virtualenv **without** the
`app` extra, and runs the same `scripts/packaging_contract_smoke.py`
modes from outside the checkout with an empty `PYTHONPATH`:

1. `core` — web stack not importable; bundled chromosome registry loads;
   a real Polars-Bio annotation runs through the installed core.
2. `cli` — the installed `annotater` console script runs `--version`,
   `annotate --help`, real annotations with **both** engines, the stdout
   path, `--provenance` records validated against the shipped
   `annotater-run-record/1` schema, independent input/output SHA-256
   digests, the actual `bedtools --version` output, canonical output
   content, and `engine.executed == "bedtools"` (no fallback); importing
   the CLI does not pull in the web stack.
3. `app` — after installing `annotater[app]`, the FastAPI application
   module imports cleanly.

The CI job installs the `bedtools` binary on Linux (apt-get) and macOS
(Homebrew), matching the test job, so the Bedtools engine is verified from
the installed wheel on each matrix runner. Every smoke mode prints a
`packaging-contract smoke: runtime {...}` line with the observed system,
machine, Python version and installed wheel tags; that log line is the
runtime-architecture record for the configuration.
