# AnnotateR Polars-Bio Parity Plan

**Status:** Completed — retained for provenance  
**Branch at planning time:** `feature/polars-bio` (historical; merged to `main`)  
**Last updated:** 2026-12-19 (v0.1.0 stable release marked complete and recorded; the parity plan below is unchanged)

> **Note (0.1.0-rc2 preparation):** the Polars-Bio parity implementation described below was completed before `0.1.0-rc2`. The parity plan below is kept unchanged as a historical record of sequencing and acceptance criteria; it is no longer the active roadmap (see the M3.3 active-task section above). `SPEC.md` remains the normative contract. The active roadmap is the Strategic transition section (2026-12-19) below; the parity plan in this file is retained as historical provenance.

## Strategic transition — Track A and Track B (active roadmap, 2026-12-19)

Purpose: no new functional engineering milestone is planned; scientific
publication work must not be interpreted as authorization to add
functionality or manufacture novelty; the published `v0.1.0` artifacts
remain immutable.

### Track A — Engineering Maintenance and Distribution (led by Massimiliano)

Responsibilities: correct confirmed scientific defects; establish a
corrected scientific baseline; prepare the next patch release; validate
Docker on Windows; resolve the PyPI distribution-name collision; publish
to PyPI after explicit identity approval; coordinate stable Serve
deployment; maintain documentation accuracy.

- **A1 — Scientific correctness maintenance — Status: COMPLETED
  (2026-12-19).** Current scope: F1–F4. Exit criteria: confirmed defects
  corrected; regression evidence; independent reviewer approval; green
  CI; maintainer acceptance. Completion evidence: PR #115 (fix + docs)
  and PR #116 (diary) merged; Agent Smith APPROVED with 3 accepted
  MINORs; issues #113 and #114 closed; pre-merge and post-merge CI
  green; maintainer acceptance; no further corrections in scope.
