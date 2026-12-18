# ADR 0001 — Single PyPI distribution with a scientific base install and one application extra

- **Status:** Approved (maintainer decision, 2026-12-18 — AnnotateR M3.3 design freeze)
- **Baseline:** `main` @ `aea1928b2d85016d009de85791d3a5996ea20742`
- **Context:** M3.3 CLI architecture and PyPI packaging design
- **Supersedes:** none (first ADR; `docs/adr/` created with this record)

## Decision

AnnotateR ships as **one PyPI distribution, one package version, one wheel**.
The base install contains the CLI and the shared scientific core only; the
application (web) dependencies move into a single optional extra,
`annotater[app]`. No separate wrapper distribution, no dependency-group
substitution for extras, no engine-specific extras in the first release.

```text
pipx install annotater          # CLI + scientific stack (recommended path)
pip install "annotater[app]"   # + FastAPI server + legacy Streamlit app stack
```

### Dependency placement (every version unchanged)

- **Base runtime:** `pandas`, `numpy`, `polars`, `polars-bio`, `pybedtools`,
  `openpyxl`.
  - `openpyxl` stays in base: it is small, pure Python, and the CLI's XLSX
    export needs it; making it optional would create an "xlsx works in the
    app but not the CLI" gap.
  - `pybedtools` stays in base: `streamlit_app/core/annotator.py` imports it
    at module level; making it optional requires a core lazy-import change,
    which is out of scope for the first release.
  - `polars-bio` stays in base for the first release so both engines are
    always installed; it is already imported lazily and gated
    (`core/annotator.py`), so it *can* become an extra later with no code
    change. Recorded as a follow-up, not a change now.
- **Extra `app`:** `streamlit`, `plotly`, `fastapi`, `python-multipart`,
  `anyio` (only `api_server.py` / `api_registry.py` import anyio).
  One extra now: splitting `[app]` into finer extras later is additive and
  non-breaking; merging two extras later is breaking.
- **Extra `dev`:** gains a self-reference, `annotater[app]`, so development
  and CI environments still install everything the test suite imports.
- **Console entry point (`[project.scripts]`) is NOT added during the
  packaging increment (M3.3b).** It lands with the working CLI in M3.3d. A
  nonfunctional entry point must never be published.

### Dependency groups vs extras (PEP 735)

Dependency groups organize development environments only; they are not a
PyPI distribution mechanism. End-user installable feature sets use
`[project.optional-dependencies]` (extras) exclusively. The repository
keeps its existing dev-extra pattern; no PEP 735 groups are introduced by
this decision.

## Consequences (implementation increments)

When M3.3b implements this decision, the same increment must:

1. Update `pyproject.toml` dependency placement as above — **no version
   changes anywhere**.
2. Update `Dockerfile`: `uv export --frozen --no-dev --extra app`
   (keeps `--require-hashes` / `--no-deps`; the container-contract tests
   in `tests/test_container_contract.py` must stay green).
3. Update `scripts/export_requirements.sh` with `--extra app` so
   `requirements.txt` remains the full application set (the CI consistency
   check must stay green).
4. Re-lock `uv.lock`. **Acceptance check:** the lock diff may contain only
   annotater `requires-dist` / optional-dependency metadata changes and
   **zero package version changes**.
5. Add a CI "packaging contract" job: build the wheel, install it into a
   clean virtualenv **without** the `app` extra, and run a **core-only
   smoke** — import the scientific core and run one small annotation
   in-process; assert `streamlit`, `fastapi` and `anyio` are **not**
   importable. (In M3.3b there is deliberately no CLI module and no
   entry point; the job's CLI assertions — the console script runs, and
   the CLI module never imports `api_server` or the Streamlit app — are
   added in M3.3d.)
6. Configure `[tool.hatch.build.targets.sdist]` (currently absent: the
   sdist would ship tests, frontend, `site/`, benchmarks and audits).

## Platform support policy (verified support, not wheel availability)

