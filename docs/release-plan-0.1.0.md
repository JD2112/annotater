# v0.1.0 release plan and record

## Current release state

- **v0.1.0 stable release:** the stable release is published from the
  frozen release commit on `main` (its tree becomes the `v0.1.0` git tag,
  the non-prerelease GitHub Release source, the Zenodo snapshot and the
  Docker image source). Authorized publication scope (maintainer
  authorization, 2026-12-18): one multi-arch (`linux/amd64` + `linux/arm64`)
  GHCR manifest tagged `0.1.0` and `sha-<shortsha>`, git tag `v0.1.0`, a
  non-prerelease GitHub Release with the wheel/sdist built from the tagged
  source plus a checksum manifest, and Zenodo archival in the existing
  concept. **No floating `latest` tag is published. PyPI publication and the
  PyPI name are NOT authorized; SciLifeLab Serve deployment is NOT
  authorized for v0.1.0.** The verified release identifiers (frozen commit
  SHA, tags, manifest and per-architecture digests, workflow run id,
  tag/release URLs, asset SHA-256 checksums, publication date, Zenodo
  version DOI, smoke evidence) will be recorded in this plan in a
  post-publication update on `main` once verified; see
  [Post-publication citation and release-metadata updates](#post-publication-citation-and-release-metadata-updates).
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
  published from the frozen release commit with its own git tag,
  non-prerelease GitHub Release, multi-arch `0.1.0` image and Zenodo
  archival in the same concept, and its verified identifiers will be
  recorded here in a post-publication update on `main` once verified.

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
the frozen release commit and becomes the `v0.1.0` tag, the GitHub Release
source, the Zenodo snapshot and the Docker image source. Every statement
in that tree must remain true in the tagged archive forever, so release
identifiers will be recorded only after they are verified from the actual
publication, in a post-publication update on `main` (see
[Post-publication citation and release-metadata updates](#post-publication-citation-and-release-metadata-updates)).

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
via `release-ghcr` as one multi-arch manifest (see
[Authorized release order](#authorized-release-order)).

### Post-publication citation and release-metadata updates

`CITATION.cff` in the frozen release tree carries `version: "v0.1.0"` and
`date-released: "2026-12-19"` and no DOI. `version` and `date-released`
identify the v0.1.0 stable release; release-specific identifiers will be
recorded here in a post-publication update on `main`, not in the CFF.

The built-in citation (`frontend/src/citation.js` and its test) and the
README and docs version-specific citations continue to identify the latest
verified Zenodo version recorded at the release commit — the pre-release
`v0.1.0-rc3` with version DOI `10.5281/zenodo.23415802` — until the v0.1.0
GitHub Release and Zenodo version record exist. The v0.1.0 version DOI is
minted only after the GitHub Release, so it cannot be recorded in the
frozen release tree. The Concept DOI (`10.5281/zenodo.23415801`) stays
unchanged and remains the general, version-independent citation.

After the v0.1.0 GitHub Release and Zenodo version record actually exist,
verify and update in one reviewed follow-up change:

1. Open the v0.1.0 Zenodo record and confirm the new version DOI. Do not
   invent one.
2. Confirm the Concept DOI still resolves to the latest archived version,
   now v0.1.0.
3. Update `frontend/src/citation.js` `CITATION.version` and `versionDoi` to
   the verified v0.1.0 identifiers, together with `frontend/src/citation.test.js`,
   and update the README (and docs) version-specific citation. Keep the
   Concept DOI unchanged.
4. Update `docs/index.md`, `docs/limitations.md` and
   `docs/technical/scientific-contract.md` "latest published" statements to
   the verified v0.1.0 facts.
5. Record in this plan, using only verified values: the frozen release
   commit SHA, the `v0.1.0` tag and GitHub Release URLs, both image tags,
   the multi-arch manifest digest and per-architecture digests, the
   `release-ghcr` workflow run id, the attached asset SHA-256 checksums,
   the publication date, the Zenodo version DOI, and the verification and
   smoke evidence (native amd64/arm64 smokes, anonymous pull, arm64 smoke
   on the M1 Pro). No placeholder values are added before publication.
6. Confirm the `CHANGELOG.md` `[0.1.0]` heading carries the actual release
   date and that the superseded RC4 section stays "Unreleased (not
   published)".
7. Run the citation metadata tests and the documentation build.

Do not change `frontend/src/citation.js` or `CITATION.cff` to v0.1.0
identifiers before the v0.1.0 publication identifiers exist. `CITATION.cff`
already carries `version: "v0.1.0"` and `date-released: "2026-12-19"`;
DOIs stay out of `CITATION.cff`.

Follow-up cleanup (not part of the release gate): final disposition of
the legacy R files per `docs/legacy.md` (delete vs. move to `legacy/`).
**Resolved:** the legacy files were deleted from the repository in
preparation for publication; see `docs/legacy.md`.
