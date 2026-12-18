"""Installed-console-script subprocess smoke (ADR 0003 testing strategy).

Runs the real ``annotater`` console script in a subprocess from a directory
outside the checkout with an empty ``PYTHONPATH``.  In environments where the
console script is not installed into this interpreter's environment (for
example a shared development interpreter whose package metadata predates the
entry point), the smoke is explicitly skipped with the reason; the
packaging-contract CI job installs the wheel from scratch and runs the same
console-script smoke unconditionally.
"""

from __future__ import annotations

import importlib.metadata as importlib_metadata
import os
import subprocess
import sys
from pathlib import Path

import pytest

from streamlit_app.core.engine_registry import engine_available

from .cases import SOURCE_DATE_EPOCH


def test_installed_console_script_runs_version_help_and_annotation(tmp_path):
    script = Path(sys.executable).with_name("annotater")
    if not script.is_file():
        pytest.skip(
            "annotater console script is not installed in this interpreter "
            f"({script}); the packaging-contract CI job runs this smoke "
            "against the installed wheel"
        )
    if not engine_available("polars-bio"):
        pytest.skip("polars-bio engine unavailable")

    query = tmp_path / "query.bed"
    query.write_bytes(b"chr1\t100\t200\tq1\n")
    annot = tmp_path / "annot.gff3"
    annot.write_bytes(
        b"##gff-version 3\n"
        b"chr1\tsrc\tgene\t150\t250\t.\t+\t.\tID=g1\n"
    )
    output = tmp_path / "result.tsv"

    env = os.environ.copy()
    env["PYTHONPATH"] = ""
    env["SOURCE_DATE_EPOCH"] = SOURCE_DATE_EPOCH

    version = subprocess.run(
        [str(script), "--version"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert version.returncode == 0, version.stdout + version.stderr
    try:
        expected_version = importlib_metadata.version("annotater")
    except importlib_metadata.PackageNotFoundError:
        expected_version = "source-uninstalled"
    assert version.stdout.strip() == f"annotater {expected_version}"
    assert version.stderr == ""

    help_result = subprocess.run(
        [str(script), "annotate", "--help"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert help_result.returncode == 0, help_result.stdout + help_result.stderr
    assert "--query" in help_result.stdout
    assert "--engine" in help_result.stdout
    assert "--provenance" not in help_result.stdout
    assert help_result.stderr == ""

    run = subprocess.run(
        [
            str(script),
            "annotate",
            "--query",
            str(query),
            "--annotation",
            str(annot),
            "--engine",
            "polars-bio",
            "--output",
            str(output),
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    assert run.stdout == ""
    assert run.stderr == ""
    lines = output.read_text("utf-8").splitlines()
    assert len(lines) == 2
    header = lines[0].split("\t")
    assert header[:3] == ["coord_chr", "coord_start", "coord_end"]
    row = dict(zip(header, lines[1].split("\t")))
    assert row["coord_chr"] == "chr1"
    assert row["coord_start"] == "100"
    assert row["coord_end"] == "200"
    assert row["annot_feature"] == "gene"
    assert row["has_overlap"] == "True"
