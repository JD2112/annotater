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

## Decision: M3.3f — integration and release readiness (2026-12-18)

- **Compatibility matrix policy:** support claims are backed by executed
  installed-wheel verification, and the runtime architecture is recorded
  from the actual execution (`platform.machine()` plus the installed
  dependency wheels' `WHEEL` tags), never inferred from a runner label.
  The primary targets Linux x86_64 and macOS arm64 were verified with the
  local candidate wheel (clean venv, no `app` extra; both engines,
  including Bedtools with provenance) in this increment; the
  `packaging-contract` CI matrix adds the standard Intel runner
  `macos-26-intel` for the conditional macOS x86_64 candidate (its result
  is recorded by CI; not claimed as verified locally). Linux arm64 stays
  deferred (no `polars-bio` aarch64 wheel) and Windows x86_64 unsupported
  (`pysam` wheels). Python 3.12 is the only verified version; package
  classifiers claim only 3.12 while `requires-python` stays
  `>=3.12,<3.15`. Public matrix: `docs/cli/compatibility.md`.
- **PyPI name verification (2026-12-18, PyPI JSON API):** the intended
  distribution name `annotater` returns HTTP 200 — an **unrelated
  package exists**: Rufus Pollock (Open Knowledge Foundation), "Inline
  web annotation application and middleware using javascript and WSGI",
  releases 0.1 (2007-10-01) and 0.2 (2009-08-02), MIT. `annotator` also
  returns 200 (unrelated 2009–2015 package); `annotate-r`,
  `annotater-cli`, `pyannotater`, `gff-annotater` and
  `annotater_genomic` return 404. No registration, publication, rename
  or contact was performed. The `annotater` name collision and the
  release-identity options (GitHub tag/release, PyPI distribution
  name/version, GHCR image identity, Zenodo DOI, relationship to the
  published RC4 image `ghcr.io/pyrevo/annotater:0.1.0-rc4` from source
  `dac7f77` with digest
  `sha256:29de5267db07d4bc39419e9e4c475667b9d82cd12040a342f1798a86d555c6cc`,
  not tagged/released) are flagged in the M3.3f release-identity decision
  report/brief; an alternative distribution name would require changing
  distribution metadata and every `importlib.metadata.version("annotater")`
  lookup in `cli.py`/tests — a maintainer decision not implemented here.
- **Documentation/evidence:** public CLI manual (`docs/cli/overview.md`,
  `command-reference.md`, `provenance.md`, `compatibility.md`), README
  and navigation updates, shipped provenance schema referenced from the
  provenance page, and installed-wheel verification for both engines on
  Linux x86_64 and macOS arm64; candidate wheel/sdist inspection recorded
  in the M3.3f report (no publication).

## Decision: targeted Polars-Bio 0.35.1 → 0.38.0 upgrade (2026-12-18)

Maintainer-authorized targeted dependency upgrade (separate from the
closed M3.3; not reopened). `polars-bio` is pinned to exactly 0.38.0 to
obtain the official Linux aarch64 wheel
(`cp311-abi3-manylinux_2_28_aarch64`) and remove the Rust-from-source
barrier for Linux arm64. Resolver changes are minimal: `datafusion`
53.0.0 → 55.0.0 (0.38.0 requires `datafusion<56,>=55.0.0`),
`cloudpickle` 3.1.3 added (a `datafusion` dependency),
`polars-config-meta` 0.3.4 removed (no longer a `polars-bio` dependency);
all other pins unchanged. No production code or scientific semantics
changed: AnnotateR only calls `pb.overlap(...)` with explicit
columns/suffixes and per-frame 0-based metadata, and the 0.38.0 API
remains compatible (`overlap` signature and `config_meta.set` verified;
no containment primitive exists). The golden baseline tree hash is
unchanged and the scientific/parity suites pass against the 0.38.0 scratch
environment. Installed-wheel `core`/`cli`/`app` smokes pass on macOS arm64
and in a local native Linux arm64 container (Debian 13, glibc 2.41) using
binary wheels only; Linux arm64 is local container evidence, not CI
coverage. The compatibility matrix and provenance example are updated;
historical 0.35.1 notes in `docs/implementation-notes.md` are retained
with a minimal addendum. The production Docker image remains
`linux/amd64`.

## Decision: multi-architecture Docker image (2026-12-18)

Maintainer-authorized Docker multi-arch increment (no publication). The
`polars-bio` 0.38.0 aarch64 wheel removes the earlier dependency blocker,
and the frozen `uv.lock` resolves on both `linux/amd64` and `linux/arm64`
(aarch64 or pure-Python wheels). The `Dockerfile` is arch-neutral: the
runtime stage targets the build's requested platform (no fixed
`ARG PLATFORM`; a plain `docker build` is host-native) and the frontend
stage runs on `$BUILDPLATFORM` because `frontend/dist` is portable static
assets. CI `docker-smoke` is a native matrix on `ubuntu-latest`
(`linux/amd64`) and `ubuntu-24.04-arm` (`linux/arm64`), running the same
four smokes on each. `release-ghcr` is prepared to build and smoke each
architecture natively, push each by digest only, re-check tag absence, then
merge both into one multi-arch manifest under the same two immutable tags
(`<image_tag>` and `sha-<shortsha>`) after both arch smoke gates pass.
Nothing was pushed or published; the release workflow remains untested
until an authorized `workflow_dispatch` (previously published
`0.1.0-rc1`–`0.1.0-rc4` images remain `linux/amd64`). Local arm64 native
build and the four smokes passed; the amd64 cross-build was checked locally
(CI `ubuntu-latest` covers amd64 natively). CI evidence observed in PR #103
(run id `50398279396`): `docker-smoke` passed on native `ubuntu-latest`
(`linux/amd64`, job `155493804597`) and `ubuntu-24.04-arm` (`linux/arm64`,
job `155493804590`); `packaging-contract` passed with Polars-Bio 0.38.0 on
`ubuntu-latest` (job `155493804708`), `macos-latest` (job `155493804574`)
and `macos-26-intel` (job `155493804553`).

