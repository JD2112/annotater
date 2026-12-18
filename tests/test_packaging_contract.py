"""Static packaging contract tests for the ADR 0001 distribution split.

ADR 0001 makes AnnotateR a single PyPI distribution with a scientific base
install (CLI + shared core, once the CLI lands in M3.3d) and one optional
application extra, ``annotater[app]``. These tests read ``pyproject.toml``
directly so they are fast, need no build tool or network, and catch a future
edit that re-merges the application stack into the base install, adds a
premature console entry point, or loosens the sdist file set.
"""

from __future__ import annotations

import importlib.util
import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = ROOT / "pyproject.toml"
WORKFLOW = ROOT / ".github" / "workflows" / "python-tests.yml"
SMOKE = ROOT / "scripts" / "packaging_contract_smoke.py"

#: The scientific base runtime: exact pins, every version unchanged by the split.
SCIENTIFIC_BASE = {
    "pandas==3.0.6",
    "numpy==2.5.3",
    "pybedtools==0.12.1",
    "polars==1.44.2",
    "polars-bio==0.38.0",
    "openpyxl==3.1.5",
}

#: The application (web) stack: exact pins, every version unchanged by the split.
APP_EXTRA = {
    "streamlit==1.64.0",
    "plotly==7.1.0",
    "fastapi==0.143.0",
    "python-multipart==0.0.32",
    "anyio==4.15.1",
}

#: Development/tooling pins, plus the self-reference that keeps dev/CI
#: environments installing the application stack the test suite imports.
DEV_EXTRA = {
    "annotater[app]",
    "pytest==9.1.1",
    "pytest-cov==7.1.0",
    "black==26.5.1",
    "ruff==0.16.8",
    "httpx==0.28.1",
    "pyyaml==6.0.3",
}

#: Top-level paths the sdist must never ship.
REQUIRED_SDIST_EXCLUSIONS = {
    "tests",
    "frontend",
    "site",
    "audits",
    "benchmarks",
    "docs",
    "data",
    "node_modules",
    ".venv",
    "venv",
    "scratch",
}


def _pyproject() -> dict:
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))


def _normalised_pattern(pattern: str) -> str:
    return pattern.strip("/")


def test_base_dependencies_are_exactly_the_scientific_stack():
    dependencies = _pyproject()["project"]["dependencies"]
    assert len(dependencies) == len(set(dependencies))
    assert set(dependencies) == SCIENTIFIC_BASE

    names = {requirement.split("==", 1)[0].split("[", 1)[0].strip().lower()
             for requirement in dependencies}
    application_names = {
        "streamlit", "fastapi", "anyio", "plotly", "python-multipart"
    }
    assert names.isdisjoint(application_names), (
        "application dependencies must live in the `app` extra, not the base install"
    )


def test_app_extra_is_exactly_the_application_stack():
    optional = _pyproject()["project"]["optional-dependencies"]
    assert set(optional) == {"app", "dev"}, (
        "ADR 0001 defines exactly one application extra and the existing dev extra"
    )
    assert len(optional["app"]) == len(set(optional["app"]))
    assert set(optional["app"]) == APP_EXTRA


def test_dev_extra_self_references_the_app_extra():
    optional = _pyproject()["project"]["optional-dependencies"]
    assert len(optional["dev"]) == len(set(optional["dev"]))
    assert set(optional["dev"]) == DEV_EXTRA
    assert "annotater[app]" in optional["dev"]


def test_python_metadata_claims_only_the_verified_312_runtime():
    project = _pyproject()["project"]
    assert project["requires-python"] == ">=3.12,<3.15"
    classifiers = project.get("classifiers", [])
    assert "Programming Language :: Python :: 3.12" in classifiers
    for unverified in ("3.13", "3.14", "3.15", "3 :: Only"):
        assert not any(
            classifier.startswith("Programming Language :: Python") and
            unverified in classifier
            for classifier in classifiers
        ), (unverified, classifiers)
    # No blanket "Python :: 3" claim either: only the verified minor version.
    assert "Programming Language :: Python :: 3" not in classifiers


def test_packaging_contract_job_verifies_both_engines_on_all_matrix_runners():
    workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    job = workflow["jobs"]["packaging-contract"]
    assert job["strategy"]["matrix"]["os"] == [
        "ubuntu-latest",
        "macos-latest",
        "macos-26-intel",
    ]
    steps = job["steps"]
    linux = [s for s in steps if "apt-get install -y bedtools" in str(s.get("run", ""))]
    macos = [s for s in steps if "brew install bedtools" in str(s.get("run", ""))]
    assert len(linux) == 1 and linux[0].get("if") == "runner.os == 'Linux'"
    assert len(macos) == 1 and macos[0].get("if") == "runner.os == 'macOS'"
    assert any("packaging_contract_smoke.py" in str(s.get("run", "")) and " cli" in str(s.get("run", "")) for s in steps)
    smoke = SMOKE.read_text(encoding="utf-8")
    assert 'SMOKE_BEDTOOLS_ENGINE = "bedtools"' in smoke
    assert "engine.executed" in smoke or '"executed"' in smoke
    assert '"version_output"' in smoke


def test_runtime_identity_records_actual_machine_and_installed_wheel_tags():
    spec = importlib.util.spec_from_file_location("packaging_contract_smoke", SMOKE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    identity = module._runtime_identity()
    import platform

    assert identity["machine"] == platform.machine()
    assert identity["system"] == platform.system()
    assert identity["python_version"] == platform.python_version()
    assert set(identity["wheel_tags"]) == {"polars-bio", "pybedtools", "pysam"}
    assert identity["wheel_tags"]["polars-bio"], "installed polars-bio WHEEL tag missing"
    assert identity["wheel_tags"]["pybedtools"], "installed pybedtools WHEEL tag missing"


def test_console_entry_point_is_exactly_the_single_annotater_cli():
    project = _pyproject()["project"]
    assert project.get("scripts") == {
        "annotater": "streamlit_app.cli:main"
    }, "M3.3d publishes exactly one console script: annotater = streamlit_app.cli:main"
    assert "gui-scripts" not in project
    entry_points = project.get("entry-points", {})
    assert "console_scripts" not in entry_points
    assert "gui_scripts" not in entry_points


def test_sdist_target_is_configured_minimally():
    data = _pyproject()
    sdist = (
        data.get("tool", {})
        .get("hatch", {})
        .get("build", {})
        .get("targets", {})
        .get("sdist")
    )
    assert isinstance(sdist, dict), (
        "pyproject.toml must configure [tool.hatch.build.targets.sdist]"
    )

    included = {_normalised_pattern(p) for p in sdist.get("include", [])}
    assert included == {
        "streamlit_app",
        "pyproject.toml",
        "README.md",
        "LICENSE",
        "CITATION.cff",
    }

    excluded = {_normalised_pattern(p) for p in sdist.get("exclude", [])}
    assert REQUIRED_SDIST_EXCLUSIONS <= excluded
