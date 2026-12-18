# ADR 0002 — Shared internal load/serialize module used by the API and the future CLI

- **Status:** Approved with constraints (maintainer decision, 2026-12-18 — AnnotateR M3.3 design freeze)
- **Baseline:** `main` @ `aea1928b2d85016d009de85791d3a5996ea20742`
- **Context:** M3.3 CLI architecture; avoids a third copy of interface-layer logic
- **Related:** ADR 0001 (packaging), ADR 0003 (CLI contract)

## Decision

A **new internal module inside the scientific core** (working name
`streamlit_app/core/io_runs.py`; final name is an implementation detail)
becomes the single home for the interface-layer logic that the FastAPI
server and the future CLI both need. It exposes pure, framework-free
functions — no HTTP, no sessions, no Streamlit:

1. **Input loading:** detect format → parse → the custom/needs-mapping
   branch, custom column mapping (`map_columns`, optional strand column,
   the end-from-start single-base rule), the declared-coordinate-system
   default, and normalization via the existing `parse_and_normalize` /
   `normalize_intervals` (including the `source_coordinate_system`
   provenance attribute introduced with issue #68).
2. **Outcome serialization:** the matched/unmatched/all export filter and
   the CSV / TSV / XLSX / VCF byte serializers (VCF only for VCF queries,
   preserving the existing restriction and header restoration).

Logic that moves there today lives in the HTTP layer:
`api_server._detect_parse_and_normalize`, the mapping application inside
`apply_mapping`, `_declared_coordinate_system` and the `export_results`
serialization. The registry-XOR-assembly refusal is deliberately NOT
moved: it is request validation and stays in each interface layer
(argparse in the CLI, request validation in the API).

### Binding constraints

- **Internal, not public:** the module is NOT re-exported from
  `streamlit_app.core.__init__` and is not documented as a public Python
  API. The maintainer explicitly deferred any new public API (Level 2).
- **Mechanical refactor, separate increment:** `api_server.py` is
  refactored to call the module in **M3.3c, before any CLI code exists**
  (M3.3d). HTTP status codes, headers, sessions, revisions and cookies
  remain in `api_server.py`.
- **API parity verified first:** M3.3c's acceptance criterion is that the
  refactored server is observably identical to the current server
  (response bodies, status codes, export bytes) on the shared-core parity
  harness.
- **Legacy Streamlit untouched:** `streamlit_app/streamlit_app.py` keeps
  its own copy; it is a legacy generation and out of scope.
- **No scientific algorithm changes:** the module moves logic, it never
  redefines it. The end-from-start single-base rule is scientific/contract
  semantics that currently lives at the interface layer; moving it into
  the internal module is a relocation, not a semantics change, and must
  be covered by tests that pin the behavior both before and after the
  move.
- **Core silently preferring `registry` over `assembly` when both are
  given is not inherited:** the explicit refusal stays in the interface
  layer (argparse in the CLI, request validation in the API), which is
  the correct place for it — consistent with the enumeration above, which
  deliberately does not move it.

## Rationale

Without this module the CLI would keep a private third copy of the
loading and serialization logic (the Streamlit app and the API each have
theirs), and scientific parity would hold only as long as tests catch
drift. With it, parity holds **by construction** for the parts most likely
to diverge, and the parity harness (ADR 0003) verifies rather than
enforces it.

## Rejected alternatives

- **CLI imports `api_server` helpers:** rejected — it pulls FastAPI into
  the CLI process and breaks ADR 0001's import-cleanliness guarantee.
- **Private CLI copies of the logic:** rejected by the maintainer; parity
  would rest entirely on test vigilance (a third copy of
  previously-diverged logic).
- **New public API module:** rejected — explicitly deferred by the
  maintainer (no new public Python API in Level 2).

## Verification hooks

- M3.3c owns building the parity harness's core and API adapters, and
  captures the **pre-refactor server's observable behavior** (response
  bodies, status codes, export bytes on the ADR 0003 case matrix) as the
  baseline BEFORE the refactor; the refactored server must match that
  baseline exactly. Comparing the refactored API to the core alone could
  not catch an error shared by both. The CLI adapter is added in M3.3d
  and the full matrix completes in M3.3f; no CLI work starts before
  M3.3c passes.
- The packaging contract job (ADR 0001) asserts from M3.3d — when the
  CLI module exists — that importing it never imports `api_server` or the
  Streamlit app.
