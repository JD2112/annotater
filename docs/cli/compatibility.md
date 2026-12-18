# Verified compatibility matrix

AnnotateR's support policy is **verified support only**: a platform is
listed as supported only after an installed wheel has been built and
executed there with the real engines. Wheel availability is a precondition,
not a certification. This matrix records the configurations verified for
the Polars-Bio 0.35.1 → 0.38.0 dependency upgrade (2026-12-18), together
with the M3.3f release-readiness evidence, and the ones that stay
deferred or unsupported.

## Matrix

| Configuration | Observed runtime architecture | Python | Installation method | Engines verified | Status | Evidence |
|---|---|---|---|---|---|---|
| **Linux x86_64** | `platform.system() = Linux`, `platform.machine() = x86_64`; installed wheel tags observed in M3.3f (Polars-Bio 0.35.1) `cp310-abi3-manylinux_2_17_x86_64` / `cp310-abi3-manylinux2014_x86_64` (polars-bio) and `cp312-cp312-manylinux_2_24_x86_64` / `cp312-cp312-manylinux_2_28_x86_64` (pybedtools, pysam). Polars-Bio 0.38.0 publishes `cp311-abi3-manylinux2014_x86_64.manylinux_2_17_x86_64` | 3.12.16 (CPython) | Local candidate wheel `annotater-0.1.0-py3-none-any.whl` installed into a clean venv without the `app` extra; `annotater[app]` installed separately for the app smoke | Bedtools (`bedtools v2.31.1`) and Polars-Bio 0.35.1 in the local M3.3f run; Polars-Bio 0.38.0 `packaging-contract` CI job passed on `ubuntu-latest` in PR #103 (run id `50398279396`, job id `155493804708`; wheel `polars_bio-0.38.0-cp311-abi3-manylinux2014_x86_64.manylinux_2_17_x86_64.whl`, runtime `machine: x86_64`) | **Verified** (executed 2026-12-18 in a container-emulated `linux/amd64` `python:3.12-slim` container on an Apple Silicon host; Polars-Bio 0.38.0 `packaging-contract` CI passed in PR #103, run id `50398279396`, job id `155493804708`) | `packaging_contract_smoke.py core`, `cli` (both engines + provenance) and `app` all passed outside the checkout against the M3.3f candidate wheel in a clean venv; the Polars-Bio 0.38.0 `packaging-contract` CI run passed in PR #103 (run id `50398279396`, job id `155493804708`; runtime `machine: x86_64`) |
| **macOS arm64 (Apple Silicon)** | `platform.system() = Darwin`, `platform.machine() = arm64` (Apple M1 Pro, Darwin 27.2.0); installed wheel tags `cp311-abi3-macosx_11_0_arm64` (polars-bio 0.38.0), `cp310-abi3-macosx_11_0_arm64` (datafusion 55.0.0) and `cp312-cp312-macosx_11_0_arm64` (pybedtools 0.12.1, pysam 0.24.1) | 3.12.13 (CPython) | Same local candidate wheel in a clean venv without the `app` extra; `annotater[app]` extra separately | Bedtools (`bedtools v2.31.1`) and Polars-Bio 0.38.0 | **Verified** (executed 2026-12-18 natively on the arm64 host; `packaging-contract` CI on `macos-latest` also passed with Polars-Bio 0.38.0 in PR #103, run id `50398279396`, job id `155493804574`; wheel `polars_bio-0.38.0-cp311-abi3-macosx_11_0_arm64.whl`, runtime `machine: arm64`) | `packaging_contract_smoke.py core`, `cli` (both engines + provenance with `runtime.engine_packages.polars-bio == "0.38.0"`) and `app` all passed outside the checkout against the 0.38.0 candidate wheel in a clean venv; PR #103 `packaging-contract` job on `macos-latest` passed (run id `50398279396`, job id `155493804574`; runtime `machine: arm64`) |
| **macOS x86_64 (Intel)** | Runtime record `machine: x86_64` from the smoke log on the standard GitHub-hosted Intel runner `macos-26-intel`; installed dependency wheel tags are recorded in the smoke log | 3.12 | Same wheel/clean-venv smoke | Bedtools and Polars-Bio (both engines; `cli` smoke runs both) | **Verified** (PR #101 `packaging-contract` job on `macos-26-intel` passed; run id `50374957280`, job id `155411331354`; runtime record `machine: x86_64`). PR #103 `packaging-contract` job on `macos-26-intel` passed with Polars-Bio 0.38.0 (run id `50398279396`, job id `155493804553`; wheel `polars_bio-0.38.0-cp311-abi3-macosx_10_12_x86_64.whl`, runtime `machine: x86_64`). | PR #101 `packaging-contract` workflow run/job logs; PR #103 `packaging-contract` job on `macos-26-intel` passed (run id `50398279396`, job id `155493804553`; runtime `machine: x86_64`); second matrix row in `.github/workflows/python-tests.yml`; smoke logs record the observed architecture |
| **Linux arm64** | `platform.system() = Linux`, `platform.machine() = aarch64`, `platform.release() = 7.0.14-linuxkit`; Debian GNU/Linux 13 (trixie), glibc 2.41; installed wheel tags `cp311-abi3-manylinux_2_28_aarch64` (polars-bio 0.38.0), `cp310-abi3-manylinux_2_28_aarch64` (datafusion 55.0.0), `cp312-cp312-manylinux_2_28_aarch64` (pyarrow 24.0.0) and `cp312-cp312-manylinux_2_24_aarch64` / `cp312-cp312-manylinux_2_28_aarch64` (pybedtools 0.12.1, pysam 0.24.1) | 3.12.16 (CPython) | Local candidate wheel `annotater-0.1.0-py3-none-any.whl` installed with binary-only `pip install` (`only-binary=:all:`) into a clean venv without the `app` extra (no source build); `pip install "<wheel>[app]"` in a separate clean venv for the app smoke. The container image is built from `uv.lock` by the arch-neutral `Dockerfile`. | Bedtools (`bedtools v2.31.1`) and Polars-Bio 0.38.0 | **Verified for installed-wheel CLI/core compatibility by local native-container evidence; the native arm64 container image built and passed all four Docker smokes locally and the native arm64 `docker-smoke` CI job passed in PR #103.** Executed 2026-12-18 in a native `linux/arm64` `python:3.12-slim` container on an Apple Silicon host (Apple M1 Pro). The application-extra import smoke also passed. The arm64 production image built natively (`docker build -t annotater:ci .`) and passed `docker_smoke.sh`, `docker_smoke_api.sh`, `offline_smoke.py` and `benchmark_engines.py` in its quick mode; the CI `docker-smoke` job passed on the native `ubuntu-24.04-arm` runner (PR #103 run id `50398279396`, job id `155493804590`; log contains `aarch64`/`arm64` architecture markers and `SMOKE PASS` / `API SMOKE PASS` / `OFFLINE SMOKE PASS`, parity verified). | `packaging_contract_smoke.py core`, `cli` (both engines + provenance with `runtime.engine_packages.polars-bio == "0.38.0"`) and `app` passed outside the checkout against the candidate wheel; binary-only `pip install` (`only-binary=:all:`) downloaded `polars_bio-0.38.0-cp311-abi3-manylinux_2_28_aarch64.whl` (binary wheels for all native dependencies); independent `sha256sum` matched the recorded input/output digests. Local native arm64 container image build + the four Docker smokes passed; PR #103 `docker-smoke` job on `ubuntu-24.04-arm` passed (run id `50398279396`, job id `155493804590`; log architecture markers `aarch64`, `SMOKE PASS` / `API SMOKE PASS` / `OFFLINE SMOKE PASS`). |
| **Windows x86_64** | Not verified | — | — | — | **Unsupported** in the first release: `pysam` (a `pybedtools` dependency) has no Windows wheels. | ADR 0001 platform policy |
| **Python 3.13 / 3.14** | n/a | 3.13, 3.14 | — | — | **Not verified.** `requires-python` remains `>=3.12,<3.15` (the exact pins can resolve), but no CI or installed-wheel verification covers these versions and the package classifiers claim **only Python 3.12**. | `pyproject.toml`; CI matrix Python 3.12 |

The Linux x86_64 verification was executed in a `linux/amd64` container on
an Apple Silicon host (container-emulated x86_64; Polars-Bio 0.35.1,
re-verified with Polars-Bio 0.38.0 by PR #103 CI run id `50398279396`
across the matrix). The macOS arm64 verification with Polars-Bio 0.38.0 ran
natively on the arm64 host. The Linux arm64 verification with Polars-Bio
0.38.0 ran natively in a `linux/arm64` container on the same Apple Silicon
host. The production `Dockerfile` is arch-neutral: a plain `docker build`
builds the host-native architecture (`linux/amd64` on x86_64 Linux,
`linux/arm64` on arm64 hosts). The arm64 production image built natively on
that host and passed the four Docker smokes locally; the `docker-smoke` CI
job passed on the native `ubuntu-24.04-arm` runner in PR #103 (run id
`50398279396`, job id `155493804590`; log architecture markers `aarch64`),
alongside `ubuntu-latest` `linux/amd64` (job id `155493804597`). For every
verified row the runtime architecture was recorded from the actual
executions (`platform.machine()` and the `WHEEL` metadata of the
pip-downloaded binary dependency wheels), not inferred from a runner label.
The local candidate wheel is pure Python (`py3-none-any`); the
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
- **PyPI:** **No AnnotateR package is published on PyPI.** A PyPI release
  and its distribution name/version are an open maintainer release-identity
  decision. The name `annotater` is currently occupied on PyPI by an
  unrelated project, so `pip install annotater`, `pipx install annotater`
  and `uv tool install annotater` would **not** install AnnotateR and must
  not be used. Once a release exists under its final distribution name,
  install it in an isolated environment (`pipx` / `uv tool` recommended
  because dependencies are exact-pinned) using that release's documented
  distribution name.

## Verification method and reproducibility

The `packaging-contract` CI job in `.github/workflows/python-tests.yml`
builds the wheel, installs it into a clean virtualenv **without** the
`app` extra, and runs the same `scripts/packaging_contract_smoke.py` modes
from outside the checkout with an empty `PYTHONPATH`; it installs the
`bedtools` binary on Linux and macOS so both engines are verified from the
installed wheel. PR #101 passed this job across the full matrix
(`ubuntu-latest`, `macos-latest`, `macos-26-intel`; Intel runtime record
`machine: x86_64`, run id `50374957280`, job id `155411331354`). PR #103
passed the job on the same matrix with Polars-Bio 0.38.0 (run id
`50398279396`; jobs `155493804708` `ubuntu-latest`, `155493804574`
`macos-latest`, `155493804553` `macos-26-intel`). The installed-wheel
matrix does not include a Linux arm64 runner; its row above records local
native-container verification only. The native arm64 **container image** is
covered separately by the `docker-smoke` CI job on `ubuntu-24.04-arm`
(passed in PR #103: run id `50398279396`, job id `155493804590`),
alongside `ubuntu-latest` for `linux/amd64` (job id `155493804597`). The
modes are:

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

The configured CI job installs the `bedtools` binary on Linux (apt-get)
and macOS (Homebrew), matching the test job, so the Bedtools engine is
verified from the installed wheel on each matrix runner when the CI runs.
Every smoke mode prints a `packaging-contract smoke: runtime {...}` line
with the observed system, machine, Python version and installed wheel
tags; that log line is the runtime-architecture record for the
configuration.
