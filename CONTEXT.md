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
  release-specific Zenodo DOI will be recorded in the repository release
  documentation on `main` after publication.
- **Release workflow:** `release-ghcr` must be dispatched from `main` at the
  frozen commit with `image_tag: 0.1.0`; it builds and smokes each
  architecture natively, pushes each by digest, re-checks tag absence, and
  merges both into one multi-arch manifest.
- **Zenodo:** archival is automatic via the active GitHub–Zenodo release
  integration inside the existing concept (no manual duplicate deposit);
  the new version DOI is confirmed from the actual record after publication.
- **Serve:** SciLifeLab Serve deployment and post-deploy smoke (old release
  steps 8–9) are deferred and not authorized for v0.1.0.

## Record: v0.1.0 published (2026-12-19)

The maintainer-authorized v0.1.0 stable release was published from the
frozen release commit (merge PR #104), and its verified identifiers were
recorded in `docs/release-plan-0.1.0.md` by the post-publication follow-up
on `main`:

- **Frozen release commit / tag:** `5ec39ef864998119ef569faaaec673ceff8a1a51`;
  annotated tag `v0.1.0` object
  `8554c4442318c4dfc884ef7158b59d773bbcce67` points at it
  (`refs/tags/v0.1.0^{}` = `5ec39ef...`).
- **GHCR multi-arch image** (published 2026-12-19 UTC; `release-ghcr`
  workflow run
  [50448585803](https://github.com/pyrevo/annotater/actions/runs/50448585803);
  jobs preflight `155661306896`, build `linux/arm64` native `155661442358`
  on `ubuntu-24.04-arm`, build `linux/amd64` native `155661442390` on
  `ubuntu-latest`, publish `155662158391`): tags
  `ghcr.io/pyrevo/annotater:0.1.0` and
  `ghcr.io/pyrevo/annotater:sha-5ec39ef`; multi-arch manifest index
  digest `sha256:c8664c54260f3166f1dce4bf63f4f4407f8a9c1bb2bdafd985e8059c23aa5702`
  (`application/vnd.oci.image.index.v1+json`); `linux/amd64` image digest
  `sha256:68d4b12c785e9cc1b2dd8c434390a3321c13a5e4d87a007e21021b5eedb1abea`;
  `linux/arm64` image digest `sha256:62dd5370170eab5d79293e6e638ae5f56cdb3fb8753d4cc4783c07ac5d671598`.
  Index and image OCI labels/annotations carry
  `org.opencontainers.image.revision = 5ec39ef864998119ef569faaaec673ceff8a1a51`,
  `org.opencontainers.image.version = 0.1.0`, source
  `https://github.com/pyrevo/annotater`, BSD-3-Clause, title AnnotateR.
  No `latest` tag exists (404). Anonymous pull on Apple M1 Pro selected
  `linux/arm64` automatically without forcing platform; verified `aarch64`,
  `polars_bio 0.38.0`, `bedtools v2.31.1`; `docker_smoke.sh` SMOKE PASS
  (both engines parity), `docker_smoke_api.sh` API SMOKE PASS (bedtools +
  polars-bio execute, VCF export, sessions, mapping, revision binding),
  `offline_smoke.py` OFFLINE SMOKE PASS, `benchmark_engines.py --quick`
  exit 0; default container `/health` → `{"status":"ok","version":"0.1.0"}`,
  UI `<title>AnnotateR</title>`.
- **GitHub Release** (non-prerelease, published 2026-12-19T05:34:22Z,
  release id `488809420`):
  <https://github.com/pyrevo/annotater/releases/tag/v0.1.0>; assets
  `annotater-0.1.0-py3-none-any.whl` (2 419 556 B, SHA-256
  `b18dad7d0da2a102509ac80f46218a455e79282c2595dc0c9c38463659fb75d5`),
  `annotater-0.1.0.tar.gz` (3 488 548 B, SHA-256
  `c6e5f957470175ff9c6c563c2a6e589cc3f6c2db3b5ae73f18281553cd28440c`),
  `SHA256SUMS` (188 B).
- **Zenodo:** new version record id `25406141`
  (<https://zenodo.org/records/25406141>), version DOI
  `10.5281/zenodo.25406141`, version `v0.1.0`, publication_date
  `2026-12-19`, file `pyrevo/annotater-v0.1.0.zip`, creators Das (ORCID
  `0000-0002-5649-4658`) / Volpe in order, license BSD-3-Clause, keywords
  genomics/interval annotation/bedtools/polars-bio/command-line
  interface/web application. Concept DOI `10.5281/zenodo.23415801`
  (conceptrecid `23415801`) now resolves to
  <https://zenodo.org/records/25406141>; the RC3 record `23415802` is
  untouched.
- **Post-merge CI on the frozen commit:** `python-tests` run `50416023799`
  (11/11 jobs success + `ci-gate`; pytest 5328 passed, 35 skipped,
  2 warnings on `ubuntu-latest` and `macos-latest`; `packaging-contract`
  0.38.0 on the three runners; `docker-smoke` native `linux/amd64` +
  `linux/arm64`); `docs` run `50416023738` success.
- **Follow-up applied:** `frontend/src/citation.js` and its test now use
  version `v0.1.0` and version DOI `10.5281/zenodo.25406141` (Concept DOI
  unchanged); README, `QUICKSTART.md`, `docs/index.md`,
  `docs/limitations.md`, `docs/deployment.md`,
  `docs/technical/scientific-contract.md` and `docs/release-plan-0.1.0.md`
  record the verified publication; `CITATION.cff` and `CHANGELOG.md` were
  unchanged. No PyPI publication, no SciLifeLab Serve deployment, no
  `latest` tag; RC1–RC4 records and digests preserved.

## Record: post-release documentation and adoption pass (2026-12-19)

Maintainer-authorized post-release editorial pass (issues #106 visual
assets, #107 entry points; PR #108 merged as `bbd6e63`, base `7181e93`).
No production code, scientific content, dependencies, release version,
`mkdocs.yml` or published v0.1.0 artifacts changed; no new tag or release.

- **Visual assets** captured from the published image
  `ghcr.io/pyrevo/annotater:0.1.0` (digest
  `sha256:c8664c54260f3166f1dce4bf63f4f4407f8a9c1bb2bdafd985e8059c23aa5702`)
  with only the bundled `data/examples/example_coordinates.bed` and
  `data/examples/example_annotations.gff3` (Playwright 1.64.0/Chromium,
  viewport 1280x800): `docs/assets/screenshots/demo.gif` (3 879 970 B,
  1080x676, 258 frames, 25.8 s: upload -> engine/operation switch -> run
  -> results/charts/gene list -> CSV download), `upload.png` (122 812 B,
  1280x800), `results.png` (156 080 B, 1280x800).
- **Entry points rewritten around the stable release:** `README.md`
  (release + DOI badges, GIF, published Docker Web UI route, GitHub
  Release wheel in a Python 3.12 venv, explicit `pip install annotater`
  warning, CLI `--provenance run.json` example; legacy rc3 and release
  identities moved under "Release history and development"),
  `QUICKSTART.md`, `docs/index.md`,
  `docs/getting-started/quick-start.md` (Step 0 + `raw/v0.1.0` example
  links), `docs/cli/overview.md`, `docs/deployment.md` (published-image
  `docker run` example). `tests/test_chromosome_docs.py` asset guard
  replaced by an exact allow-list of the three authorized files.
- **GitHub repository metadata updated:** description, homepage
  `https://pyrevo.github.io/annotater/`, topics bedtools/bioinformatics/
  cli/genome-annotation/genomic-intervals/genomics/polars-bio/
  reproducible-research/scientific-software.
- **Verified:** Smith APPROVED (4 MINOR accepted by maintainer, no
  action); contracts 370 passed / 7 skipped (Playwright overlay: 173
  passed, 0 skipped); `zensical build --clean --strict` no issues;
  published image `/health` = `{"status":"ok","version":"0.1.0"}` and no
  CLI inside the image; clean Python 3.12.13 venv + release wheel ->
  `annotater 0.1.0`, README CLI example exit 0 (6 rows, `run.json`
  schema `annotater-run-record/1`).
- **CI:** pre-merge run `50461086188` 11/11 + `ci-gate` on `59446bb`,
  docs run `50461086161` build pass (deploy skipped on PR); post-merge
  `python-tests` run `50461691022` 11/11 + `ci-gate`, `docs` run
  `50461691033` build + deploy success. Public README images and the
  deployed homepage/quick-start pages verified live (GIF/PNG HTTP 200).
- **Cleanup:** worktree and three agents archived; branch
  `docs/post-release-adoption` preserved (local and origin); scratch and
  the local `ghcr.io/pyrevo/annotater:0.1.0` copy removed. PyPI remains
  unpublished; Serve beta unchanged (`0.1.0-rc2`); Windows unchanged.

## Record: independent scientific maturity assessment received (2026-12-19)

External, independent read-only assessment of the v0.1.0 scientific maturity
(frozen commit `5ec39ef864998119ef569faaaec673ceff8a1a51`, `main` examined
`bbd6e6391560bcbd302d0c818e379fb2ba199e7f`), received 2026-12-19. Record
only: no code, documentation page, issue, PR, release, artifact or
deployment was changed, and no finding has been reproduced or acted on.

- **Method (as reported by the assessor):** targeted critical review of the
  release tag/tree, shared core, parsers, normalization, chromosome registry,
  engine adapters, CLI/API, CLI provenance schema, oracle/parity/interface
  tests, benchmark harness and docs, packaging/Docker/CI, ADRs and selected
  history; targeted literature and author-guideline scan (not a systematic
  review); two minimal in-memory checks of parser helper functions. The full
  application, test suite, containers and benchmarks were not executed
  independently.
- **Qualitative scores (assessor's own scale, not probabilities):**
  engineering maturity 8/10, scientific correctness evidence 7/10,
  scientific novelty 3/10, practical scientific usefulness 7/10,
  reproducibility 7/10, experimental completeness 3/10, documentation and
  accessibility 8/10, manuscript-submission readiness 3/10. Verdict:
  publishable in principle as scientific software, but the evidence does not
  yet justify submission; the added value of the integration relative to
  UROPA, Galaxy, annotatr, bioframe, GenomicRanges and other predecessors is
  not yet demonstrated. Conditional first target: Bioinformatics Advances
  Application Note; BMC Bioinformatics as second option; Bioinformatics as
  a more ambitious target.
- **Reported findings (unverified here):**
  1. `streamlit_app/core/parsers.py::_extract_attribute` matches attribute
     keys as substrings: `previous_gene_id=OLD1;gene_id=NEW1` yields `OLD1`
     for `gene_id`. Localised metadata-fidelity defect, not a coordinate
     defect; shared by both engines, so parity is unaffected.
  2. `VCFParser._info_end` accepts malformed values (`END=200garbage`,
     `END=200.5` -> `200`); malformed-input validation scope only.
  3. `docs/references.md` states that `bedtools closest` returns a single
     feature by default; the documented default is `-t all`. Documentation
     inaccuracy, not a code defect.
  4. Interpretation limits: `closest` runs one shared kernel (parity shows
     path consistency, not two independent nearest algorithms); parsers and
     filters are shared, so upstream errors propagate identically; the
     historical benchmark numbers (2026-09-25, polars-bio 0.35.1, baseline
     `aec841d`, no raw CSV, `RUSAGE_SELF` memory) are not a publishable
     benchmark for v0.1.0; full provenance is CLI-only; chromosome mapping
     resolves aliases and is not liftover; no user study; no out-of-core
     claim for the reviewed path.
- **Maintainer decision:** take note only; functional development remains
  frozen for v0.1.0. No code change, issue, PR, experiment or release is
  opened from this assessment. The next phase is scientific: a dedicated
  Research Gap / Scientific Opportunity analysis (follow-up to the
  independent assessor), then, only if a defensible contribution emerges, a
  scoped correctness patch cycle and an exploratory scientific pilot;
  journal selection is deferred until results exist.
- **State:** `main` = `42d08b51ce0a95babeb55cda335e8a750faa6762` (PR #109);
  nothing in flight. PyPI remains unpublished; Serve beta unchanged
  (`0.1.0-rc2`); Windows unchanged; v0.1.0 artifacts and tag untouched.

## Record: research gap analysis and scientific direction decision (2026-12-19)

Follow-up independent read-only analysis (Research Gap and Scientific
Opportunity Analysis) received 2026-12-19 for the v0.1.0 baseline
(`5ec39ef864998119ef569faaaec673ceff8a1a51`; `main` examined `42d08b5`,
core unchanged). Record only: no code, documentation page, issue, PR,
release, artifact or deployment changed.

- **Verdict reported:** the problem documented in the literature is real
  (annotation choices change region-gene associations, candidate lists and
  downstream results), but no general tooling void exists for explicit
  semantics, coordinate handling, chromosome naming or reproducibility.
  "Solving genomic annotation inconsistency" is too broad; "semantic
  contracts / interchangeable backends / reproducible workflows" has direct
  prior art (bioframe, bedr, plyranges, valr, UROPA, Galaxy). The suggested
  remaining opportunity is a controlled study of the causes and consequences
  of discordance (AnnotateR as verifiable path) - a methodological project,
  not a software paper; no broad research gap already filled by current
  AnnotateR capabilities was identified.
- **Documented prior art cited:** UROPA paper (~25% of H3K36me3 peaks change
  assigned gene between TSS and gene-centre annotation); RGmatch (739 of
  2,592 ChIP-seq regions produced associations absent from HOMER/CisGenome,
  731 due to multi-gene association); FALDO and typesafe coordinate systems
  (0/1-based risk, no prevalence measurement); Kanduri 2017 (~23% of queried
  GEO records lacked explicit build); refget Sequence Collections 2026
  (60 human / 36 mouse references compared); ANNOVAR/SnpEff/VEP comparison
  on >40M SNPs and 204 colorectal-cancer SNPs (pathway-level changes); LOLA
  region-universe study (623 ChIP-seq database files, 30 queries); ABC model
  (nearest expressed gene 47% precision / 37% recall for 3,500+ candidate
  enhancer-gene links); UROPA code (`0c7da91`: version/config JSON, chr
  prefix handling, multiple candidate preservation, `allhits`, `internals`,
  strand handling, priorities); Galaxy (RO-Crate/BioComputeObjects export);
  valr (RMarkdown/Shiny).
- **Maintainer assessment:** the second assessment is more concerning than
  the first because it shows substantial prior art for several claimed
  contributions and a closer competitor (UROPA) than assumed; responsibility
  acknowledged. The suggestion to reframe the work as a general
  methodological study of annotation discordance is not accepted
  automatically, since the objective was publishing AnnotateR itself as
  scientific software. One comparative dimension remains unexplored:
  competitors' code, literature and documentation were inspected but the
  products were not actually used, and web-service availability was not
  verified.
- **Three paths considered:** (A) software paper - demonstrate a meaningful
  practical/scientific benefit of AnnotateR versus competitors through
  operational comparison, a real case and validation (continues the original
  objective); (B) methodological paper on causes/consequences of annotation
  discordance with AnnotateR as an experimental platform (changes the
  project); (C) research software publication (e.g. JOSS), a different
  editorial objective. Decision deferred until path A is reasonably
  exhausted; B and C are not chosen now.
- **Next step (maintainer):** a third focused pass with the independent
  assessor, a read-only Competitive Product Equivalence Assessment of the
  3-5 closest real products (availability/maintenance, installation,
  formats, column mappings, interval operations, coordinate handling,
  chromosome/assembly registries, GUI, CLI, backends, metadata preservation,
  export, provenance, reproducibility, audience), distinguishing native
  capabilities from those requiring extra libraries, scripting, external
  preprocessing or a separate platform; plus recent integration/usability
  workflow papers and six direct questions (redundancy, closest equivalent,
  defensible integrated contribution, smallest real-world comparison, journal
  credibility, continue/change/stop). No development until that result is in.
- **State:** `main` = `63f720f88df3a31adfb4b7c892d6930004dee7dc` (PR #110);
  no code, issue, PR, experiment or release opened from this assessment;
  functional freeze of v0.1.0 continues. PyPI remains unpublished; Serve
  beta unchanged (`0.1.0-rc2`); Windows unchanged; v0.1.0 artifacts and tag
  untouched.

## Record: competitive product equivalence assessment and strategic transition (2026-12-19)

Third independent read-only assessment (Competitive Product Equivalence
Assessment, 2026-12-19) for the v0.1.0 baseline
(`5ec39ef864998119ef569faaaec673ceff8a1a51`; `main` examined `63f720f`).
Record only at this point: no code, documentation page, issue, PR,
release, artifact or deployment changed by the assessment.

- **Verdict reported:** continue pursuing a software paper centred on
  AnnotateR, conditioned on a small real-world comparison showing the value
  of its integration. No complete equivalent of AnnotateR's integrated
  product profile was found in the limited assessment; this does not
  establish uniqueness or superiority. AnnotateR is broadly substitutable
  for common tasks, especially by Galaxy; UCSC Data Integrator (overlap with
  metadata), UROPA (anchor/priority biology) and AnnotateGenomicRegions
  (custom-annotation GUI predecessor) are the other close products. The
  assessment inspected code, documentation and literature but did not
  install or execute any product.
- **Defensible integrated contribution (to demonstrate):** a dedicated
  genomic-interval annotation application integrating heterogeneous format
  ingestion, explicit normalization, operations under a shared contract,
  graphical analysis and CLI execution, with metadata preservation and
  structured CLI provenance. The practical benefit for a defined audience
  (researchers enriching heterogeneous genomic tables with own or reference
  annotations, moving between interactive exploration and automated analysis)
  is plausible but not yet demonstrated. Prior art cited: bioframe, bedr,
  plyranges, valr, UROPA, RGmatch, Galaxy, UCSC, FALDO, GenomeInfoDb,
  refget, annotatr. Recent integration/software precedents cited: BLIT
  (Bioinformatics Advances 2026), Methylmap (BMC Bioinformatics 2025),
  Galaxy Labs Engine (GigaScience 2026), bioframe (Bioinformatics 2024).
- **Minimal comparison proposed:** one real use case (epigenetic candidate,
  e.g. differentially methylated regions with effect size/p-value columns
  and heterogeneous annotations); task 1 initial annotation; task 2 handoff
  and rerun; control with already harmonized BED; Galaxy as indispensable
  comparator plus one of UCSC Data Integrator or UROPA; independently
  established expected results; measures: output correctness, metadata
  integrity, transformations needed, transparency, rerun, active effort.
  Journal candidates deferred until evidence exists; Bioinformatics
  Advances Application Note is the current natural conditional target.
- **Maintainer decision (GO conditional software paper):** no fourth
  theoretical assessment; the next investment is the correctness patch and
  then field evidence. Two parallel tracks:
  - **Track A - Engineering maintenance and distribution** (Massimiliano):
    A1 scientific correctness maintenance (ACTIVE; current scope F1-F4),
    A2 corrected patch release (PLANNED; provisional `v0.1.1`; separate
    authorization), A3 Windows Docker validation (PENDING), A4 PyPI
    distribution identity (PENDING external; contact with the owner of the
    unrelated PyPI project), A5 SciLifeLab Serve stable deployment (PENDING
    coordination).
  - **Track B - Scientific publication** (Jyotirmoy leads manuscript, joint
    scientific decisions): B1 scientific narrative and use case (ACTIVE
    planning), B2 comparative scientific pilot (PLANNED), B3 scientific
    decision gate (PLANNED; go/no-go on the pilot), B4 publication-grade
    experiments (CONDITIONAL), B5 manuscript and journal selection
    (PLANNING).
- **Authorized now:** dedicated branch/worktree from verified current main,
  reproduction of F1-F3, targeted corrections, narrow scientific claim
  corrections, regression tests, roadmap reconciliation (PLAN.md and
  CONTEXT.md), independent Agent Smith review, one focused PR; stop before
  merge. Not authorized: new features/engines/refactors/dependency
  upgrades, patch release, PyPI, Serve deployment, publication experiments,
  platform expansion, autonomous merging. v0.1.0 artifacts, tag, GHCR image
  and Zenodo record remain immutable.
- **Findings to correct (reported by the assessments; to reproduce):**
  F1 `GFFParser._extract_attribute` key boundary (reproduced locally at
  `0fbc818`: `previous_gene_id=OLD1;gene_id=NEW1` -> `gene_id` = `OLD1`, and
  the GTF path shows the same suffix match); F2
  `VCFParser._info_end` accepts malformed explicit values (reproduced:
  `END=200garbage` -> 200, `END=200.5` -> 200, `END=bad` -> None) - policy
  for malformed explicit END requires maintainer decision before changing
  user-visible failure behaviour; F3 `docs/references.md` line 23 wrongly
  says bedtools `closest` returns one feature by default (official docs and
  bedtools 2.31.1: default `-t all`); F4 narrow inspection of scientific
  claims (engine independence, shared closest, GUI vs CLI provenance,
  historical benchmark versions, naming vs assembly/liftover).
- **State:** `main` = `0fbc818cdd1097d6e609d1b18f1ae107d2191b15`; no open
  issues or PRs; CI green on main; single worktree. PyPI remains
  unpublished; Serve beta unchanged (`0.1.0-rc2`); Windows unchanged.

## Record: roadmap reconciliation — Track A/B workstreams and correctness patch start (2026-12-19)

Decision recorded (after three independent assessments): GO conditional
software paper; two parallel tracks (Track A — engineering maintenance
and distribution, led by Massimiliano; Track B — scientific publication,
manuscript led by Jyotirmoy, joint scientific decisions); no new
functional engineering milestone is planned; no new features will be
added to manufacture novelty. Full assessment context and authorization
scope: see `## Record: competitive product equivalence assessment and
strategic transition (2026-12-19)`.

Workstreams (same labels and statuses as `PLAN.md`):

- **A1 — Scientific correctness maintenance — Status: ACTIVE.** Scope
  F1–F4; exit: confirmed defects corrected, regression evidence,
  independent reviewer approval, green CI, maintainer acceptance.
- **A2 — Corrected patch release — Status: PLANNED.** Depends on A1;
  frozen, identifiable scientific baseline for the publication
  experiments; provisional `v0.1.1`; publication requires separate
  authorization.
- **A3 — Windows Docker validation — Status: PENDING.** Container
  deployment validation of the published Linux AMD64 container using
  Docker Desktop on an actual Windows machine when available; not native
  Windows Python support; no Windows-native support or new CI jobs.
- **A4 — PyPI distribution identity — Status: PENDING EXTERNAL
  DEPENDENCY.** The existing PyPI project `annotater` is unrelated;
  contact with its owner in progress; potential routes: voluntary
  transfer, formal transfer where appropriate, or an explicitly approved
  alternative distribution name; no independent rename, registration or
  publication to PyPI/TestPyPI.
- **A5 — SciLifeLab Serve — Status: PENDING COORDINATION.** The public
  deployment remains on an earlier Streamlit beta per the last verified
  project report; coordinate the stable deployment with Jyotirmoy; no
  deployment without explicit authorization.
- **B1 — Scientific narrative and use case — Status: ACTIVE SCIENTIFIC
  PLANNING.** Software paper centred on AnnotateR; working hypothesis
  (not a demonstrated advantage) that the integrated application reduces
  effort to annotate, interpret and transfer heterogeneous genomic
  datasets while preserving results and metadata; prefer authentic
  epigenetic use cases if scientifically appropriate.
- **B2 — Comparative scientific pilot — Status: PLANNED.** One genuine
  use case; AnnotateR versus a competently configured Galaxy workflow
  plus one additional task-appropriate comparator (UCSC Data Integrator
  or UROPA); initial annotation, handoff and rerun, harmonized-BED
  control, independently established expected results, measured
  correctness, metadata retention, transformations, active effort and
  reproducibility; protocol and execution require joint scientific
  approval.
- **B3 — Scientific decision gate — Status: PLANNED.** Proceed only if
  the pilot demonstrates a meaningful and defensible practical
  contribution; absence of an exact competing product is not proof of
  scientific novelty; a negative pilot triggers reconsideration of the
  narrative before expanding experiments.
- **B4 — Publication-grade experiments — Status: CONDITIONAL.**
  Conditional on B3; potential scope: independent scientific
  conformance, real-world comparative workflow, reproducibility across
  supported paths, focused methodologically sound performance
  characterization; historical benchmark results must not be attributed
  to the corrected release.
- **B5 — Manuscript and journal selection — Status: SCIENTIFIC
  PLANNING.** Jyotirmoy leads manuscript preparation; preliminary
  journal candidates: Bioinformatics Advances, BMC Bioinformatics,
  GigaScience, Bioinformatics; final journal depends on the
  experimental evidence; no acceptance probability established.

Dependencies: A2 depends on A1; B2 follows B1; B4 is conditional on
B3; B5 follows B3/B4.

`PLAN.md` now carries the active roadmap section (Strategic transition —
Track A and Track B, 2026-12-19) while all historical plan content and
release records are preserved unchanged.

The correctness patch (scope F1–F4; one focused PR) started on branch
`fix/scientific-correctness-patch`, referencing issues #113 and #114.

The v0.1.0 artifacts, tag, GHCR image and Zenodo record remain
immutable; PyPI, Serve and Windows remain unchanged pending separate
authorization.

## Record: scientific correctness patch merged (PR #115, 2026-12-19)

Maintainer-authorized post-release correctness patch (issues #113 code,
tests, docs; #114 roadmap; branch `fix/scientific-correctness-patch` from
`3b6deba`) merged as `4b85d96bb7abc960f0ba7d8176536cbf1b23cf7a`
(2026-12-19T10:56:33Z). `v0.1.0` tag, artifacts, GHCR image and Zenodo
record unchanged; no release, PyPI, Serve or Windows action.

- **F1 reproduced at base** (`previous_gene_id=OLD1;gene_id=NEW1` ->
  `OLD1`; GTF same; `protein_ID=p;ID=g` -> `p`; key names inside other
  values matched) **and fixed** in `GFFParser._extract_attribute`: exact
  key at string start or after `;` (optional whitespace, `re.escape`,
  GTF then GFF3). Preserved: duplicate first-wins, empty -> None, raw
  values (no decoding/splitting, trailing spaces), `#` truncation,
  format sniffer. Maintainer-approved change: malformed GTF without `;`
  between pairs yields None for the second key.
- **F2 reproduced** (`END=200garbage`/`200.5` -> 200; `bad`/`-5` -> None;
  `END=200;END=300` -> 200) **and fixed** under approved policy A
  (Oracle-advised): INFO split on `;`, exact key `END`, one unsigned
  decimal ASCII integer (`[0-9]+`), `END=.` (VCF MISSING) and absent END
  -> REF span, malformed or duplicate END -> `MalformedFileError` with
  physical line and raw value, `END < POS` check unchanged, `SVLEN` not
  consulted, docstrings updated.
- **F3**: `docs/references.md:23` corrected — bedtools `closest` default
  is `-t all` with `-k 1` (verified against the official manual and
  bedtools 2.31.1), `-t first|last` restrict ties; AnnotateR contract
  independent (SPEC 8.6). No other page repeated the claim.
- **F4**: narrowed "independent validation through two engines" wording
  in `docs/faq.md`, `docs/using/engines.md`, `docs/results/export.md`
  (parsing, normalization, shared filters and `closest` are common
  code); behavior docs updated in `docs/preparing-your-data/supported-formats.md`,
  `docs/architecture.md`, `docs/results/result-columns.md`; areas ii-v
  checked and found accurate (no change).
- **Roadmap** (from #114, merged in the same PR): `PLAN.md` active
  roadmap section with Track A (A1-A5) and Track B (B1-B5) statuses and
  dependencies; `CONTEXT.md` reconciliation record. A1 exit criteria
  (defects corrected, regression evidence, independent reviewer
  approval, green CI, maintainer acceptance) are met; the PLAN.md A1
  status line was left as ACTIVE (no status edit beyond #115 scope).
- **Tests**: new `tests/test_scientific_correctness_patch.py` (92
  tests, hand-written expectations, both engines end-to-end); RED at
  `31ae5d2` = 47 failed, 45 passed; HEAD 92 passed; targeted suite 349
  passed; docs contract 178 passed; full suite 5433 passed, 23 skipped;
  `zensical build --clean --strict` no issues. Golden baselines
  unchanged; existing tests unmodified.
- **Review**: Agent Smith APPROVED (0 CRITICAL, 0 MAJOR; 3 MINOR
  accepted by the maintainer without changes: docs wording
  "otherwise" and "unsigned decimal integer", `END=0` assertion message).
- **CI**: pre-merge on `9ce9edd` all 11 workflow checks + `ci-gate`
  pass (docs build pass, deploy skipped); post-merge on `4b85d96`
  `python-tests` 11/11 + `ci-gate` and `docs` build + deploy success.
- **Cleanup**: branch `fix/scientific-correctness-patch` deleted (local
  and origin); worktree and agents (Trinity, Mouse, Smith, Oracle)
  archived. Provisional `v0.1.1` patch release, PyPI, Serve and Windows
  remain separate maintainer authorizations.

## Record: A1 closure and v0.1.1 release preparation (2026-12-19)

Maintainer accepted A1 (scientific correctness maintenance) complete and
activated A2 (corrected patch release); v0.1.1 is in preparation.
Completion evidence and the correctness patch details are recorded in
`## Record: scientific correctness patch merged (PR #115, 2026-12-19)`
(PR #115/#116 merged, issues #113/#114 closed, Agent Smith APPROVED with
3 accepted MINORs, pre- and post-merge CI green, maintainer acceptance).

- **Scope:** F1–F4 fixes/documentation corrections plus the cumulative
  doc/adoption improvements since v0.1.0; no new functionality, no
  dependency upgrades, canonical semantics unchanged.
- **Affected input classes:** (a) GFF3/GTF annotations whose attribute
  strings contain a non-extracted key ending with an extracted key name
  (for example `previous_gene_id` before `gene_id`, or `protein_ID`
  before `ID`) could yield wrong extracted identifiers; coordinates and
  interval relations were unaffected, raw `annot_attributes` was
  preserved, and both engines shared the parser. (b) VCF query records
  with an explicitly provided malformed or duplicate `INFO/END` could
  have a wrong derived query span (coordinates) from truncation or
  first-wins and `REF` fallback; those records now fail explicitly with
  a physical-line error. Valid inputs are unaffected, and **results
  generated by v0.1.0 are not generally invalid**.
- **Golden baseline label:** golden baseline scientific content is
  unchanged; the only baseline update is the embedded application-version
  label in the four VCF `##source` header fixtures (`0.1.0` → `0.1.1`).
- **Version metadata:** aligned to `0.1.1` (`pyproject.toml`,
  `Settings.VERSION`, `CITATION.cff`, `CHANGELOG.md`, frontend fallback);
  docs updated to v0.1.1 as the current stable release while v0.1.0
  records and identifiers are preserved.
- **Immutable:** v0.1.0 artifacts, tag, GHCR image and Zenodo record are
  unchanged.
- **Authorized release order** (from the frozen release commit):
  GHCR multi-arch `0.1.1` image via `release-ghcr`; git tag `v0.1.1`;
  non-prerelease GitHub Release with wheel/sdist/`SHA256SUMS`; Zenodo
  new version in the existing concept. Verified identifiers are recorded
  in the reviewed post-publication follow-up on `main` in
  `docs/release-plan-0.1.1.md`.
- **Not authorized:** PyPI/TestPyPI publication, distribution-name
  change, SciLifeLab Serve deployment of v0.1.1 (beta remains
  `0.1.0-rc2`), Windows-native support/Windows Docker validation, any
  floating `latest` tag.
- **Tracking:** issue #117; branch `release/v0.1.1-prep`.

## Record: v0.1.1 patch release published (2026-12-19)

The maintainer-authorized v0.1.1 patch release was published from the
frozen release commit (merge PR #118; issue #117 closed), and its verified
identifiers were recorded in `docs/release-plan-0.1.1.md` by the reviewed
post-publication follow-up on `main`:

- **Frozen release commit / tag:**
  `6c51989ae0adb21168457105eee7dc13998184c5`; annotated tag `v0.1.1`
  object `6b1ae19a56901fbf497b131f018db97e8884c11f` points at it
  (`refs/tags/v0.1.1^{}` = `6c51989...`).
- **GHCR multi-arch image** (published 2026-12-19 UTC; `release-ghcr`
  workflow run
  [50497404327](https://github.com/pyrevo/annotater/actions/runs/50497404327);
  jobs preflight `155813012283`, build `linux/amd64` native `155813086507`
  on `ubuntu-latest`, build `linux/arm64` native `155813086480` on
  `ubuntu-24.04-arm`, assemble/publish `155813615663`): tags
  `ghcr.io/pyrevo/annotater:0.1.1` and
  `ghcr.io/pyrevo/annotater:sha-6c51989`; multi-arch manifest index digest
  `sha256:7f84fafc5c121a4399d62532373f46359b30d811541f8c19d4f3772a51ab3cdc`
  (`application/vnd.oci.image.index.v1+json`); `linux/amd64` image digest
  `sha256:5bb89a42eb3139bd1831de0437bf6dcb296c1f0280ed9cfb26eae43661949ed7`;
  `linux/arm64` image digest `sha256:5a602f5aac8a91a4300b33fb365520d1b3052865b31ac31a6c8e0ce6c2c03e08`.
  No `latest` tag exists (404). Native `linux/amd64` and `linux/arm64`
  builds and smokes passed; anonymous pull on Apple M1 selected
  `linux/arm64` automatically (digest matched); `GET /health` returned
  `{"status":"ok","version":"0.1.1"}`; the UI root returned HTTP 200; the
  `annotater` CLI is absent from the image (Web UI/API image);
  `streamlit_app.__version__` is `0.1.1`.
- **GitHub Release** (non-prerelease, published 2026-12-19T14:17:51Z,
  release id `489146938`, now the latest release):
  <https://github.com/pyrevo/annotater/releases/tag/v0.1.1>; assets
  `annotater-0.1.1-py3-none-any.whl` (2 423 352 B, SHA-256
  `b852883028c9fa48d01c726b957c095e44b79187b9addbffea96801751b6997a`),
  `annotater-0.1.1.tar.gz` (3 501 031 B, SHA-256
  `0c6b3330dabce81c8481fe44c199502a50c8091f38727388d54d22996e8ffa3f`),
  `SHA256SUMS` (188 B). All assets verified against `SHA256SUMS` (OK).
- **Post-release verification with the published wheel:** installed from
  the public release URL in a clean Python 3.12 virtual environment
  (`annotater 0.1.1`). The README CLI example ran to exit 0 with six
  result rows and a `run.json` record (schema `annotater-run-record/1`,
  version `0.1.1`, engine bedtools). F1: a GFF3 attribute string with
  `previous_gene_id=OLD1;gene_id=NEW1` extracts `annot_ID=g1`,
  `annot_Name=N1`, `annot_gene_id=NEW1` (whole-key match). F2: a malformed
  `INFO/END` (`END=200.5`) fails with exit 2 and
  `line 3: malformed INFO/END field 'END=200.5'`, writing no output file.
- **Zenodo:** archived automatically in the existing concept (v0.1.0
  record `25406141` untouched). New version record id `25419686`
  (<https://zenodo.org/records/25419686>), version DOI
  `10.5281/zenodo.25419686`, version `v0.1.1`, publication_date
  `2026-12-19`, file `pyrevo/annotater-v0.1.1.zip`, creators Das (ORCID
  `0000-0002-5649-4658`) / Volpe in order, license BSD-3-Clause. Concept
  DOI `10.5281/zenodo.23415801` (conceptrecid `23415801`) now resolves to
  <https://zenodo.org/records/25419686>.
- **Post-merge CI on the frozen commit:** `python-tests` run
  [50496731383](https://github.com/pyrevo/annotater/actions/runs/50496731383)
  (11/11 jobs success + `ci-gate`); `docs` run
  [50496731415](https://github.com/pyrevo/annotater/actions/runs/50496731415)
  (build + deploy success).
- **Follow-up applied:** `frontend/src/citation.js` and its test now use
  version `v0.1.1` and version DOI `10.5281/zenodo.25419686` (Concept DOI
  unchanged); README, `QUICKSTART.md`, `docs/index.md`,
  `docs/limitations.md`, `docs/deployment.md`,
  `docs/technical/scientific-contract.md` and `docs/release-plan-0.1.1.md`
  record the verified publication (top README badge now points at
  `10.5281/zenodo.25419686`). `CITATION.cff` was already updated for
  v0.1.1; v0.1.0 records and artifacts are untouched. No PyPI
  publication, no SciLifeLab Serve deployment, no `latest` tag.
- **Tracking:** issue #117 closed; PLAN.md A2 COMPLETED (2026-12-19);
  A3–A5 remain PENDING; Track B unchanged.
