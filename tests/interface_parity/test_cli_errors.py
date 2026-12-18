"""CLI error-class parity (M3.3d).

Maps the ADR 0003 error matrix onto CLI invocations and asserts the CLI
preserves the error class parity: exit 2 <-> HTTP 400 (validation, parsing,
mapping, export restriction, chromosome-source conflict), and exit 1 <->
HTTP 5xx for backend execution failures.  Golden API baseline files are
read-only inputs.
"""

from __future__ import annotations

import pytest

from streamlit_app import api_server, cli
from streamlit_app.api_server import app
from streamlit_app.api_sessions import SessionStore
from streamlit_app.core.execution import AnnotationExecutionError

from tests.revision_client import RevisionClient

from .adapters import ApiAdapter
from .cases import CUSTOM_MAPPING_BYTES, ERROR_CASES, upload_action
from .cli_adapter import load_golden_cases, run_cli

GOLDEN_ERRORS = load_golden_cases("errors")
ERROR_BY_ID = {case.id: case for case in ERROR_CASES}

_CUSTOM_QUERY_CSV = (
    b"Chromosome,Start,End,Strand,Name\nchr1,100,200,+,q1\n"
)
_BAD_VCF = (
    b"##fileformat=VCFv4.2\n"
    b"#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
    b"chr1\tnotnum\tv1\tA\tT\t50\tPASS\t.\n"
)


def _write(directory, name, content):
    path = directory / name
    path.write_bytes(content)
    return path


def _valid_files(directory):
    query = _write(directory, "query.bed", b"chr1\t10\t20\n")
    annot = _write(directory, "annot.bed", b"chr1\t15\t25\n")
    return query, annot


def _base_argv(query, annot, output, *, engine="polars-bio"):
    argv = [
        "annotate",
        "--query",
        str(query),
        "--annotation",
        str(annot),
        "--output",
        str(output),
    ]
    if engine is not None:
        argv += ["--engine", engine]
    return argv


def _build(case_id, directory, output_path):
    """Return (argv, message_contains_core_probe)."""
    query, annot = _valid_files(directory)

    if case_id == "upload_bed_inverted_coordinates":
        bad = _write(directory, "bad.bed", b"chr1\t100\t50\n")
        return _base_argv(bad, annot, output_path), True
    if case_id == "upload_bed_non_numeric_start":
        bad = _write(directory, "bad.bed", b"chr1\tnotnum\t20\n")
        return _base_argv(bad, annot, output_path), True
    if case_id == "upload_gff_wrong_field_count":
        bad = _write(directory, "bad.gff3", b"chr1\tsrc\tgene\n")
        return _base_argv(bad, annot, output_path), True
    if case_id == "upload_vcf_bad_pos":
        bad = _write(directory, "bad.vcf", _BAD_VCF)
        return _base_argv(bad, annot, output_path), True
    if case_id == "apply_mapping_missing_column":
        custom = _write(directory, "q.csv", _CUSTOM_QUERY_CSV)
        argv = _base_argv(custom, annot, output_path)
        return (
            [*argv, "--query-chr-col", "Nope", "--query-start-col", "Start", "--query-end-col", "End"],
            False,
        )
    if case_id == "apply_mapping_duplicate_roles":
        custom = _write(directory, "q.csv", _CUSTOM_QUERY_CSV)
        argv = _base_argv(custom, annot, output_path)
        return (
            [
                *argv,
                "--query-chr-col",
                "Chromosome",
                "--query-start-col",
                "Chromosome",
                "--query-end-col",
                "End",
            ],
            True,
        )
    if case_id == "apply_mapping_invalid_start_value":
        custom = _write(directory, "q.tsv", b"chrom\tpos\nchr1\tnotanumber\n")
        argv = _base_argv(custom, annot, output_path)
        return (
            [*argv, "--query-chr-col", "chrom", "--query-start-col", "pos"],
            True,
        )
    if case_id == "custom_query_without_mapping_execute":
        custom = _write(directory, "q.csv", _CUSTOM_QUERY_CSV)
        return _base_argv(custom, annot, output_path), False
    if case_id == "custom_annotation_without_canonical_columns_execute":
        query, _annot = _valid_files(directory)
        custom_annot = _write(
            directory, "a.csv", b"Chromosome,Start,End\nchr1,10,20\n"
        )
        return _base_argv(query, custom_annot, output_path), True
    if case_id == "execute_invalid_engine":
        return _base_argv(query, annot, output_path, engine="nope"), False
    if case_id == "execute_invalid_mode":
        argv = _base_argv(query, annot, output_path)
        return [*argv, "--mode", "sideways"], False
    if case_id == "execute_invalid_join":
        argv = _base_argv(query, annot, output_path)
        return [*argv, "--join", "outer"], False
    if case_id == "export_unsupported_format":
        bad_output = directory / "out.parquet"
        return _base_argv(query, annot, bad_output), False
    if case_id == "export_vcf_without_vcf_query":
        vcf_output = directory / "out.vcf"
        return _base_argv(query, annot, vcf_output), False
    if case_id == "registry_source_conflict":
        mapping = _write(directory, "mapping.tsv", CUSTOM_MAPPING_BYTES)
        argv = _base_argv(query, annot, output_path)
        return (
            [
                *argv,
                "--assembly",
                "GRCh38",
                "--chrom-mapping",
                str(mapping),
                "--chr-naming",
                "ensembl",
            ],
            False,
        )
    raise AssertionError(f"unmapped error case {case_id}")


