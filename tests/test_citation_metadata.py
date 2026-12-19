"""Citation metadata contract tests (Task 14.5).

These tests pin the citation facts that are published in several places
(the frontend citation source, README, the release plan, and
``CITATION.cff``) so they cannot silently drift apart. They are
dependency-free: the frontend citation source is checked with regexes
and ``CITATION.cff`` with simple string checks (PyYAML is not a runtime
dependency). Full schema validation of ``CITATION.cff`` is performed by
``cffconvert`` when that tool is available.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

CONCEPT_DOI = "10.5281/zenodo.23415801"
VERSION_DOI = "10.5281/zenodo.25406141"
RC3_VERSION_DOI = "10.5281/zenodo.23415802"
RC3_COMMIT = "7592b9de803ea19cc10042c2a10515c350d4fbfc"
RC3_DIGEST = "sha256:d4ea46ae879c60c34f98fcabd3545e04281dea40ab56f432c0aa2a10a021f661"
RC3_RUN = "37112430397"
V010_COMMIT = "5ec39ef864998119ef569faaaec673ceff8a1a51"
V010_DIGEST = "sha256:c8664c54260f3166f1dce4bf63f4f4407f8a9c1bb2bdafd985e8059c23aa5702"
V010_GHCR_RUN = "50448585803"
V010_RELEASE_URL = "https://github.com/pyrevo/annotater/releases/tag/v0.1.0"
V010_RELEASE_URL_RE = re.compile(
    re.escape("https://github.com/pyrevo/annotater/releases/tag/v0.1.0") + r"(?![\w.-])"
)
V010_WHEEL_SHA256 = "b18dad7d0da2a102509ac80f46218a455e79282c2595dc0c9c38463659fb75d5"
V010_SDIST_SHA256 = "c6e5f957470175ff9c6c563c2a6e589cc3f6c2db3b5ae73f18281553cd28440c"
V010_POST_MERGE_CI_RUN = "50416023799"
V011_COMMIT = "6c51989ae0adb21168457105eee7dc13998184c5"
V011_TAG_OBJECT = "6b1ae19a56901fbf497b131f018db97e8884c11f"
V011_GHCR_RUN = "50497404327"
V011_INDEX_DIGEST = "sha256:7f84fafc5c121a4399d62532373f46359b30d811541f8c19d4f3772a51ab3cdc"
V011_AMD64_DIGEST = "sha256:5bb89a42eb3139bd1831de0437bf6dcb296c1f0280ed9cfb26eae43661949ed7"
V011_ARM64_DIGEST = "sha256:5a602f5aac8a91a4300b33fb365520d1b3052865b31ac31a6c8e0ce6c2c03e08"
V011_RELEASE_URL = "https://github.com/pyrevo/annotater/releases/tag/v0.1.1"
V011_RELEASE_URL_RE = re.compile(
    re.escape("https://github.com/pyrevo/annotater/releases/tag/v0.1.1") + r"(?![\w.-])"
)
V011_WHEEL_SHA256 = "b852883028c9fa48d01c726b957c095e44b79187b9addbffea96801751b6997a"
V011_SDIST_SHA256 = "0c6b3330dabce81c8481fe44c199502a50c8091f38727388d54d22996e8ffa3f"
V011_VERSION_DOI = "10.5281/zenodo.25419686"
V011_ZENODO_RECORD = "25419686"
V011_POST_MERGE_CI_PYTHON_RUN = "50496731383"
V011_POST_MERGE_CI_DOCS_RUN = "50496731415"


def _read(relpath: str) -> str:
    return (ROOT / relpath).read_text(encoding="utf-8")


def _normalized(text: str) -> str:
    return re.sub(r"\s+", " ", text)


# --- frontend citation source -------------------------------------------


def _js_value(source: str, name: str) -> str:
    match = re.search(rf"{name}:\s*'([^']+)'", source)
    assert match, f"{name!r} not found in frontend/src/citation.js"
    return match.group(1)


def test_frontend_citation_source_has_the_verified_identifiers():
    source = _read("frontend/src/citation.js")
    assert _js_value(source, "conceptDoi") == CONCEPT_DOI
    assert _js_value(source, "versionDoi") == V011_VERSION_DOI
    assert _js_value(source, "version") == "v0.1.1"
    assert _js_value(source, "title") == "AnnotateR"


def test_frontend_citation_source_preserves_author_order():
    source = _read("frontend/src/citation.js")
    das = source.index("family: 'Das'")
    volpe = source.index("family: 'Volpe'")
    assert das < volpe


# --- README -------------------------------------------------------------


def test_readme_documents_both_dois_and_the_zenodo_badge():
    readme = _read("README.md")
    assert CONCEPT_DOI in readme
    assert VERSION_DOI in readme
    assert V011_VERSION_DOI in readme
    assert f"zenodo.org/badge/DOI/{CONCEPT_DOI}.svg" in readme
    assert "Version v0.1.1" in readme
    assert "v0.1.0-rc3" in readme


def test_readme_no_longer_claims_rc2_is_latest_published():
    normalized = _normalized(_read("README.md"))
    assert "latest published image is `0.1.0-rc2`" not in normalized
    assert "latest *published* pre-release image (source commit `4edb362" not in normalized
    assert "latest published image is `0.1.0-rc3`" not in normalized
    assert "`0.1.0-rc3` is the latest *published* pre-release image" in normalized
    assert "latest published pre-release image is `0.1.0-rc3`" in normalized
    assert "ghcr.io/pyrevo/annotater:0.1.0" in normalized
    assert "ghcr.io/pyrevo/annotater:sha-5ec39ef" in normalized
    assert V010_COMMIT in normalized
    assert V010_DIGEST in normalized
    assert V010_RELEASE_URL_RE.search(normalized)
    assert VERSION_DOI in normalized


# --- docs that describe the latest published image ----------------------


@pytest.mark.parametrize(
    "relpath",
    [
        "docs/index.md",
        "docs/limitations.md",
        "docs/technical/scientific-contract.md",
    ],
)
def test_docs_do_not_reference_rc2(relpath: str):
    assert "0.1.0-rc2" not in _read(relpath)


def test_docs_name_rc3_as_the_latest_published_image():
    assert "`0.1.0-rc3`" in _read("docs/index.md")
    assert "`0.1.0-rc3`" in _read("docs/limitations.md")
    assert "`0.1.0-rc3`" in _read("docs/technical/scientific-contract.md")
    deployment = _normalized(_read("docs/deployment.md"))
    assert "0.1.0-rc3 # release-candidate tag (pre-publication testing; latest published RC)" in deployment


def test_mkdocs_home_page_carries_the_citation():
    index = _read("docs/index.md")
    assert CONCEPT_DOI in index
    assert VERSION_DOI in index
    assert V011_VERSION_DOI in index


def test_mkdocs_home_page_top_line_carries_the_v011_version_doi():
    index = _read("docs/index.md")
    top_lines = [
        line for line in index.splitlines() if "Stable release v0.1.1" in line
    ]
    assert top_lines, "docs/index.md must keep its stable-release top line"
    assert f"Version DOI {V011_VERSION_DOI}" in top_lines[0]


# --- release plan -------------------------------------------------------


def test_release_plan_records_rc3_publication():
    normalized = _normalized(_read("docs/release-plan-0.1.0.md"))
    assert RC3_COMMIT in normalized
    assert RC3_DIGEST in normalized
    assert RC3_RUN in normalized
    assert "0.1.0-rc3" in normalized


def test_release_plan_records_release_and_zenodo_dois():
    normalized = _normalized(_read("docs/release-plan-0.1.0.md"))
    assert CONCEPT_DOI in normalized
    assert VERSION_DOI in normalized
    assert RC3_VERSION_DOI in normalized
    assert "releases/tag/v0.1.0-rc3" in normalized
    assert "zenodo.org/records/23415802" in normalized
    assert V010_RELEASE_URL_RE.search(normalized)
    assert "zenodo.org/records/25406141" in normalized


def test_release_plan_records_v010_publication():
    normalized = _normalized(_read("docs/release-plan-0.1.0.md"))
    assert V010_COMMIT in normalized
    assert V010_DIGEST in normalized
    assert V010_GHCR_RUN in normalized
    assert V010_RELEASE_URL_RE.search(normalized)
    assert VERSION_DOI in normalized
    assert CONCEPT_DOI in normalized
    assert V010_WHEEL_SHA256 in normalized
    assert V010_SDIST_SHA256 in normalized
    assert V010_POST_MERGE_CI_RUN in normalized


def test_release_plan_records_v011_publication():
    normalized = _normalized(_read("docs/release-plan-0.1.1.md"))
    assert "### v0.1.1 publication record (verified 2026-12-19)" in normalized
    assert V011_COMMIT in normalized
    assert V011_TAG_OBJECT in normalized
    assert V011_GHCR_RUN in normalized
    assert V011_INDEX_DIGEST in normalized
    assert V011_AMD64_DIGEST in normalized
    assert V011_ARM64_DIGEST in normalized
    assert V011_RELEASE_URL_RE.search(normalized)
    assert V011_VERSION_DOI in normalized
    assert CONCEPT_DOI in normalized
    assert V011_WHEEL_SHA256 in normalized
    assert V011_SDIST_SHA256 in normalized
    assert V011_ZENODO_RECORD in normalized
    assert V011_POST_MERGE_CI_PYTHON_RUN in normalized
    assert V011_POST_MERGE_CI_DOCS_RUN in normalized


def test_release_plan_does_not_present_rc3_as_the_final_release():
    normalized = _normalized(_read("docs/release-plan-0.1.0.md"))
    assert "RC3 is the latest published pre-release" in normalized
    assert "not the final `v0.1.0`" in normalized
    assert "This is a pre-release archive" in normalized
    assert "final `v0.1.0` has not been released" not in normalized


def test_release_plan_keeps_serve_on_rc2():
    normalized = _normalized(_read("docs/release-plan-0.1.0.md"))
    assert "SciLifeLab Serve is running RC2" in normalized
    assert "RC3 has **not** been deployed to Serve" in normalized


# --- CITATION.cff -------------------------------------------------------


def test_citation_cff_authors_and_type():
    cff = _read("CITATION.cff")
    assert "title: \"AnnotateR\"" in cff
    assert "type: software" in cff
    assert "license: BSD-3-Clause" in cff
    assert cff.index("family-names: Das") < cff.index("family-names: Volpe")


def test_citation_cff_records_the_stable_release_version_and_date():
    import tomllib

    cff = _read("CITATION.cff")
    project_version = tomllib.loads(_read("pyproject.toml"))["project"]["version"]
    match = re.search(r'(?m)^version:\s*"([^"]+)"\s*$', cff)
    assert match, "CITATION.cff must record a version"
    version = match.group(1)
    assert version == "v0.1.1"
    assert version in (project_version, f"v{project_version}")
    assert re.search(r'(?m)^date-released:\s*"2026-12-19"\s*$', cff)
    assert not re.search(r"(?m)^doi:", cff)


def test_citation_cff_comment_no_longer_claims_no_release_exists():
    cff = _read("CITATION.cff")
    assert "No git tag" not in cff
    assert "No DOI or publication is claimed" not in cff


# --- v0.1.1 release preparation -----------------------------------------


V011_WHEEL_URL = (
    "https://github.com/pyrevo/annotater/releases/download/v0.1.1/"
    "annotater-0.1.1-py3-none-any.whl"
)


def test_v011_version_metadata_is_single_and_consistent():
    import tomllib

    project_version = tomllib.loads(_read("pyproject.toml"))["project"]["version"]
    assert project_version == "0.1.1"
    from streamlit_app.config import Settings

    assert Settings.VERSION == "0.1.1"
    app = _read("frontend/src/App.jsx")
    assert app.count("meta?.version || '0.1.1'") == 2
    assert "meta?.version || '0.1.0'" not in app


def test_v011_provenance_example_records_the_current_version():
    normalized = _normalized(_read("docs/cli/provenance.md"))
    assert (
        '"annotater": { "version": "0.1.1", '
        '"version_source": "installed-metadata" }'
    ) in normalized


def test_changelog_records_the_v011_patch_release():
    changelog = _read("CHANGELOG.md")
    heading = "## [0.1.1] - 2026-12-19"
    assert re.search(r"(?m)^## \[0\.1\.1\] - 2026-12-19$", changelog)
    assert re.search(r"(?m)^## \[0\.1\.0\] - 2026-12-19$", changelog)
    assert changelog.index(heading) < changelog.index("## [0.1.0] - 2026-12-19")
    section = _normalized(
        changelog[changelog.index(heading):changelog.index("## [0.1.0] - 2026-12-19")]
    )
    for fragment in (
        "### Fixed",
        "### Documentation",
        "### Known limitations / not included",
        "GFF3/GTF attribute extraction",
        "whole-key",
        "previous_gene_id=OLD1;gene_id=NEW1",
        "not generally invalid",
        "VCF `INFO/END`",
        "MalformedFileError",
        "END=.",
        "BEDTools `closest`",
        "`-t all`",
        "Cross-engine parity",
        "not independent validation",
        "golden baseline",
        "PyPI",
        "0.1.0-rc2",
        "Windows",
        "Python 3.12",
        "docs/benchmark.md",
    ):
        assert fragment in section, fragment


def test_v011_install_and_release_docs_reference_the_patch_release():
    docs = {
        "README.md": _normalized(_read("README.md")),
        "QUICKSTART.md": _normalized(_read("QUICKSTART.md")),
        "docs/index.md": _normalized(_read("docs/index.md")),
        "docs/getting-started/quick-start.md": _normalized(
            _read("docs/getting-started/quick-start.md")
        ),
        "docs/cli/overview.md": _normalized(_read("docs/cli/overview.md")),
        "docs/deployment.md": _normalized(_read("docs/deployment.md")),
        "docs/technical/scientific-contract.md": _normalized(
            _read("docs/technical/scientific-contract.md")
        ),
    }
    for relpath in (
        "README.md",
        "QUICKSTART.md",
        "docs/index.md",
        "docs/getting-started/quick-start.md",
        "docs/deployment.md",
    ):
        assert "ghcr.io/pyrevo/annotater:0.1.1" in docs[relpath], relpath
    for relpath in (
        "README.md",
        "QUICKSTART.md",
        "docs/index.md",
        "docs/deployment.md",
        "docs/technical/scientific-contract.md",
    ):
        assert "ghcr.io/pyrevo/annotater:sha-6c51989" in docs[relpath], relpath
        assert V011_COMMIT in docs[relpath], relpath
        assert V011_INDEX_DIGEST in docs[relpath], relpath
    for relpath in (
        "README.md",
        "QUICKSTART.md",
        "docs/index.md",
        "docs/cli/overview.md",
    ):
        assert V011_WHEEL_URL in docs[relpath], relpath
    for relpath in ("README.md", "QUICKSTART.md", "docs/index.md"):
        assert "No v0.1.1 image has been deployed to SciLifeLab Serve" in docs[relpath], relpath
        assert "https://github.com/pyrevo/annotater/releases/tag/v0.1.1" in docs[relpath], relpath
    assert "AnnotateR v0.1.1 is the current stable release" in docs["README.md"]
    assert "published v0.1.1" in docs["QUICKSTART.md"]
    assert "stable `v0.1.1` release" in docs["QUICKSTART.md"]
    assert "**Stable release v0.1.1 (2026-12-19)**" in docs["docs/index.md"]
    assert "manual for AnnotateR v0.1.1" in docs["docs/index.md"]


def test_v011_release_plan_exists_and_covers_scope_inputs_and_order():
    assert (ROOT / "docs/release-plan-0.1.1.md").is_file()
    plan = _normalized(_read("docs/release-plan-0.1.1.md"))
    assert "# v0.1.1 release plan and record" in plan
    for heading in (
        "## Current release state",
        "## Release scope",
        "## Affected input classes and scientific implications",
        "## Authorized release order",
        "## Not authorized / deferred",
        "## Publication record",
        "## Preparation record (2026-12-19)",
    ):
        assert heading in plan, heading
    for fragment in (
        "F1",
        "F2",
        "F3",
        "F4",
        "previous_gene_id",
        "protein_ID",
        "INFO/END",
        "not generally invalid",
        "golden baseline",
        "image_tag: 0.1.1",
        "v0.1.1",
        "SHA256SUMS",
        "Zenodo",
        "release-ghcr",
        "`latest`",
        "PyPI",
        "SciLifeLab Serve",
        "2026-12-19",
    ):
        assert fragment in plan, fragment
    for token in ("TBD", "TODO", "XXX"):
        assert not re.search(rf"\b{token}\b", plan), token


def test_v011_release_plan_is_excluded_from_the_site_build():
    mkdocs = _read("mkdocs.yml")
    exclude = mkdocs.split("exclude_docs: |", 1)[1].split("theme:", 1)[0]
    assert "release-plan-0.1.1.md" in exclude
    assert "release-plan-0.1.0.md" in exclude
    assert "release-plan-0.1.1.md" not in mkdocs.split("nav:", 1)[1]


def test_v011_docs_state_v010_results_are_not_generally_invalid():
    for relpath in ("README.md", "docs/limitations.md", "docs/release-plan-0.1.1.md"):
        text = _normalized(_read(relpath))
        lowered = text.lower()
        assert "not generally invalid" in text, relpath
        # Both affected input classes must be named, not just the GFF one.
        assert "previous_gene_id" in text, relpath
        assert "INFO/END" in text, relpath
        assert "coordinates" in lowered, relpath
        assert "span" in lowered, relpath


def test_v011_frontend_citation_uses_the_verified_v011_doi():
    source = _read("frontend/src/citation.js")
    assert _js_value(source, "version") == "v0.1.1"
    assert _js_value(source, "versionDoi") == V011_VERSION_DOI
    assert _js_value(source, "conceptDoi") == CONCEPT_DOI


def test_plan_marks_a1_and_a2_completed():
    plan = _normalized(_read("PLAN.md"))
    assert "**A1 — Scientific correctness maintenance — Status: COMPLETED (2026-12-19).**" in plan
    assert "**A2 — Corrected patch release — Status: COMPLETED (2026-12-19).**" in plan
    assert "Dependencies: A2 depends on A1" in plan
    assert "Provisional next release: `v0.1.1`" not in plan
    context = _normalized(_read("CONTEXT.md"))
    assert "## Record: A1 closure and v0.1.1 release preparation (2026-12-19)" in context
    assert "#117" in context
    assert "release/v0.1.1-prep" in context
    assert "## Record: v0.1.1 patch release published (2026-12-19)" in context
    assert V011_COMMIT in context
    assert V011_VERSION_DOI in context


def test_citation_cff_validates_if_validator_available():
    validator = shutil.which("cffconvert")
    if validator is None:
        fallback = Path.home() / ".local" / "bin" / "cffconvert"
        validator = str(fallback) if fallback.exists() else None
    if validator is None:
        pytest.skip("cffconvert not installed; schema validation skipped")

    result = subprocess.run(
        [validator, "--validate", "-i", str(ROOT / "CITATION.cff")],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
