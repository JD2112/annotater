# v0.1.0 release plan and record

## Current release state

- **v0.1.0 stable release — published and recorded (2026-12-19):** the
  stable release is published from the frozen release commit
  `5ec39ef864998119ef569faaaec673ceff8a1a51` on `main` (merge PR #104),
  tagged `v0.1.0` (annotated tag object
  `8554c4442318c4dfc884ef7158b59d773bbcce67`). Authorized publication
  scope (maintainer authorization, 2026-12-18): one multi-arch
  (`linux/amd64` + `linux/arm64`) GHCR manifest tagged `0.1.0` and
  `sha-5ec39ef` (manifest digest
  `sha256:c8664c54260f3166f1dce4bf63f4f4407f8a9c1bb2bdafd985e8059c23aa5702`;
  `release-ghcr` workflow run
  [50448585803](https://github.com/pyrevo/annotater/actions/runs/50448585803)),
  the `v0.1.0` git tag, the non-prerelease
  [GitHub Release](https://github.com/pyrevo/annotater/releases/tag/v0.1.0)
  with the wheel/sdist built from the tagged source plus `SHA256SUMS`,
  and Zenodo archival in the existing concept (version record `25406141`,
  version DOI `10.5281/zenodo.25406141`; Concept DOI
  `10.5281/zenodo.23415801`). The verified identifiers (frozen commit SHA,
  tags, manifest and per-architecture digests, workflow run id,
  tag/release URLs, asset SHA-256 checksums, publication date, Zenodo
  version DOI, smoke evidence) are recorded in the
  [v0.1.0 publication record](#v010-publication-record-verified-2026-12-19).
  **No floating `latest` tag is published. PyPI publication and the PyPI
  name are NOT authorized; SciLifeLab Serve deployment is NOT authorized
  for v0.1.0.**
- **RC1 was published:** the immutable image `0.1.0-rc1` exists in GHCR
  (see [Release-candidate publications](#release-candidate-publications)
  for the source commit and digest). That record is historical and is
  not rewritten.
- **RC2 was published:** `0.1.0-rc2` was published to GHCR from source
  commit `4edb362e9143286754a41dabeb81f58034f2debc` with digest
  `sha256:a0b1b7e8941f0660208d90876a6e0aa3cd73ca9ec5e9704fdb2746c659d1f3f9`
  and verified independently (see
  [Release-candidate publications](#release-candidate-publications)).
  RC1 and RC2 remain published as historical release candidates.
- **RC3 is the latest published pre-release:** `0.1.0-rc3` was published
  to GHCR (the same digest is also tagged `sha-7592b9d`) from source
  commit `7592b9de803ea19cc10042c2a10515c350d4fbfc` with digest
  `sha256:d4ea46ae879c60c34f98fcabd3545e04281dea40ab56f432c0aa2a10a021f661`
  (see
  [Release-candidate publications](#release-candidate-publications)).
  RC3 is the first release candidate that ships assembly-aware chromosome
  normalization (bundled assembly registries, custom chromosome mappings,
  VCF `##contig` normalization). It is a pre-release, not the final
  `v0.1.0`.
- **SciLifeLab Serve is running RC2:** the existing AnnotateR app at
  <https://annotater.serve.scilifelab.se> was updated from RC1 to RC2 by
  changing only the container image reference; the deployment is healthy.
  RC3 has **not** been deployed to Serve. No React/FastAPI image (including
  `v0.1.0`) has been deployed to Serve; Serve deployment is not authorized
  for v0.1.0.
- **RC4 is an image-only release candidate, superseded by v0.1.0:**
  `0.1.0-rc4` is the first React/FastAPI generation image (`linux/amd64`,
  port **8000**, health at `/health`), published on GHCR as
  `ghcr.io/pyrevo/annotater:0.1.0-rc4` and
  `ghcr.io/pyrevo/annotater:sha-dac7f77` from source commit
  `dac7f77d4ec83e1c76ee3ef1c63ba7e5e25f6dac` with manifest digest
  `sha256:29de5267db07d4bc39419e9e4c475667b9d82cd12040a342f1798a86d555c6cc`.
  On 2026-12-18 the maintainers superseded RC4 with v0.1.0: it is never
  tagged, released or archived (no `v0.1.0-rc4` Git tag, GitHub Release,
  Zenodo DOI, or Serve deployment), and its image identity is preserved for
  reference. Entries added on `main` after the RC4 source commit `dac7f77`
  (the CLI, scientific provenance record, dependency upgrades and
  multi-arch container support) are in v0.1.0, not in the `0.1.0-rc4`
  image. No third-party or collaborator RC4 feedback is recorded in the
  repository or on GitHub; the manual GUI acceptance gate was closed by
  maintainer authorization on 2026-12-18. The latest formally published
  pre-release remains `0.1.0-rc3`.
- **`main` may be ahead of RC3:** RC2 contains only the source at
  `4edb362`, which predates the assembly-aware chromosome normalization
  that first shipped in RC3 (`7592b9d`). Current `main` also contains the
  React/FastAPI interface, whose `0.1.0-rc4` candidate image was built from
  source commit `dac7f77`; changes on `main` after `dac7f77` are not in
  that image. The v0.1.0 release is published from the frozen release
  commit; `main` may contain later changes after it.
- **A pre-release is tagged, released and archived on Zenodo:** the
  `v0.1.0-rc3` git tag, its GitHub Release and the Zenodo archive exist
  (Zenodo version DOI `10.5281/zenodo.23415802`, Concept DOI
  `10.5281/zenodo.23415801`; see
  [GitHub Release and Zenodo archive](#github-release-and-zenodo-archive)).
  Version metadata is aligned to `0.1.0`; the final `v0.1.0` release is
  published from the frozen release commit
  `5ec39ef864998119ef569faaaec673ceff8a1a51` with its own `v0.1.0` git
  tag, non-prerelease GitHub Release, multi-arch `0.1.0` image and Zenodo
  archival in the same concept, and its verified identifiers are recorded
  here (see
  [v0.1.0 publication record](#v010-publication-record-verified-2026-12-19)).

**License: RESOLVED (2026-09-28).** The maintainers selected
BSD-3-Clause as the canonical license for the current AnnotateR
project/release after reviewing the provenance audit (see
`docs/implementation-notes.md`); LICENSE, README badge/text, app footer,
`pyproject.toml`, and `CITATION.cff` now all agree on BSD-3-Clause.
This former release gate is closed.

## Release gate decisions

- **Gate 1 — Manual GUI acceptance: closed by maintainer authorization on
  2026-12-18.** This is a maintainer authorization, not third-party
  acceptance: no third-party or collaborator RC4 feedback is recorded in
  the repository or on GitHub.
- **Gate 2 — Final GUI polish: none.** No further GUI polish change was
  authorized for v0.1.0.
- **Publication scope (maintainer authorization, 2026-12-18):** GHCR
  multi-arch image (`0.1.0` + `sha-<shortsha>`), git tag `v0.1.0`,
  non-prerelease GitHub Release, and Zenodo archival. **Not authorized:**
  PyPI publication and the PyPI distribution name (the name `annotater` is
  occupied on PyPI by an unrelated project), SciLifeLab Serve deployment,
  and any floating `latest` tag.

## Authorized release order

The preparation change is merged to `main` before publication; its tree is
the frozen release commit `5ec39ef864998119ef569faaaec673ceff8a1a51` and
became the `v0.1.0` tag, the GitHub Release source, the Zenodo snapshot and
the Docker image source. Every statement in that tree must remain true in
the tagged archive forever, so release identifiers were recorded only after
they were verified from the actual publication, in the post-publication
follow-up on `main` (see
[v0.1.0 publication record](#v010-publication-record-verified-2026-12-19)).

1. **GHCR multi-arch image:** dispatch `release-ghcr` from `main` at the
   frozen release commit with `image_tag: 0.1.0`. The workflow builds and
   smokes each architecture natively (`ubuntu-latest` `linux/amd64`,
   `ubuntu-24.04-arm` `linux/arm64`), pushes each by digest, re-checks tag
   absence, and merges both into one multi-arch manifest tagged `0.1.0`
   and `sha-<shortsha>`. Verify independently: both native architecture
   builds and smokes, the merged manifest and per-architecture digests,
   anonymous pull, and an arm64 smoke on the Apple M1 Pro host. No
   `latest` tag is published.
2. **Git tag:** tag `v0.1.0` on the exact frozen release commit.
3. **GitHub Release:** create a non-prerelease GitHub Release from `v0.1.0`
   with the wheel and sdist built from the tagged source and a checksum
   manifest attached.
4. **Zenodo archival:** verify the release is archived inside the existing
   Zenodo concept. The record is created automatically by the active
   GitHub–Zenodo release integration (no manual duplicate deposit); confirm
   the new version DOI and that the Concept DOI resolves to it. Do not
   invent the version DOI.

### Deferred / not authorized (old steps 8–9)

8. **SciLifeLab Serve deployment — deferred, not authorized for v0.1.0.**
   The public beta keeps running the Streamlit-generation `0.1.0-rc2`
   image; no v0.1.0 service is deployed to Serve.
9. **Post-deployment Serve smoke test — deferred, not authorized for
   v0.1.0.** Applies only if a Serve deployment is separately authorized.

## Historical release-candidate steps

5a. **RC1 (completed, historical plan):**
    `ghcr.io/pyrevo/annotater:0.1.0-rc1` (plus the per-commit `sha-<sha>`
    tag, same digest) was published from the verified `main` commit via
    the `release-ghcr` workflow (explicit `workflow_dispatch`,
    `image_tag: 0.1.0-rc1`; see
    [deployment.md — Published images (GHCR)](deployment.md#published-images-ghcr)).
    The GHCR *package* was set to public so Serve could pull it, and the
    maintainer tested RC1 on SciLifeLab Serve (private Project visibility)
    before the next release candidate. RC1 publication record: see
    [Release-candidate publications](#release-candidate-publications).
5b. **RC2 (completed):** `0.1.0-rc2` was published with the same
    `release-ghcr` workflow from source commit `4edb362`, verified
    independently by digest (Docker smoke, scientific smoke, Polars-Bio
    concurrency regression, issue #37 regression), and deployed by the
    maintainer to the existing SciLifeLab Serve app. RC1 was verified
    unchanged before and after. The final-release steps were authorized
    separately for v0.1.0 (see
    [Authorized release order](#authorized-release-order)).
5c. **RC3 (completed):** `0.1.0-rc3` was published with the same
    `release-ghcr` workflow from source commit `7592b9d`, then tagged
    `v0.1.0-rc3`, published as the first GitHub Release, and archived on
    Zenodo (version DOI `10.5281/zenodo.23415802`; Concept DOI
    `10.5281/zenodo.23415801`). RC3 has not been deployed to Serve. The
    final-release steps were authorized separately for v0.1.0 (see
    [Authorized release order](#authorized-release-order)).
5d. **RC4 (image published; superseded by v0.1.0):** the first
    React/FastAPI release candidate image is published on GHCR as
    `0.1.0-rc4` plus `sha-dac7f77` from source commit
    `dac7f77d4ec83e1c76ee3ef1c63ba7e5e25f6dac` (digest
    `sha256:29de5267db07d4bc39419e9e4c475667b9d82cd12040a342f1798a86d555c6cc`).
    On 2026-12-18 the maintainers superseded RC4 with v0.1.0: it stays an
    image-only release candidate, is never tagged, released or archived,
    and no third-party or collaborator RC4 feedback is recorded in the
    repository or on GitHub. Entries added after its source commit
    `dac7f77` (CLI, provenance, dependency upgrades, multi-arch container)
    are in v0.1.0, not in the `0.1.0-rc4` image.

## Release-candidate publications

Immutable GHCR images published before the final `v0.1.0` release
(process: [deployment.md — Published images (GHCR)](deployment.md#published-images-ghcr)).

| RC | Source commit | Image tags (same digest) | Digest | Published |
|---|---|---|---|---|
| 0.1.0-rc1 (historical) | `7269b47cdade3511cd317634c304ebadf3d10345` (main) | `ghcr.io/pyrevo/annotater:0.1.0-rc1`, `ghcr.io/pyrevo/annotater:sha-7269b47` | `sha256:76b5574bb506abfa2d9a0fdeea51f0d5bca941e155d8e26e62cb1fcd73f10d91` (both tags, verified from the GHCR push receipts) | 2026-09-29 (release-ghcr workflow run #1: [actions/runs/36564727227](https://github.com/pyrevo/annotater/actions/runs/36564727227), platform `linux/amd64`) |
| 0.1.0-rc2 (historical) | `4edb362e9143286754a41dabeb81f58034f2debc` (main) | `ghcr.io/pyrevo/annotater:0.1.0-rc2`, `ghcr.io/pyrevo/annotater:sha-4edb362` | `sha256:a0b1b7e8941f0660208d90876a6e0aa3cd73ca9ec5e9704fdb2746c659d1f3f9` (both tags verified to resolve to it) | 2026-10-01 (release-ghcr workflow run: [actions/runs/36862770914](https://github.com/pyrevo/annotater/actions/runs/36862770914), platform `linux/amd64`) |
| 0.1.0-rc3 (latest published pre-release) | `7592b9de803ea19cc10042c2a10515c350d4fbfc` (main) | `ghcr.io/pyrevo/annotater:0.1.0-rc3`, `ghcr.io/pyrevo/annotater:sha-7592b9d` | `sha256:d4ea46ae879c60c34f98fcabd3545e04281dea40ab56f432c0aa2a10a021f661` (both tags verified to resolve to it) | 2026-10-03 (release-ghcr workflow run: [actions/runs/37112430397](https://github.com/pyrevo/annotater/actions/runs/37112430397), platform `linux/amd64`) |
| 0.1.0-rc4 (image-only; superseded by v0.1.0, never released) | `dac7f77d4ec83e1c76ee3ef1c63ba7e5e25f6dac` | `ghcr.io/pyrevo/annotater:0.1.0-rc4`, `ghcr.io/pyrevo/annotater:sha-dac7f77` (same digest) | `sha256:29de5267db07d4bc39419e9e4c475667b9d82cd12040a342f1798a86d555c6cc` | image published on GHCR; image-only release candidate, never tagged, released or archived |

Serve deployment history: the project-restricted beta app at
<https://annotater.serve.scilifelab.se> ran RC1 first and now runs RC2
(image reference updated by the maintainer; referenced by tag, not
digest). RC3 has **not** been deployed to Serve. RC1 and RC2 are still
published and their digests are unchanged. No React/FastAPI image
(including `0.1.0`) has been deployed to Serve; Serve deployment is not
part of v0.1.0.

### GitHub Release and Zenodo archive

The first GitHub Release is the pre-release `v0.1.0-rc3`
(<https://github.com/pyrevo/annotater/releases/tag/v0.1.0-rc3>), created
from the `v0.1.0-rc3` git tag, which points at commit
`cb7c9c5374992a89e207be6799449895d035f7d9`. That commit differs from the
RC3 image source (`7592b9d`) only in `CITATION.cff`. The release is
archived on Zenodo:

- **Version DOI** (the RC3 release): `10.5281/zenodo.23415802` —
  <https://zenodo.org/records/23415802>
- **Concept DOI** (all versions; used for a general project citation):
  `10.5281/zenodo.23415801` — <https://doi.org/10.5281/zenodo.23415801>

This is a pre-release archive: the final `v0.1.0` release is published
separately from the frozen release commit.

Package visibility note (2026-09-29; **resolved 2026-10-22**): the
`annotater` container package was initially created **private**, and the
automated token could not change it. The package is now public, as required
for Serve to pull images anonymously. Package visibility remains independent
of the Serve app's own visibility.

Final-release images (`0.1.0`) are published from the frozen release commit
`5ec39ef864998119ef569faaaec673ceff8a1a51` via `release-ghcr` as one
multi-arch manifest (see
[v0.1.0 publication record](#v010-publication-record-verified-2026-12-19)
and [Authorized release order](#authorized-release-order)).

### v0.1.0 publication record (verified 2026-12-19)

The reviewed post-publication follow-up on `main` recorded the verified
identifiers after the publication was observed from the actual release
artifacts and records:

- **Frozen release commit and tag:** `5ec39ef864998119ef569faaaec673ceff8a1a51`
  (merge PR #104). Annotated git tag `v0.1.0`, tag object
  `8554c4442318c4dfc884ef7158b59d773bbcce67`, points at it
  (`refs/tags/v0.1.0^{}` = `5ec39ef...`).
- **GHCR multi-arch image** (published 2026-12-19 UTC; `release-ghcr`
  workflow run
  [50448585803](https://github.com/pyrevo/annotater/actions/runs/50448585803);
  jobs: preflight `155661306896`, build `linux/arm64` native
  `155661442358` on `ubuntu-24.04-arm`, build `linux/amd64` native
  `155661442390` on `ubuntu-latest`, publish `155662158391`):
  - Tags: `ghcr.io/pyrevo/annotater:0.1.0` and
    `ghcr.io/pyrevo/annotater:sha-5ec39ef` (both tags resolve to the same
    multi-arch index digest).
  - Multi-arch manifest index digest:
    `sha256:c8664c54260f3166f1dce4bf63f4f4407f8a9c1bb2bdafd985e8059c23aa5702`
    (OCI image index, `application/vnd.oci.image.index.v1+json`).
  - `linux/amd64` image digest:
    `sha256:68d4b12c785e9cc1b2dd8c434390a3321c13a5e4d87a007e21021b5eedb1abea`.
  - `linux/arm64` image digest:
    `sha256:62dd5370170eab5d79293e6e638ae5f56cdb3fb8753d4cc4783c07ac5d671598`.
  - Index and image OCI labels/annotations carry
    `org.opencontainers.image.revision = 5ec39ef864998119ef569faaaec673ceff8a1a51`,
    `org.opencontainers.image.version = 0.1.0`,
    `org.opencontainers.image.source = https://github.com/pyrevo/annotater`,
    license BSD-3-Clause, title AnnotateR. No `latest` tag exists (404).
  - Anonymous pull on Apple M1 Pro selected `linux/arm64` automatically
    without forcing a platform; verified `aarch64`, `polars_bio 0.38.0`,
    `bedtools v2.31.1`; `docker_smoke.sh` SMOKE PASS (both engines
    parity), `docker_smoke_api.sh` API SMOKE PASS (bedtools + polars-bio
    execute, VCF export, sessions, mapping, revision binding),
    `offline_smoke.py` OFFLINE SMOKE PASS, `benchmark_engines.py --quick`
    exit 0; default container `GET /health` returns
    `{"status":"ok","version":"0.1.0"}` and the UI `<title>` is
    `AnnotateR`.
- **GitHub Release** (non-prerelease, published 2026-12-19T05:34:22Z,
  release id `488809420`):
  <https://github.com/pyrevo/annotater/releases/tag/v0.1.0>. Assets:
  - `annotater-0.1.0-py3-none-any.whl` (2 419 556 B), SHA-256
    `b18dad7d0da2a102509ac80f46218a455e79282c2595dc0c9c38463659fb75d5`;
  - `annotater-0.1.0.tar.gz` (3 488 548 B), SHA-256
    `c6e5f957470175ff9c6c563c2a6e589cc3f6c2db3b5ae73f18281553cd28440c`;
  - `SHA256SUMS` (188 B).
- **Zenodo:** archived automatically in the existing concept (RC3 record
  untouched). New version record id `25406141`
  (<https://zenodo.org/records/25406141>), **version DOI
  `10.5281/zenodo.25406141`**, version `v0.1.0`, publication_date
  `2026-12-19`, file `pyrevo/annotater-v0.1.0.zip`, creators Das (ORCID
  `0000-0002-5649-4658`) / Volpe in order, license BSD-3-Clause, keywords
  genomics/interval annotation/bedtools/polars-bio/command-line
  interface/web application. **Concept DOI `10.5281/zenodo.23415801`**
  (conceptrecid `23415801`) now resolves to
  <https://zenodo.org/records/25406141>. No PyPI publication and no
  SciLifeLab Serve deployment; no `latest` tag. RC1–RC4 records and
  digests are preserved.
- **Post-merge CI on the frozen commit:** `python-tests` run
  [50416023799](https://github.com/pyrevo/annotater/actions/runs/50416023799)
  (11/11 jobs success + `ci-gate`; pytest **5328 passed, 35 skipped, 2
  warnings** on `ubuntu-latest` and on `macos-latest`; `packaging-contract`
  0.38.0 on the three runners; `docker-smoke` native `linux/amd64` +
  `linux/arm64`); `docs` run `50416023738` success.

### Post-publication citation and release-metadata updates

The follow-up was applied on `main` after the v0.1.0 publication was
verified. `CITATION.cff` in the frozen release tree carries
`version: "v0.1.0"` and `date-released: "2026-12-19"` and no DOI
(`CITATION.cff` is unchanged by this follow-up). `version` and
`date-released` identify the v0.1.0 stable release; release-specific
identifiers are recorded here and in the updated citations, not in the
CFF.

At the frozen release commit, the built-in citation
(`frontend/src/citation.js` and its test) and the README and docs
version-specific citations identified the last verified Zenodo version
recorded at that commit — the pre-release `v0.1.0-rc3` with version DOI
`10.5281/zenodo.23415802` — because the v0.1.0 version DOI is minted only
after the GitHub Release and could not be recorded in the frozen release
tree. The Concept DOI (`10.5281/zenodo.23415801`) is unchanged and remains
the general, version-independent citation.

The reviewed follow-up checked and applied:

1. Opened the v0.1.0 Zenodo record `25406141` and confirmed the new
   version DOI `10.5281/zenodo.25406141`.
2. Confirmed the Concept DOI `10.5281/zenodo.23415801` still resolves to
   the latest archived version, now v0.1.0.
3. Updated `frontend/src/citation.js` `CITATION.version` to `v0.1.0` and
   `versionDoi` to `10.5281/zenodo.25406141`, together with
   `frontend/src/citation.test.js`, and updated the README (and docs)
   version-specific citation. The Concept DOI is unchanged.
4. Updated `docs/index.md`, `docs/limitations.md` and
   `docs/technical/scientific-contract.md` "latest published" statements
   to the verified v0.1.0 facts.
5. Recorded in this plan, using only verified values, the frozen release
   commit SHA, the `v0.1.0` tag and GitHub Release URL, both image tags,
   the multi-arch manifest digest and per-architecture digests, the
   `release-ghcr` workflow run id, the attached asset SHA-256 checksums,
   the publication date, the Zenodo version DOI, and the verification and
   smoke evidence (native amd64/arm64 smokes, anonymous pull, arm64 smoke
   on the M1 Pro).
6. Confirmed the `CHANGELOG.md` `[0.1.0]` heading carries the actual
   release date (`2026-12-19`) and that the superseded RC4 section stays
   "Unreleased (not published)".
7. Ran the citation metadata tests and the documentation contract checks;
   the follow-up PR's CI runs the documentation site build (`docs`
   workflow).

The frozen release tree and `CITATION.cff` were left unchanged:
`CITATION.cff` already carries `version: "v0.1.0"` and
`date-released: "2026-12-19"`; DOIs stay out of `CITATION.cff`, and the
v0.1.0 identifiers were applied only in this post-publication follow-up.

Follow-up cleanup (not part of the release gate): final disposition of
the legacy R files per `docs/legacy.md` (delete vs. move to `legacy/`).
**Resolved:** the legacy files were deleted from the repository in
preparation for publication; see `docs/legacy.md`.