CLI_ERROR_CASE_IDS = tuple(
    case_id
    for case_id in GOLDEN_ERRORS
    if case_id != "apply_mapping_no_query_loaded"
)


@pytest.mark.parametrize("case_id", CLI_ERROR_CASE_IDS)
def test_cli_error_case_matches_api_400_class(case_id, tmp_path):
    golden = GOLDEN_ERRORS[case_id]
    statuses = [step.get("status") for step in golden["steps"].values()]
    assert 400 in statuses, statuses
    assert set(statuses) <= {200, 400}, statuses

    cli_dir = tmp_path / "cli"
    cli_dir.mkdir()
    output_path = cli_dir / "out.tsv"
    argv, contains_core_message = _build(case_id, cli_dir, output_path)
    run = run_cli(argv)

    assert run.exit_code == 2, (run.stdout, run.stderr)
    assert run.stdout == ""
    assert run.stderr
    assert not output_path.exists()

    expected_output = cli_dir / ("out.parquet" if case_id == "export_unsupported_format" else "out.vcf" if case_id == "export_vcf_without_vcf_query" else "out.tsv")
    assert not expected_output.exists()

    case = ERROR_BY_ID[case_id]
    if contains_core_message and case.core_probe is not None:
        probe_dir = tmp_path / "probe"
        probe_dir.mkdir()
        with pytest.raises(case.core_error) as error_info:
            case.core_probe(probe_dir)
        assert str(error_info.value) in run.stderr

    if case_id == "custom_query_without_mapping_execute":
        for column in ("Chromosome", "Start", "End", "Strand", "Name"):
            assert column in run.stderr
    elif case_id == "apply_mapping_missing_column":
        assert "Nope" in run.stderr and "not a column" in run.stderr
    elif case_id == "export_vcf_without_vcf_query":
        assert golden["steps"]["export_vcf"]["body"]["detail"] in run.stderr
    elif case_id == "export_unsupported_format":
        for extension in (".csv", ".tsv", ".xlsx", ".vcf"):
            assert extension in run.stderr
    elif case_id == "registry_source_conflict":
        assert "--assembly" in run.stderr and "--chrom-mapping" in run.stderr


def test_cli_exit_1_matches_api_5xx_on_execution_failure(
    api_client, tmp_path, monkeypatch
):
    # --- CLI side: a backend execution failure is exit 1, no output ---
    cli_dir = tmp_path / "cli"
    cli_dir.mkdir()
    query, annot = _valid_files(cli_dir)
    output_path = cli_dir / "out.tsv"

    def failing_execute(_request):
        raise AnnotationExecutionError(
            "backend exploded",
            engine_label="Polars-Bio",
            mode="overlap",
            join="left",
        )

    real_cli_execute = cli.execute_annotation
    monkeypatch.setattr(cli, "execute_annotation", failing_execute)
    run = run_cli(_base_argv(query, annot, output_path))
    monkeypatch.setattr(cli, "execute_annotation", real_cli_execute)

    assert run.exit_code == 1, (run.stdout, run.stderr)
    assert "backend exploded" in run.stderr
    assert run.stdout == ""
    assert not output_path.exists()

    # --- API side: the same failure class is HTTP 5xx ---
    monkeypatch.setattr(api_server, "store", SessionStore())
    client = RevisionClient(app)
    try:
        adapter = ApiAdapter(client)
        adapter.run_actions(
            [
                upload_action(
                    "query", "q.bed", b"chr1\t10\t20\n", "Auto-detect",
                    label="upload_query",
                ),
                upload_action(
                    "annot", "a.bed", b"chr1\t15\t25\n", "Auto-detect",
                    label="upload_annot",
                ),
            ]
        )
        monkeypatch.setattr(
            api_server, "execute_annotation_core", failing_execute
        )
        response = client.post(
            "/api/execute", json={"engine": "polars-bio", "mode": "overlap"}
        )
    finally:
        client.close()

    assert response.status_code == 500, response.text
    assert response.json()["detail"] == "backend exploded"
