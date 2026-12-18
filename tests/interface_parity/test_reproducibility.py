"""Repeated-execution reproducibility per engine (ADR 0003 §3, M3.3f).

The same inputs, options, engine and environment must produce the same
canonical result frame and the same exported output on repeated runs. The
matrix harness already verifies interface parity and ordering; this focused
suite runs a small representative subset of the committed matrix cases twice
per engine and compares the two executions directly:

* canonical frames (columns, dtypes, values and row order, exact);
* matched-query counts, warnings and per-side coordinate provenance;
* CSV/TSV/VCF bytes (VCF ``##date`` pinned by the conftest ``SOURCE_DATE_EPOCH``);
* XLSX semantics (the workbook embeds timestamps, so byte equality is not
  claimed; the semantic content must match);
* the provenance record of one repeated run against the published output
  bytes and the exact consumed input bytes, and the executed engine.

No production sorting or other output transformation is introduced for this
test: the comparison is over the committed interface pipeline as-is.
"""

from __future__ import annotations

import hashlib
import json

import pandas as pd
import pytest

from streamlit_app.core import io_runs
from streamlit_app.core.engine_registry import engine_available

from .cases import MATRIX_CASES
from .cli_adapter import (
    cli_export_observation,
    matrix_argv,
    run_cli,
    write_matrix_fixtures,
)

EXPORT_FORMATS = ("csv", "tsv", "xlsx", "vcf")
REPRO_CASE_PREFIXES = (
    "case-01-",  # bedtools, BED overlap
    "case-17-",  # bedtools, VCF within + assembly
    "case-21-",  # bedtools, custom query mapping + custom chromosome mapping
    "case-08-",  # polars-bio, GFF closest stranded inner
    "case-16-",  # polars-bio, VCF contains + custom chromosome mapping
)
REPRO_CASES = tuple(
    case
    for prefix in REPRO_CASE_PREFIXES
    for case in MATRIX_CASES
    if case.id.startswith(prefix)
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_selected_reproducibility_cases_cover_both_engines_and_formats():
    assert len(REPRO_CASES) == len(REPRO_CASE_PREFIXES)
    assert {case.engine for case in REPRO_CASES} == {"bedtools", "polars-bio"}
    assert {case.fixture.query_format for case in REPRO_CASES} >= {
        "bed",
        "gff",
        "vcf",
        "custom",
    }


@pytest.mark.parametrize(
    "case", REPRO_CASES, ids=[case.id for case in REPRO_CASES]
)
def test_repeated_cli_execution_is_reproducible(case, tmp_path):
    if not engine_available(case.engine):
        pytest.skip(f"{case.engine} engine unavailable")

    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    q1, a1, m1 = write_matrix_fixtures(case, first)
    q2, a2, m2 = write_matrix_fixtures(case, second)

    for fmt in EXPORT_FORMATS:
        out1 = first / f"result.{fmt}"
        out2 = second / f"result.{fmt}"
        argv1 = matrix_argv(
            case, query_path=q1, annot_path=a1, mapping_path=m1, output_path=out1
        )
        argv2 = matrix_argv(
            case, query_path=q2, annot_path=a2, mapping_path=m2, output_path=out2
        )
        provenance = None
        if fmt == "tsv":
            provenance = second / "run.json"
            argv2 += ["--provenance", str(provenance)]

        run1 = run_cli(argv1)
        run2 = run_cli(argv2)

        if fmt == "vcf" and case.fixture.query_format != "vcf":
            # VCF-query restriction: same explicit exit-2 failure, no files.
            assert run1.exit_code == run2.exit_code == 2
            assert run1.stdout == run2.stdout == ""
            assert not out1.exists() and not out2.exists()
            continue

        for run, out, directory in (
            (run1, out1, first),
            (run2, out2, second),
        ):
            assert run.exit_code == 0, run.stderr
            assert run.stdout == ""
            assert run.stderr == ""
            assert run.executed
            assert run.engine == case.engine
            assert out.is_file()
            assert list(directory.glob(".annotater-*")) == []

        # Canonical frame, order and dtypes are identical across runs.
        pd.testing.assert_frame_equal(
            run1.result_df, run2.result_df, check_dtype=True, check_exact=True
        )
        assert list(run1.result_df.columns) == list(run2.result_df.columns)
        assert run1.matched_query_count == run2.matched_query_count
        assert run1.warnings == run2.warnings
        assert run1.provenance == run2.provenance
        assert run1.engine == run2.engine == case.engine
        assert run1.request.engine == run2.request.engine == case.engine

        # Export bytes: byte-equal for textual formats, semantic for XLSX.
        assert cli_export_observation(out1, fmt) == cli_export_observation(
            out2, fmt
        )
        if fmt == "xlsx":
            # openpyxl embeds timestamps; semantic equality is the contract.
            assert cli_export_observation(out1, "xlsx")["xlsx"]["rows"] == (
                cli_export_observation(out2, "xlsx")["xlsx"]["rows"]
            )
        else:
            assert out1.read_bytes() == out2.read_bytes()

        if provenance is not None:
            record = json.loads(provenance.read_text("utf-8"))
            assert record["schema"] == "annotater-run-record/1"
            assert record["engine"]["requested"] == case.engine
            assert record["engine"]["executed"] == case.engine
            assert record["engine"]["executed"] != (
                "polars-bio" if case.engine == "bedtools" else "bedtools"
            )
            assert record["inputs"]["query"]["sha256"] == _sha256(
                q2.read_bytes()
            )
            assert record["inputs"]["annotation"]["sha256"] == _sha256(
                a2.read_bytes()
            )
            published = out2.read_bytes()
            assert record["output"]["destination"] == str(out2)
            assert record["output"]["format"] == "tsv"
            assert record["output"]["filter"] == case.export_filter
            assert record["output"]["sha256"] == _sha256(published)
            assert record["output"]["bytes"] == len(published)
            export_df = io_runs.filter_export_rows(
                run2.result_df, case.export_filter
            )
            assert record["statistics"]["result_rows"] == len(
                run2.result_df
            )
            assert record["statistics"]["exported_rows"] == len(export_df)
            assert record["statistics"]["matched_query_count"] == (
                run2.matched_query_count
            )
