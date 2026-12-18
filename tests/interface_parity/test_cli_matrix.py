"""CLI parity over the ADR 0003 case matrix (M3.3d).

For every matrix case the CLI is driven through its real entry point
(``cli.main(argv)``) and compared against:

* the framework-free core reference (exact canonical frame including column
  order, row order and dtypes; ``matched_query_count``; provenance per side;
  warnings),
* the committed pre-refactor API golden baseline (canonical preview/columns/
  stats/warnings/normalization/feature-filter/provenance and the export
  observations), where CSV/TSV/VCF are byte-exact (VCF ``##date`` pinned by
  ``SOURCE_DATE_EPOCH``) and XLSX is semantic.

The baseline files are read-only inputs and are never regenerated here.
"""

from __future__ import annotations

import pandas as pd
import pytest

from streamlit_app import api_server
from streamlit_app.core.engine_registry import engine_available

from .adapters import run_core_case
from .cli_adapter import (
    cli_export_observation,
    load_golden_cases,
    matrix_argv,
    run_cli,
    write_matrix_fixtures,
)
from .cases import MATRIX_CASES

EXPORT_FORMATS = ("csv", "tsv", "xlsx", "vcf")
GOLDEN = load_golden_cases("matrix")


@pytest.mark.parametrize(
    "case", MATRIX_CASES, ids=[case.id for case in MATRIX_CASES]
)
def test_cli_matrix_case_matches_core_and_api_golden(case, tmp_path):
    if not engine_available(case.engine):
        pytest.skip(f"{case.engine} engine unavailable")

    core_dir = tmp_path / "core"
    core_dir.mkdir()
    core_run = run_core_case(case, core_dir)

    cli_dir = tmp_path / "cli"
    cli_dir.mkdir()
    query_path, annot_path, mapping_path = write_matrix_fixtures(case, cli_dir)

    golden = GOLDEN[case.id]
    golden_body = golden["steps"]["execute"]["body"]

    for fmt in EXPORT_FORMATS:
        output_path = cli_dir / f"result_{fmt}.{fmt}"
        run = run_cli(
            matrix_argv(
                case,
                query_path=query_path,
                annot_path=annot_path,
                mapping_path=mapping_path,
                output_path=output_path,
            )
        )

        if fmt == "vcf" and core_run.query_format != "vcf":
            # The VCF-query restriction keeps the same 400 <-> exit-2 class.
            golden_vcf = golden["steps"]["export_vcf"]
            assert golden_vcf["status"] == 400
            assert run.exit_code == 2, (run.stdout, run.stderr)
            assert run.stdout == ""
            assert not output_path.exists()
            assert golden_vcf["body"]["detail"] in run.stderr
            continue

        assert run.exit_code == 0, (run.stdout, run.stderr)
        assert run.stdout == ""
        assert run.stderr == ""
        assert run.executed

        # Request shape: explicit engine, no silent fallback, and the
        # documented min_overlap validation-only divergence outside overlap.
        assert run.request.engine == case.engine
        assert run.engine == case.engine
        assert run.outcome.mode == case.mode
        assert run.outcome.join == case.join
        assert run.request.mode == case.mode
        assert run.request.join == case.join
        assert run.request.use_strand == case.use_strand
        assert run.request.feature_types == ("gene",)
        assert run.request.annotation_format == core_run.annot_format
        if case.mode == "overlap":
            assert run.request.min_overlap == float(case.min_overlap)
        else:
            assert run.request.min_overlap is None

        # Canonical frame parity with the core reference (columns, order,
        # values and dtypes all exact).
        pd.testing.assert_frame_equal(
            run.result_df,
            core_run.outcome.result_df,
            check_dtype=True,
            check_exact=True,
        )
        assert run.matched_query_count == core_run.outcome.matched_query_count
        assert run.warnings == [
            warning.as_dict() for warning in core_run.outcome.warnings
        ]
        assert run.provenance == core_run.provenance == golden["provenance"]

        # API golden baseline parity for the scientific report fields.
        assert api_server._clean_df_for_json(run.result_df, 100) == golden_body[
            "preview"
        ]
        assert list(run.result_df.columns) == golden_body["columns"]
        assert len(run.result_df) == golden_body["total_rows"]
        assert (
            run.matched_query_count
            == golden_body["stats"]["matched_query_count"]
        )
        assert run.warnings == golden_body["warnings"]
        assert (
            run.chromosome_normalization
            == golden_body["chromosome_normalization"]
        )
        assert run.feature_filter == golden_body["feature_filter"]

        # Export parity: CLI published bytes vs core reference and API golden.
        golden_export = golden["steps"][f"export_{fmt}"]
        assert golden_export["status"] == 200
        observation = cli_export_observation(output_path, fmt)
        assert observation == core_run.exports[fmt]
        if fmt == "xlsx":
            assert observation["xlsx"] == golden_export["xlsx"]
        else:
            assert observation["text"] == golden_export["text"]