## Decision: v0.1.0 stable release (2026-12-18)

- **Maintainer authorization:** the maintainers authorized the stable
  `v0.1.0` release preparation and publication on 2026-12-18.
- **Gate decisions:** the "manual GUI acceptance" release gate is closed by
  maintainer authorization (2026-12-18) — recorded as maintainer
  authorization, not as third-party acceptance. No third-party or
  collaborator RC4 feedback is recorded in the repository or on GitHub. The
  final GUI polish gate is none.
- **RC4 disposition:** `0.1.0-rc4` is superseded by `v0.1.0` (maintainer
  decision 2026-12-18). It remains an image-only release candidate on GHCR
  and is never tagged, released or archived; its published image identity
  (`0.1.0-rc4`/`sha-dac7f77`, source commit
  `dac7f77d4ec83e1c76ee3ef1c63ba7e5e25f6dac`, digest
  `sha256:29de5267db07d4bc39419e9e4c475667b9d82cd12040a342f1798a86d555c6cc`)
  is preserved. Entries added on `main` after `dac7f77` (CLI, provenance,
  dependency upgrades, multi-arch container) are in `0.1.0`, not in the
  `0.1.0-rc4` image.
- **Publication scope:** authorized = GHCR multi-arch image (`linux/amd64` +
  `linux/arm64`, one manifest, tags `0.1.0` and `sha-<shortsha>`), git tag
  `v0.1.0`, non-prerelease GitHub Release (wheel/sdist built from the tagged
  source plus a checksum manifest), and Zenodo archival in the existing
  concept. **Not authorized** = PyPI publication and the PyPI distribution
  name (the name `annotater` is occupied by an unrelated project), and
  SciLifeLab Serve deployment (the public beta keeps running the
  Streamlit-generation `0.1.0-rc2`). No floating `latest` tag is published.
- **Frozen-commit rule (Oracle Option A):** the preparation PR is merged to
  `main` before publication, and its tree is the frozen release commit — the
  `v0.1.0` tag, GitHub Release source, Zenodo snapshot and Docker image
  source. Every statement in that tree must remain true in the tagged
  archive forever: publication identifiers (image digests, workflow run id,
  tag/release URLs, Zenodo version DOI, frozen short SHA, final test counts)
  are not written before publication. Pre/post-publication split: the
  preparation PR records only durable statements and the plan; a separate
  reviewed follow-up PR after publication records verified identifiers and
  updates `frontend/src/citation.js` (with its test), README, `docs/index.md`
  and the scientific contract "latest published" statements.
- **Citation metadata:** `CITATION.cff` now carries `version: "v0.1.0"` and
  `date-released: "2026-12-19"` (the effective UTC publication date chosen
  by the maintainers) and no DOI (`doi:`/`identifiers:` keys are absent): the
  deposit metadata must not claim its own not-yet-minted DOI. The
  release-specific Zenodo DOI is recorded in the repository release
  documentation and GitHub Release after publication.
- **Release workflow:** `release-ghcr` must be dispatched from `main` at the
  frozen commit with `image_tag: 0.1.0`; it builds and smokes each
  architecture natively, pushes each by digest, re-checks tag absence, and
  merges both into one multi-arch manifest.
- **Zenodo:** archival is automatic via the active GitHub–Zenodo release
  integration inside the existing concept (no manual duplicate deposit);
  the new version DOI is confirmed from the actual record after publication.
- **Serve:** SciLifeLab Serve deployment and post-deploy smoke (old release
  steps 8–9) are deferred and not authorized for v0.1.0.
