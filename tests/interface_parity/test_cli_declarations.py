"""CLI declaration/provenance parity (M3.3d).

Maps the ADR 0003 declaration cases (extension-neutral coordinate
declarations, the custom single-position end-from-start rule, custom
canonical annotation normalization) onto CLI invocations and asserts the CLI
reproduces the committed API golden provenance (``source_coordinate_system``
per side) and first-row values.
"""

from __future__ import annotations

import pytest

from .cli_adapter import load_golden_cases, run_cli
from .cases import DECLARATION_CASES

GOLDEN = load_golden_cases("declarations")

_TSV_BED_LIKE = b"chr1\t100\t200\n"
_CUSTOM_SINGLE_POSITION = b"chrom\tpos\nchr2\t50\n"
_CUSTOM_CANONICAL_ANNOT = b"chr,start,end,strand,feature\nchr1,80,220,+,gene\n"
_VALID_BED_ANNOT = b"chr1\t0\t300\n"
_VALID_BED_QUERY = b"chr1\t0\t300\n"
_VALID_BED_CHR2 = b"chr2\t0\t100\n"


def _plain(value):
    return value.item() if hasattr(value, "item") else value


def _build_case(case_id, directory):
    """Return argv without the output flag for one declaration case."""
    query = directory / f"{case_id}_query.tsv"
    annot = directory / f"{case_id}_annot.tsv"
    mapping_args = []

    if case_id == "tsv_query_auto_detect":
        query.write_bytes(_TSV_BED_LIKE)
        annot.write_bytes(_VALID_BED_ANNOT)
        coord_args = ["--query-coordinates", "auto"]
    elif case_id == "tsv_query_declared_one_based":
        query.write_bytes(_TSV_BED_LIKE)
        annot.write_bytes(_VALID_BED_ANNOT)
        coord_args = ["--query-coordinates", "1-based"]
    elif case_id == "tsv_annot_auto_detect":
        query.write_bytes(_VALID_BED_QUERY)
        annot.write_bytes(_TSV_BED_LIKE)
        coord_args = ["--annotation-coordinates", "auto"]
    elif case_id == "tsv_annot_declared_one_based":
        query.write_bytes(_VALID_BED_QUERY)
        annot.write_bytes(_TSV_BED_LIKE)
        coord_args = ["--annotation-coordinates", "1-based"]
    elif case_id in (
        "custom_mapping_single_position_auto_detect",
        "custom_mapping_single_position_one_based",
    ):
        query.write_bytes(_CUSTOM_SINGLE_POSITION)
        annot.write_bytes(_VALID_BED_CHR2)
        declared = (
            "auto"
            if case_id == "custom_mapping_single_position_auto_detect"
            else "1-based"
        )
        coord_args = ["--query-coordinates", declared]
        mapping_args = ["--query-chr-col", "chrom", "--query-start-col", "pos"]
    elif case_id in (
        "custom_annotation_canonical_auto_detect",
        "custom_annotation_canonical_one_based",
    ):
        query.write_bytes(_VALID_BED_QUERY)
        annot.write_bytes(_CUSTOM_CANONICAL_ANNOT)
        declared = (
            "auto"
            if case_id == "custom_annotation_canonical_auto_detect"
            else "1-based"
        )
        coord_args = ["--annotation-coordinates", declared]
    else:  # pragma: no cover - guard against new declaration cases
        raise AssertionError(f"unmapped declaration case {case_id}")

    return [
        "annotate",
        "--query",
        str(query),
        "--annotation",
        str(annot),
        "--engine",
        "polars-bio",
        *coord_args,
        *mapping_args,
    ]


def _row_source(run, case_id):
    if case_id.startswith("tsv_query") or case_id.startswith("custom_mapping"):
        return run.request.query
    return run.request.annotation


@pytest.mark.parametrize(
    "case", DECLARATION_CASES, ids=[case.id for case in DECLARATION_CASES]
)
def test_cli_declaration_case_matches_api_golden(case, tmp_path):
    cli_dir = tmp_path / "cli"
    cli_dir.mkdir()
    base = _build_case(case.id, cli_dir)
    output_path = cli_dir / "result.tsv"
    run = run_cli([*base, "--output", str(output_path)])

    assert run.exit_code == 0, (run.stdout, run.stderr)
    assert run.stdout == ""
    assert run.stderr == ""
    assert run.executed

    golden = GOLDEN[case.id]
    role = case.provenance_roles[0]
    key = f"{role}_source_coordinate_system"
    observed_provenance = run.provenance[key]
    assert observed_provenance == golden["provenance"][key]
    assert observed_provenance == case.expected_provenance[role]

    golden_preview_first = golden["steps"][case.preview_step_label]["body"][
        "preview"
    ][0]
    expected_subset = {
        field: golden_preview_first.get(field)
        for field in case.expected_preview_first
    }
    observed_row = _row_source(run, case.id).iloc[0].to_dict()
    observed_subset = {
        field: _plain(observed_row.get(field)) for field in expected_subset
    }
    assert observed_subset == expected_subset
