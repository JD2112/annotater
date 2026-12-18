# CONTEXT.md — AnnotateR engineering context

Single-context domain diary for engineering agents: decisions that are not
obvious from the code alone. Product/scientific contract lives in
`SPEC.md`; this file records *why* things are the way they are.
Created 2026-12-18 during the M3.2 technical-debt cycle (issues #66, #68,
#69) after a development pause since 2026-10-31.

## Current state (2026-12-18)

- Baseline at cycle start: `main` @ `7b4539b6` (unchanged since 2026-10-31;
  no new commits, PRs, releases or tags since then).
- `0.1.0-rc4` GHCR image exists (digest
  `sha256:29de5267db07d4bc39419e9e4c475667b9d82cd12040a342f1798a86d555c6cc`)
  but the Git tag, GitHub Release and Zenodo DOI are deliberately NOT
  created; `CHANGELOG.md` marks RC4 "Unreleased (not published)".
- Documentation site: Zensical Classic 0.0.73 via GitHub Pages.
- Environment: Python 3.12 (uv-managed; Homebrew python@3.12 was removed by
  an upgrade, which broke the old venv — rebuild with
  `uv sync --frozen --extra dev --python 3.12`), exact pins in `uv.lock`.

## Decision: applied coordinate-system provenance is the parser's decision (#68)

Problem: `load_sample` reported the applied coordinate system by
re-deriving it from the `SAMPLE_DATASETS` catalog via
`coordinate_system_for`, separately from `parse_and_normalize`, which
actually decides (and applies) the system. The two agreed only by
coincidence; a parser change not mirrored in the reporting helper would
have made the UI's provenance lie about how the data was parsed.

Options considered (architecture consultation, recorded at
https://github.com/pyrevo/annotater/issues/68#issuecomment-7834662488):

- **A (chosen, maintainer-authorized):** `parse_and_normalize` writes the
  applied system into `result.attrs["source_coordinate_system"]`
  (unconditional overwrite; same channel as the existing
  `vcf_header_lines` precedent), and `load_sample` reads it with strict
  indexing — no catalog fallback, absence raises. One variable feeds both
  the conversion and the reported value, so they cannot drift.
- B (new public function returning `(df, system)`): rejected — new public
  API and a second provenance channel.
- C (private paired function): rejected — layering smell, still new API
  surface.

Key name is `source_coordinate_system`, not "applied_*": `attrs`
propagate onto derived frames whose own coordinates are canonical
0-based half-open; the key describes the *source* system the parse
applied, which is provenance, not the frame's coordinate model.

Regression-test strategy: patching `FORMAT_COORDINATE_SYSTEMS` or the
catalog is non-discriminating (both sides read the same inputs). The
discriminating mutation patches `streamlit_app.core.normalization.
coordinate_system_for` (the name the parser resolves at call time) and
asserts literal expected values for both the reported system and the
stored interval — parametrized over both sides (query and annotation).

Out of scope, recorded as follow-up: the legacy Streamlit app's
coordinate derivation (`streamlit_app/streamlit_app.py` ~:391) is a
cache-invalidation key with different semantics (`None` = the parse is
declaration-independent for authoritative extensions), not reported
provenance; binding it too would be a behavior change.

## Decision: mapping write-order test hardening (#66)

PR #90 hardened `tests/test_mapping_write_order.py`: the arrival-order
race tests no longer skip without the bedtools binary (the ordering
invariant never touches the engine; only the `/api/execute`-dependent
coordinate test keeps its engine gate), names/docstrings state exactly
which request parks, which commits, and which mechanism raises the 409
(when the mapping is the parked request, `apply_mapping`'s
replaced-entry identity guard fires *before* the arrival-order
supersession check), and the previously missing sample-load vs mapping
race is covered in both arrival directions. Known limitation: the
sample-load race covers the query side only (a mapping never writes the
annotation side).

## Environment gotchas

- Tests run against the worktree via the shared locked interpreter:
  `/Users/masvo/Documents/repo/annotater/.venv/bin/python -m pytest ...`
  from inside a worktree (`pytest.ini` sets `pythonpath = .`). Do NOT
  create per-worktree virtualenvs.
- The real-browser suite is opt-in (`ANNOTATER_BROWSER_TESTS=1`) and
  `playwright` is not part of the locked env; browser coverage comes from
  the CI `real-browser regression` job.
- `uv sync` without `--extra dev` omits pytest from the venv.

## Decision: M3.3 — CLI architecture and PyPI packaging (design freeze, 2026-12-18)

Maintainer-approved after an architecture consultation (The Oracle) and
a full design review. One PyPI distribution; scientific base install
plus a single `annotater[app]` extra; no engine extras in the first
release (polars-bio can become one later with no code change, pybedtools
needs a lazy-import core decision); no console entry point until the
CLI works (M3.3d). A shared INTERNAL core load/serialize module is
authorized (ADR 0002) so the API and CLI cannot drift — the API
refactor is its own increment before any CLI code. The CLI requires an
explicit `--engine` (no default, no fallback), refuses existing output
destinations without `--force`, rejects output/provenance paths aliasing
inputs (realpath, incl. symlinks) even with `--force`, prepares both
files before publishing either (restoring the pre-publish backup when rollback is needed), and documents (never overclaims) the
residual non-transactional window and the unretractable stdout bytes.
`--provenance run.json` is approved: a versioned JSON record + JSON
Schema recording actual (never hardcoded) versions, digests of the
bytes actually consumed and emitted, declared AND applied coordinate
systems, requested AND effective parameters, registry identity, and
statistics/warnings. Platform support is verified-support-only: Linux
x86_64 and macOS arm64 primary, macOS x86_64 conditional, linux-aarch64
and Windows deferred. PyPI name may be verified, never registered or
published without separate approval; the first PyPI version is
deliberately undecided to avoid a second version sequence ahead of the
RC4 release identity. Full contracts: `docs/adr/0001-0003`.