Wheel availability is a precondition for support, not a certification of
it. Officially supported platforms are only those where installation and
execution have been verified:

| Platform | First-release stance |
|---|---|
| Linux x86_64 | **Primary validation target** |
| macOS arm64 (Apple Silicon) | **Primary validation target** |
| macOS x86_64 | Candidate; support conditional on verification |
| Linux aarch64 | Deferred (no `polars-bio` wheel; Rust sdist build required) |
| Windows | Not supported initially (`pysam`, a `pybedtools` dependency, has no Windows wheels) |

- The `bedtools` binary is an **external runtime dependency**, resolved at
  execution time (not import time); its supported version range is
  documented and recorded in the provenance record when that engine runs.
- Python: existing constraint `>=3.12,<3.15` unchanged; **3.12 is the only
  verified version** and PyPI metadata must say so explicitly.
- Exact-pinned scientific dependencies make co-installation into shared
  environments disruptive: `pipx install annotater` /
  `uv tool install annotater` is the documented primary install path. No
  pin is relaxed by this decision.

## Release identity (deferred, separate maintainer decision)

- PyPI name availability for `annotater` (and the `annotater` console
  script, including PyPI confusable-name rules vs `annotator`) may be
  **verified but not registered or published**.
- The first PyPI version identifier is **not decided** here. PyPI versions
  cannot be re-uploaded; publishing `0.1.0` would consume the final
  number before the RC4 application release. A coherent release identity
  across GitHub, PyPI, GHCR and Zenodo must be defined before any
  publication; this design introduces no second, independent version
  sequence.

## Rejected alternatives

- **Separate `annotater-cli` wrapper distribution:** there is no
  scientific-subset distribution for it to depend on; it would drag the
  whole web stack anyway, or force a two-distribution split with two
  version streams and the highest maintenance cost. No benefit over the
  chosen option.
- **Entry point without dependency split (status quo plus a script):**
  every CLI install would receive exact-pinned `streamlit`, `fastapi`,
  `starlette`, `pydantic`, `plotly` — making `annotater` impossible to
  co-install with almost anything else.
- **Engine-specific extras now** (`[bedtools]`, `[polars-bio]`): deferred
  by maintainer decision to keep the first increment small; feasible
  later without code change for `polars-bio`, and for `pybedtools` only
  after an explicit lazy-import core decision.
- **Renaming the package namespace:** rejected for now. Note, however,
  that the top-level import name `streamlit_app` is a **functional**
  (not cosmetic) collision risk in site-packages: any other distribution
  shipping the same top-level name would conflict. Recorded as a known
  risk; no rename proposed in M3.3.

## Verification hooks for later increments

- Packaging contract CI job (M3.3b) — wheel installed in a clean venv,
  no web imports, core-only smoke (the CLI assertions join in M3.3d).
- Wheel/sdist file-list inspection before any release (M3.3f).
- Container contract tests must remain green through the split.

## Addendum (2026-12-18) — Linux aarch64 status after the Polars-Bio 0.38.0 upgrade

The platform table above records the first-release stance at the time of the
decision. After the maintainer-authorized upgrade of the pinned `polars-bio`
from 0.35.1 to 0.38.0 (which publishes a `manylinux_2_28_aarch64` wheel), the
stated reason for deferring Linux aarch64 no longer applies: the pinned
scientific dependency set installs from binary wheels on Linux aarch64 and the
installed-wheel CLI/core smoke (both engines + provenance) was verified in a
native Linux aarch64 container. The current verified/deferred/supported matrix
and its evidence classification (at the time of this addendum: local
native-container evidence, not CI coverage; no aarch64 container image built) live in
`docs/cli/compatibility.md`. This addendum supersedes only the Linux aarch64
row's reason and status; the rest of the decision stands. A later multi-architecture Docker increment builds a native arm64 image (verified locally with the container smokes) and configures a native arm64 `docker-smoke` CI row; see `docs/deployment.md` and `docs/cli/compatibility.md` for the current state.
