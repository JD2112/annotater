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
| **Linux x86_64** | `platform.system() = Linux`, `platform.machine() = x86_64`; installed wheel tags observed in M3.3f (Polars-Bio 0.35.1) `cp310-abi3-manylinux_2_17_x86_64` / `cp310-abi3-manylinux2014_x86_64` (polars-bio) and `cp312-cp312-manylinux_2_24_x86_64` / `cp312-cp312-manylinux_2_28_x86_64` (pybedtools, pysam). Polars-Bio 0.38.0 publishes `cp311-abi3-manylinux2014_x86_64.manylinux_2_17_x86_64` | 3.12.16 (CPython) | Local candidate wheel `annotater-0.1.0-py3-none-any.whl` installed into a clean venv without the `app` extra; `annotater[app]` installed separately for the app smoke | Bedtools (`bedtools v2.31.1`) and Polars-Bio 0.35.1 in the local M3.3f run; this PR's `packaging-contract` CI job re-verifies the row with Polars-Bio 0.38.0 on `ubuntu-latest` (result not yet observed in this worktree) | **Verified** (executed 2026-12-18 in a container-emulated `linux/amd64` `python:3.12-slim` container on an Apple Silicon host; local Polars-Bio 0.38.0 validation on this architecture is delegated to this PR's CI re-run) | `packaging_contract_smoke.py core`, `cli` (both engines + provenance) and `app` all passed outside the checkout against the M3.3f candidate wheel in a clean venv; the Polars-Bio 0.38.0 CI re-run is configured in this PR |
| **macOS arm64 (Apple Silicon)** | `platform.system() = Darwin`, `platform.machine() = arm64` (Apple M1 Pro, Darwin 27.2.0); installed wheel tags `cp311-abi3-macosx_11_0_arm64` (polars-bio 0.38.0), `cp310-abi3-macosx_11_0_arm64` (datafusion 55.0.0) and `cp312-cp312-macosx_11_0_arm64` (pybedtools 0.12.1, pysam 0.24.1) | 3.12.13 (CPython) | Same local candidate wheel in a clean venv without the `app` extra; `annotater[app]` extra separately | Bedtools (`bedtools v2.31.1`) and Polars-Bio 0.38.0 | **Verified** (executed 2026-12-18 natively on the arm64 host) | `packaging_contract_smoke.py core`, `cli` (both engines + provenance with `runtime.engine_packages.polars-bio == "0.38.0"`) and `app` all passed outside the checkout against the 0.38.0 candidate wheel in a clean venv |
| **macOS x86_64 (Intel)** | Runtime record `machine: x86_64` from the smoke log on the standard GitHub-hosted Intel runner `macos-26-intel`; installed dependency wheel tags are recorded in the smoke log | 3.12 | Same wheel/clean-venv smoke | Bedtools and Polars-Bio (both engines; `cli` smoke runs both) | **Verified** (PR #101 `packaging-contract` job on `macos-26-intel` passed; run id `50374957280`, job id `155411331354`; runtime record `machine: x86_64`). This PR's CI re-verifies the row with Polars-Bio 0.38.0 (result not yet observed in this worktree). | PR #101 `packaging-contract` workflow run/job logs; second matrix row in `.github/workflows/python-tests.yml`; smoke logs record the observed architecture |
| **Linux arm64** | `platform.system() = Linux`, `platform.machine() = aarch64`, `platform.release() = 7.0.14-linuxkit`; Debian GNU/Linux 13 (trixie), glibc 2.41; installed wheel tags `cp311-abi3-manylinux_2_28_aarch64` (polars-bio 0.38.0), `cp310-abi3-manylinux_2_28_aarch64` (datafusion 55.0.0), `cp312-cp312-manylinux_2_28_aarch64` (pyarrow 24.0.0) and `cp312-cp312-manylinux_2_24_aarch64` / `cp312-cp312-manylinux_2_28_aarch64` (pybedtools 0.12.1, pysam 0.24.1) | 3.12.16 (CPython) | Local candidate wheel `annotater-0.1.0-py3-none-any.whl` installed with binary-only `pip install` (`only-binary=:all:`) into a clean venv without the `app` extra (no source build); `pip install "<wheel>[app]"` in a separate clean venv for the app smoke. The container image is built from `uv.lock` by the arch-neutral `Dockerfile`. | Bedtools (`bedtools v2.31.1`) and Polars-Bio 0.38.0 | **Verified for installed-wheel CLI/core compatibility by local native-container evidence; the native arm64 container image built and passed all four Docker smokes locally; native arm64 CI is configured, first run pending.** Executed 2026-12-18 in a native `linux/arm64` `python:3.12-slim` container on an Apple Silicon host (Apple M1 Pro). The application-extra import smoke also passed. The arm64 production image built natively (`docker build -t annotater:ci .`) and passed `docker_smoke.sh`, `docker_smoke_api.sh`, `offline_smoke.py` and `benchmark_engines.py --quick`; the CI `docker-smoke` job is configured with a native `ubuntu-24.04-arm` runner (result not yet observed in this worktree). | `packaging_contract_smoke.py core`, `cli` (both engines + provenance with `runtime.engine_packages.polars-bio == "0.38.0"`) and `app` passed outside the checkout against the candidate wheel; binary-only `pip install` (`only-binary=:all:`) downloaded `polars_bio-0.38.0-cp311-abi3-manylinux_2_28_aarch64.whl` (binary wheels for all native dependencies); independent `sha256sum` matched the recorded input/output digests. Local native arm64 container image build + the four Docker smokes passed; CI `docker-smoke` arm64 row configured on `ubuntu-24.04-arm` (first CI run pending). |
| **Windows x86_64** | Not verified | — | — | — | **Unsupported** in the first release: `pysam` (a `pybedtools` dependency) has no Windows wheels. | ADR 0001 platform policy |
| **Python 3.13 / 3.14** | n/a | 3.13, 3.14 | — | — | **Not verified.** `requires-python` remains `>=3.12,<3.15` (the exact pins can resolve), but no CI or installed-wheel verification covers these versions and the package classifiers claim **only Python 3.12**. | `pyproject.toml`; CI matrix Python 3.12 |

The Linux x86_64 verification was executed in a `linux/amd64` container on
an Apple Silicon host (container-emulated x86_64; Polars-Bio 0.35.1,
re-run by this PR's CI for 0.38.0). The macOS arm64 verification with
Polars-Bio 0.38.0 ran natively on the arm64 host. The Linux arm64
verification with Polars-Bio 0.38.0 ran natively in a `linux/arm64`
container on the same Apple Silicon host. The production `Dockerfile` is
arch-neutral: a plain `docker build` builds the host-native architecture
(`linux/amd64` on x86_64 Linux, `linux/arm64` on arm64 hosts). The arm64
production image built natively on that host and passed the four Docker
smokes locally; the `docker-smoke` CI job is configured with a native
`ubuntu-24.04-arm` runner (first CI run pending at the time of writing).
For every verified row the runtime architecture was recorded from the
actual executions (`platform.machine()` and the `WHEEL` metadata of the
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
`machine: x86_64`, run id `50374957280`, job id `155411331354`). The
Polars-Bio 0.38.0 upgrade re-runs the job on the same matrix; **its result
is not yet observed in this worktree and is not presented as evidence
above.** The installed-wheel matrix does not include a Linux arm64 runner;
its row above records local native-container verification only. The native
arm64 **container image** is covered separately by the `docker-smoke` CI
job on `ubuntu-24.04-arm` (configured in this increment, first run pending
at time of writing), alongside `ubuntu-latest` for `linux/amd64`. The modes
are:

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