- **A2 — Corrected patch release — Status: COMPLETED (2026-12-19).**
  Dependency: A1 (satisfied). Prepare a frozen, identifiable scientific
  baseline for the publication experiments. Publication requires separate
  authorization. Scope: release-prep PR, frozen release commit, CI on the
  release commit, GHCR multi-arch `0.1.1` image, git tag `v0.1.1`,
  non-prerelease GitHub Release with wheel/sdist/`SHA256SUMS`, Zenodo new
  version in the existing concept, verified publication record. Exit
  criteria: successful publication, verified identifiers recorded,
  maintainer acceptance. Completion evidence: release-prep PR #118 merged
  as frozen release commit `6c51989ae0adb21168457105eee7dc13998184c5`
  (issue #117 closed); post-merge CI green; multi-arch GHCR image
  published (tags `0.1.1` + `sha-6c51989`; `release-ghcr` run
  `50497404327`); non-prerelease GitHub Release published; Zenodo version
  record `25419686` (version DOI `10.5281/zenodo.25419686`); publication
  verified (image smoke, wheel install, F1/F2 behavior); verified
  identifiers recorded in `docs/release-plan-0.1.1.md` and CONTEXT.md;
  maintainer acceptance. A3–A5 remain PENDING.
- **A3 — Windows Docker validation — Status: PENDING.** Validate the
  published Linux AMD64 container using Docker Desktop on an actual
  Windows machine when available. This is container deployment
  validation, not native Windows Python support. Do not add
  Windows-native support or new CI jobs.
- **A4 — PyPI distribution identity — Status: PENDING EXTERNAL
  DEPENDENCY.** The existing PyPI project named `annotater` is
  unrelated; Massimiliano is handling contact with its owner. Potential
  routes: voluntary transfer, formal transfer where appropriate, or an
  explicitly approved alternative distribution name. Do not independently
  rename or register a package; do not publish to PyPI or TestPyPI.
- **A5 — SciLifeLab Serve — Status: PENDING COORDINATION.** The public
  deployment remains on an earlier Streamlit beta according to the last
  verified project report. Coordinate the stable deployment with
  Jyotirmoy. Do not deploy without explicit authorization.

### Track B — Scientific Publication (manuscript led by Jyotirmoy, joint scientific decisions)

Responsibilities: define the scientific contribution; select an authentic
research use case; design and execute a minimal comparative pilot;
evaluate practical benefits against competent alternatives; establish
publication-grade evidence; prepare the manuscript; select the journal
based on the results.

- **B1 — Scientific narrative and use case — Status: ACTIVE SCIENTIFIC
  PLANNING.** The publication objective remains a software paper centred
  on AnnotateR. Working hypothesis: the integrated application may reduce
  the effort required to annotate, interpret and transfer heterogeneous
  genomic datasets while preserving scientific results and relevant
  metadata. This is a hypothesis, not a demonstrated advantage. Prefer
  authentic epigenetic use cases if scientifically appropriate.
- **B2 — Comparative scientific pilot — Status: PLANNED.** Minimal
  design: one genuine research use case; AnnotateR versus a competently
  configured Galaxy workflow; one additional task-appropriate comparator
  (UCSC Data Integrator or UROPA); initial annotation task; handoff and
  rerun task; control using already harmonized BED inputs; independently
  established expected results; measurement of correctness, metadata
  retention, transformations, active effort and reproducibility. The
  protocol and actual execution require joint scientific approval.
- **B3 — Scientific decision gate — Status: PLANNED.** Proceed with the
  software paper only if the pilot demonstrates a meaningful and
  defensible practical contribution. Do not interpret the absence of an
  exact competing product as proof of scientific novelty. If the pilot is
  negative, reconsider the manuscript narrative before expanding the
  experiments.
- **B4 — Publication-grade experiments — Status: CONDITIONAL.** Potential
  scope: independent scientific conformance; real-world comparative
  workflow; reproducibility across supported paths; focused and
  methodologically sound performance characterization. Historical
  benchmark results must not be attributed to the corrected release.
- **B5 — Manuscript and journal selection — Status: SCIENTIFIC
  PLANNING.** Jyotirmoy leads manuscript preparation. Preliminary journal
  candidates: Bioinformatics Advances; BMC Bioinformatics; GigaScience;
  Bioinformatics. The final journal decision depends on the experimental
  evidence. No acceptance probability is established.

Dependencies: A2 depends on A1; B2 follows B1; B4 is conditional on
B3; B5 follows B3/B4.

## Completed task — v0.1.0 stable release (completed 2026-12-19)

Scope: publish the stable `v0.1.0` release from the frozen release commit
on `main` — GHCR multi-architecture image (`linux/amd64` + `linux/arm64`,
one manifest, tags `0.1.0` and `sha-5ec39ef`), git tag `v0.1.0`,
non-prerelease GitHub Release (wheel/sdist built from the tagged source plus
a checksum manifest), and Zenodo archival in the existing concept. The
"manual GUI acceptance" gate is closed by maintainer authorization
(2026-12-18; no third-party/collaborator RC4 feedback is recorded);
`0.1.0-rc4` is superseded (image-only, never tagged or released); no
floating `latest` tag is published. Excluded / not authorized: PyPI
publication and the PyPI distribution name, SciLifeLab Serve deployment,
Windows verification. Frozen-commit rule: every statement in the frozen
release tree must remain true in the tagged archive, so publication
identifiers were recorded only after verification in a reviewed
follow-up change on `main`. **Published and recorded (2026-12-19):** frozen
release commit `5ec39ef864998119ef569faaaec673ceff8a1a51` (merge PR #104);
multi-arch manifest digest
`sha256:c8664c54260f3166f1dce4bf63f4f4407f8a9c1bb2bdafd985e8059c23aa5702`
(`release-ghcr` run `50448585803`); [GitHub
Release](https://github.com/pyrevo/annotater/releases/tag/v0.1.0); Zenodo
record `25406141` / version DOI `10.5281/zenodo.25406141` (Concept DOI
`10.5281/zenodo.23415801` unchanged). Full record:
`docs/release-plan-0.1.0.md`; citation follow-up applied in
`frontend/src/citation.js`, its test, README and docs; decisions:
`CONTEXT.md` (`## Decision: v0.1.0 stable release (2026-12-18)` and
`## Record: v0.1.0 published (2026-12-19)`).

## Completed task — M3.3: AnnotateR CLI and PyPI distribution (design frozen 2026-12-18)

Status: **M3.3a-M3.3f complete and merged; M3.3 closed** (M3.3f merged in
PR #101). The maintainer approved the architecture on 2026-12-18 with
binding corrections. Normative decisions live in the ADRs; this section
is the plan of record for sequencing and authorization.

- `docs/adr/0001-single-distribution-cli-packaging.md` — one PyPI
  distribution; scientific base install; single `annotater[app]` extra;
  verified-platform support policy; release identity deferred.
- `docs/adr/0002-shared-internal-io-module.md` — internal core
  load/serialize module shared by the API and the CLI; mechanical API
  refactor in its own increment, BEFORE the CLI.
- `docs/adr/0003-cli-command-contract-and-provenance.md` — Level 2
  command grammar (explicit `--engine`, no fallback), output-safety
  defaults (no overwrite without `--force`, alias refusal, atomic
  publication with honest non-transactional semantics), exit codes,
  three-level scientific parity contract, and the versioned
  `--provenance` JSON record with JSON Schema.

Milestones (each its own PR, TDD, adversarial review; no autonomous
merges):

1. **M3.3a — design freeze (this change).**
2. **M3.3b — packaging foundation** (dependency split, Docker/lock
   acceptance checks, packaging-contract CI job, sdist configuration; NO
   console entry point in this increment).
3. **M3.3c — shared internal I/O + API parity refactor** (owns the parity-harness core/API adapters and the pre-refactor baseline).
4. **M3.3d — CLI implementation** (single-file output safety; `--provenance` excluded).
5. **M3.3e — reproducibility record** (two-file publication, backup/rollback).
6. **M3.3f — integration and release readiness** (must include: the
   PyPI metadata statement that Python 3.12 is the only verified
   version, the installed-wheel Bedtools smoke, and the final sdist
   inspection; no automatic
   publication; final release identity is a separate maintainer
   decision).

The historical Polars-Bio parity plan below is retained unchanged for
provenance.

This was the implementation plan for making Bedtools and Polars-Bio interchangeable AnnotateR backends. `SPEC.md` is normative; this file defines sequencing and acceptance criteria.

## Working rules

- One scoped task per branch/PR.
- Do not combine cleanup, scientific-semantic changes, UI redesign, and performance work in one PR.
- Tests that encode a discovered contract belong in the same PR as the contract change or before the implementation change.
- Prefer small synthetic genomic fixtures over large real datasets.
- Do not weaken or delete a failing parity test merely to make a backend pass.
- Do not treat Bedtools output formatting as the public API; compare canonical results.
- Consult `docs/references.md` before relying on backend-specific behavior.

## M0 — Repository contract and planning

**Status:** prepared

Artifacts:

- `SPEC.md`
- `PLAN.md`
- `AGENTS.md`
- `docs/architecture.md`
- `docs/engine-contract.md`
- `docs/references.md`

M0 contains documentation only. It establishes the target architecture and task boundaries.

## Task 1 — Reproducible repository baseline

**Goal:** make the existing repository reliably installable/testable from its root without changing annotation semantics.

Scope:

- fix package-relative/import-path problems that currently make test collection environment-dependent;
- establish one documented Python test invocation from repository root;
- rationalize obviously duplicated imports and test-only path hacks only where needed for reproducibility;
- identify runtime/system dependencies required by Bedtools and Polars-Bio;
- add small smoke tests for importing the core package and constructing both engine classes;
- document the observed baseline and any tests that cannot run because an external binary/dependency is unavailable;
- preserve current scientific behavior.

Explicit non-goals:

- no Polars-Bio output rewrite;
- no parser redesign;
- no coordinate-semantic changes;
- no UI redesign;
- no contains/within/closest implementation;
- no broad dependency upgrades unless required to make the declared environment reproducible.

Acceptance criteria:

1. `pytest` collection succeeds from repository root in the documented supported environment.
2. Existing tests are either passing or any pre-existing failures are precisely documented; Task 1 MUST NOT hide them.
3. Imports do not depend on launching Python from inside `streamlit_app/`.
4. New smoke tests validate importability of core modules and both engine classes.
5. Documentation records required system dependencies (notably bedtools) separately from Python packages.
6. Diff remains baseline-focused and contains no engine semantic refactor.

## Task 2 — Canonical schemas and backend-independent normalization

**Goal:** introduce explicit canonical input and output contracts without yet rewriting every backend operation.

Expected work:

- define canonical interval dataframe requirements;
- centralize/clarify format-to-canonical coordinate conversion;
- preserve metadata provenance;
- define deterministic canonical result columns, missing values, and sorting;
- decouple parser selection from backend selection;
- add unit tests for normalization and one-base boundary cases.

Acceptance criterion: the same source input is normalized identically regardless of selected engine.

## Task 3 — Overlap parity harness

**Goal:** create differential tests for ordinary overlap before changing Polars-Bio implementation.

Expected work:

- add `tests/parity/` and tiny fixtures;
- parameterize shared engine contract tests where practical;
- compare canonicalized Bedtools and Polars-Bio results;
- capture exact currently failing cases rather than papering over them.

Acceptance criterion: failures diagnose semantic/schema differences precisely enough to drive Task 4.

## Task 4 — Polars-Bio overlap parity

**Status:** implementation complete (2026-09-22) — P1–P4 resolved, 262 passed / 5 xfailed (B1–B5 only); see docs/implementation-notes.md

**Goal:** make Polars-Bio pass the ordinary overlap contract.

Expected work:

- use current documented Polars-Bio API explicitly (`cols1`, `cols2`, suffixes/output shape as appropriate);
- remove suffix guessing;
- remove unnecessary Pandas↔Polars round trips where safe;
- preserve duplicates and metadata provenance;
- stop swallowing backend failures as empty scientific results;
- implement canonical post-processing.

Acceptance criterion: all ordinary-overlap parity tests pass for both engines.

## Task 5 — Left-join parity

**Goal:** implement the canonical left-overlap contract for both engines.

**Status: complete (2026-09-22) — see `docs/implementation-notes.md` (Task 5 section).** All 5 remaining Bedtools deviations (B1–B5) resolved via the identity-only `BedtoolsEngine` adapter rewrite; the 5 strict xfails were retired and replaced by passing tests. `use_strand`, `min_overlap`, and `contains`/`within` semantics remain Task 6 scope (behavior unchanged).

Key requirement: every query row survives; unmatched rows appear exactly once with missing annotation fields and `has_overlap=False`.

Do not equate Polars-Bio `overlap_output="left"` with a genomic left outer join without testing: its documented mode returns only left rows that overlap.

Acceptance criterion: matched multiplicity, unmatched rows, duplicates, missing values, and ordering are identical after canonicalization.

## Task 6 — Extended interval semantics

**Status: 6a + 6b + 6c + 6d + 6e complete (2026-09-24) — see `docs/implementation-notes.md` (Task 6A, Task 6B, Task 6C, Task 6D, and Task 6E sections).** `min_overlap` has one normative backend-independent meaning (SPEC 8.2, fixed in 6a). `use_strand` now has one normative backend-independent meaning (SPEC 8.3, fixed in 6b: `use_strand=False` ignores strand; `use_strand=True` requires both rows to carry explicit equal `+`/`-` strands — missing/unknown strand is not a wildcard; missing strand column ⇒ no stranded matches, identical for both engines; composes with `min_overlap` by logical AND; enforced by a shared canonical post-filter on both engines, protected by 29 per-engine contract cases, 15 differential cases, 1 `.` end-to-end case, and validation tests). `contains` now has one normative backend-independent meaning (SPEC 8.4, fixed in 6c: query interval fully contains the annotation interval, `q_start <= a_start AND q_end >= a_end`; equality and shared boundaries qualify; annotation-contains-query/partial/touching do not; `contains` is explicitly not `min_overlap = 1.0` and `min_overlap` is not applied in contains mode; strand composes by logical AND; left mode reconstructs zero-qualifying queries exactly once; enforced by a shared canonical post-filter over ordinary overlap candidates on both engines, protected by 34 per-engine contract cases, 21 differential cases, and focused regression tests). `within` now has one normative backend-independent meaning (SPEC 8.5, fixed in 6d: the query interval is fully contained within the annotation interval, `a_start <= q_start AND a_end >= q_end`; the directional inverse of `contains`; equality satisfies both; partial overlaps and touching do not qualify; `within` is explicitly not `min_overlap` and `min_overlap` is not applied in within mode; strand composes by logical AND; left mode reconstructs zero-qualifying queries exactly once; the old bedtools `-F 1.0` placeholder, which expressed the opposite direction, was removed in favour of a shared canonical `within_keep_mask` post-filter over ordinary overlap candidates on both engines, protected by 39 per-engine contract cases, 23 differential cases, and focused regression tests). `closest` now has one normative backend-independent meaning (SPEC 8.6, fixed in 6e: canonical integer distance `max(0, a_start - q_end, q_start - a_end)` — the exact number of bases in the gap; overlapping and touching (bookended) intervals have distance 0, a one-base gap has distance 1, a larger gap is the exact base count; same-chromosome candidates only; strand eligibility applied BEFORE nearest selection when `use_strand=True` with missing/unknown strand never a wildcard; ALL tied-nearest annotations returned in annotation input order, overall order query input order; `min_overlap`/contains/within do not participate; `how="left"` gives unmatched queries canonical-missing annotation fields and `pd.NA` distance; the result carries a nullable-Int64 `distance` column; the 76-vs-75 backend discrepancy is resolved canonically to 75 on both engines; enforced by the shared canonical selection `canonical_closest` used by both engines with NO backend-native closest/nearest call, protected by 32 per-engine contract fixtures with explicit expected distances, 18 differential cases, and focused regression tests). Remaining subtasks:

- `min_overlap` semantics — **done (6a)**;
- strand-aware overlap — **done (6b)**;
- `contains` — **done (6c)**;
- `within` — **done (6d)**;
- `closest` / nearest — **done (6e)**.

Each operation requires an explicit contract and backend parity tests before being considered supported.

## Task 7 — Streamlit integration

**Goal:** backend choice changes only the execution engine.

Expected work:

- remove parser/backend coupling;
- add Streamlit `AppTest` smoke/integration coverage for backend selection;
- ensure equivalent user-visible results for parity-protected fixtures;
- expose explicit errors for unsupported/invalid combinations.

## Task 8 — Deployment, documentation, and benchmark

**Goal:** prepare the tool for SciLifeLab Serve and publication-quality reproducibility.

Expected work:

- refresh Docker/deployment configuration;
- verify SciLifeLab Serve requirements against current documentation;
- document supported versions;
- benchmark Bedtools vs Polars-Bio on representative datasets only after parity;
- update README/QUICKSTART and citation metadata;
- record limitations and supported annotation semantics.

## Deferred ideas

- Polars-Bio-native parsing as an optimization;
- streaming/lazy execution for very large files;
- richer CLI;
- additional interval backends;
- publication figures/benchmark suite;
- formal ADRs if architectural choices accumulate enough alternatives to justify them.
