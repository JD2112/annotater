"""Thin CLI-specific suite (M3.3d).

Covers the aspects owned by the CLI interface layer rather than the shared
scientific parity harness: argparse grammar/usage errors, exit codes,
installed-metadata version reporting, import purity, feature-filter and
min_overlap forwarding, output safety (atomic write, no silent overwrite,
alias refusal, no output on failure, temp cleanup), stdout/stderr separation,
and the fatal broken-pipe path.
"""

from __future__ import annotations

import ast
import contextlib
import csv
import io
import os
import subprocess
import sys
from pathlib import Path

import pytest

from streamlit_app import cli
from streamlit_app.core import engine_registry, execution
from streamlit_app.core.engine_registry import unavailable_message

ROOT = Path(__file__).resolve().parents[1]
CUSTOM_MAPPING_BYTES = (
    b"assembly\tucsc\tensembl\tgenbank\trefseq\n"
    b"1\tchr1\t1\tCM000001.1\tNC_000001.1\n"
    b"2\tchr2\t2\tCM000002.1\tNC_000002.1\n"
    b"MT\tchrM\tMT\tNC_000023.1\tNC_012920.1\n"
)
QUERY_BED = b"chr1\t100\t200\tq1\n"
ANNOT_BED = b"chr1\t150\t250\tg1\n"
GFF_ANNOT = (
    b"##gff-version 3\n"
    b"chr1\tsrc\tgene\t1\t300\t.\t+\t.\tID=g1\n"
    b"chr1\tsrc\texon\t1\t300\t.\t+\t.\tID=e1\n"
    b"chr1\tsrc\tmRNA\t1\t300\t.\t+\t.\tID=t1\n"
)


def _run(capsys, argv):
    code = cli.main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


@pytest.fixture()
def files(tmp_path):
    query = tmp_path / "query.bed"
    query.write_bytes(QUERY_BED)
    annot = tmp_path / "annot.bed"
    annot.write_bytes(ANNOT_BED)
    return tmp_path, query, annot


def _argv(query, annot, output, *extra, engine="polars-bio"):
    return [
        "annotate",
        "--query",
        str(query),
        "--annotation",
        str(annot),
        "--engine",
        engine,
        "--output",
        str(output),
        *extra,
    ]


def _tsv_rows(path: Path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


# ---------------------------------------------------------------------------
# Import purity and package entry metadata
# ---------------------------------------------------------------------------


FORBIDDEN_MODULES = (
    "fastapi",
    "starlette",
    "streamlit",
    "plotly",
    "anyio",
    "streamlit_app.api_server",
    "streamlit_app.api_sessions",
    "streamlit_app.api_registry",
)


def test_cli_source_imports_no_web_or_http_stack():
    source = (ROOT / "streamlit_app" / "cli.py").read_text("utf-8")
    tree = ast.parse(source)
    forbidden_roots = {"fastapi", "starlette", "streamlit", "plotly", "anyio",
                       "http", "urllib", "requests"}
    forbidden_modules = {
        "streamlit_app.api_server",
        "streamlit_app.api_sessions",
        "streamlit_app.api_registry",
    }
    forbidden_names = {"api_server", "api_sessions", "api_registry"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".")[0] not in forbidden_roots, alias.name
                assert alias.name not in forbidden_modules, alias.name
                assert not alias.name.startswith("streamlit_app.api_"), alias.name
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            assert module.split(".")[0] not in forbidden_roots, module
            assert module not in forbidden_modules, module
            assert not module.startswith("streamlit_app.api_"), module
            for alias in node.names:
                assert alias.name not in forbidden_names, alias.name


def test_importing_cli_does_not_load_the_web_stack():
    code = (
        "import sys, streamlit_app.cli\n"
        f"bad = [name for name in {FORBIDDEN_MODULES!r} if name in sys.modules]\n"
        "print(','.join(bad))\n"
        "raise SystemExit(1 if bad else 0)\n"
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_version_comes_from_installed_metadata(monkeypatch, capsys):
    seen = []

    def fake_version(name):
        seen.append(name)
        return "9.9.9-probe"

    monkeypatch.setattr(cli.metadata, "version", fake_version)
    code, stdout, stderr = _run(capsys, ["--version"])
    assert code == 0
    assert seen == ["annotater"]
    assert stdout.strip() == "annotater 9.9.9-probe"
    assert stderr == ""


def test_version_without_installed_metadata_uses_source_marker(monkeypatch, capsys):
    def missing(name):
        raise cli.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(cli.metadata, "version", missing)
    code, stdout, stderr = _run(capsys, ["--version"])
    assert code == 0
    assert stdout.strip() == "annotater source-uninstalled"
    assert not any(ch.isdigit() for ch in stdout)
    assert stderr == ""


def test_version_matches_the_environment_metadata(capsys):
    try:
        expected = cli.metadata.version("annotater")
    except cli.metadata.PackageNotFoundError:
        expected = "source-uninstalled"
    code, stdout, stderr = _run(capsys, ["--version"])
    assert code == 0
    assert stdout.strip() == f"annotater {expected}"
    assert stderr == ""


# ---------------------------------------------------------------------------
# Grammar, help and usage errors
# ---------------------------------------------------------------------------


def test_help_shows_the_frozen_grammar_without_provenance(capsys):
    code, stdout, stderr = _run(capsys, ["--help"])
    assert code == 0
    assert "annotate" in stdout
    assert "--version" in stdout
    assert stderr == ""

    code, stdout, stderr = _run(capsys, ["annotate", "--help"])
    assert code == 0
    for flag in (
        "--query",
        "--annotation",
        "--engine",
        "--mode",
        "--join",
        "--feature-type",
        "--no-feature-filter",
        "--use-strand",
        "--min-overlap",
        "--query-coordinates",
        "--annotation-coordinates",
        "--query-chr-col",
        "--query-start-col",
        "--query-end-col",
        "--query-strand-col",
        "--assembly",
        "--chrom-mapping",
        "--chr-naming",
        "--output",
        "--output-format",
        "--filter",
        "--force",
    ):
        assert flag in stdout, flag
    assert "--provenance" not in stdout
    assert stderr == ""


def test_missing_or_unknown_subcommand_is_exit_2(capsys):
    for argv in ([], ["bogus"]):
        code, stdout, stderr = _run(capsys, argv)
        assert code == 2, argv
        assert stdout == ""
        assert "usage:" in stderr


def test_missing_required_options_are_exit_2(files, capsys):
    _dir, query, annot = files
    output = _dir / "out.tsv"
    full = _argv(query, annot, output)
    # Required: --query, --annotation, --engine, --output (and a subcommand).
    for flag in ("--query", "--annotation", "--engine", "--output"):
        tokens = list(full)
        index = tokens.index(flag)
        del tokens[index : index + 2]
        code, stdout, stderr = _run(capsys, tokens)
        assert code == 2, flag
        assert stdout == ""
        assert "usage:" in stderr


def test_invalid_choice_values_are_exit_2(files, capsys):
    _dir, query, annot = files
    output = _dir / "out.tsv"
    for extra in (
        ["--mode", "sideways"],
        ["--join", "outer"],
        ["--filter", "nope"],
        ["--chr-naming", "nope"],
        ["--query-coordinates", "nope"],
        ["--annotation-coordinates", "2-based"],
    ):
        code, stdout, _stderr = _run(capsys, _argv(query, annot, output, *extra))
        assert code == 2, extra
        assert stdout == ""
        assert not output.exists()


def test_provenance_flag_does_not_exist(files, capsys):
    _dir, query, annot = files
    output = _dir / "out.tsv"
    provenance = _dir / "run.json"
    code, stdout, stderr = _run(
        capsys, _argv(query, annot, output, "--provenance", str(provenance))
    )
    assert code == 2
    assert stdout == ""
    assert not output.exists()
    assert not provenance.exists()
    assert "unrecognized arguments" in stderr


# ---------------------------------------------------------------------------
# Output destination rules and output safety
# ---------------------------------------------------------------------------


def test_successful_annotation_writes_only_the_destination(files, capsys):
    directory, query, annot = files
    output = directory / "out.tsv"
    code, stdout, stderr = _run(capsys, _argv(query, annot, output))
    assert code == 0, stderr
    assert stdout == ""
    assert stderr == ""
    rows = _tsv_rows(output)
    assert len(rows) == 1
    assert rows[0]["coord_chr"] == "chr1"
    assert rows[0]["coord_start"] == "100"
    assert rows[0]["coord_end"] == "200"
    assert rows[0]["annot_chr"] == "chr1"
    assert rows[0]["has_overlap"] == "True"
    assert list(directory.glob(".annotater-*")) == []


def test_existing_destination_is_refused_without_force(files, capsys):
    directory, query, annot = files
    output = directory / "out.tsv"
    output.write_text("precious existing result\n", encoding="utf-8")
    code, stdout, stderr = _run(capsys, _argv(query, annot, output))
    assert code == 2
    assert stdout == ""
    assert output.read_text("utf-8") == "precious existing result\n"
    assert "--force" in stderr
    assert list(directory.glob(".annotater-*")) == []


def test_existing_destination_is_atomically_replaced_with_force(files, capsys):
    directory, query, annot = files
    output = directory / "out.tsv"
    output.write_text("old\n", encoding="utf-8")
    code, stdout, stderr = _run(capsys, _argv(query, annot, output, "--force"))
    assert code == 0, stderr
    assert stdout == ""
    assert output.read_text("utf-8") != "old\n"
    assert _tsv_rows(output)[0]["coord_chr"] == "chr1"
    assert list(directory.glob(".annotater-*")) == []


def test_failed_run_leaves_existing_destination_untouched(files, capsys, tmp_path):
    directory, _query, annot = files
    output = directory / "out.tsv"
    output.write_text("precious\n", encoding="utf-8")
    bad_query = tmp_path / "bad.bed"
    bad_query.write_bytes(b"chr1\t100\t50\n")

    code, stdout, stderr = _run(
        capsys, _argv(bad_query, annot, output, "--force")
    )
    assert code == 2
    assert stdout == ""
    assert "end > start" in stderr
    assert output.read_text("utf-8") == "precious\n"

    fresh = directory / "fresh.tsv"
    code, stdout, stderr = _run(capsys, _argv(bad_query, annot, fresh))
    assert code == 2
    assert not fresh.exists()
    assert list(directory.glob(".annotater-*")) == []


def test_no_feature_match_is_exit_2_and_writes_nothing(files, capsys):
    directory, query, _annot = files
    gff = directory / "annot.gff3"
    gff.write_bytes(GFF_ANNOT)
    output = directory / "out.tsv"
    output.write_text("precious\n", encoding="utf-8")
    code, stdout, stderr = _run(
        capsys,
        _argv(query, gff, output, "--feature-type", "CDS", "--force"),
    )
    assert code == 2
    assert stdout == ""
    assert "No annotations match" in stderr
    assert output.read_text("utf-8") == "precious\n"
    assert list(directory.glob(".annotater-*")) == []


def test_publication_failure_preserves_destination_and_cleans_temp(
    files, capsys, monkeypatch
):
    directory, query, annot = files
    output = directory / "out.tsv"
    output.write_text("precious\n", encoding="utf-8")

    def failing_replace(src, dst):
        raise OSError("simulated publish failure")

    monkeypatch.setattr(cli.os, "replace", failing_replace)
    code, stdout, stderr = _run(capsys, _argv(query, annot, output, "--force"))
    assert code == 1
    assert stdout == ""
    assert "failed to write output" in stderr or "simulated publish failure" in stderr
    assert output.read_text("utf-8") == "precious\n"
    assert list(directory.glob(".annotater-*")) == []


def test_unwritable_destination_directory_is_exit_1(files, capsys):
    directory, query, annot = files
    output = directory / "missing-subdir" / "out.tsv"
    code, stdout, stderr = _run(capsys, _argv(query, annot, output))
    assert code == 1
    assert stdout == ""
    assert "failed to write output" in stderr
    assert not output.exists()


def test_output_path_is_a_directory_is_refused(files, capsys):
    directory, query, annot = files
    output = directory / "outdir.tsv"
    output.mkdir()
    code, stdout, stderr = _run(capsys, _argv(query, annot, output))
    assert code == 2
    assert stdout == ""
    assert "directory" in stderr


def test_output_aliasing_inputs_is_refused_even_with_force(tmp_path, capsys):
    query = tmp_path / "query.tsv"
    annot = tmp_path / "annot.tsv"
    query.write_bytes(b"chr1\t100\t200\n")
    annot.write_bytes(b"chr1\t150\t250\n")
    query_original = query.read_bytes()
    annot_original = annot.read_bytes()

    # Direct alias: output path is the query file.
    code, _stdout, stderr = _run(
        capsys, _argv(query, annot, query, "--force")
    )
    assert code == 2
    assert "alias" in stderr
    assert query.read_bytes() == query_original

    # Relative-path alias with a non-existent intermediate component.
    relative_alias = tmp_path / "missing" / ".." / "query.tsv"
    code, _stdout, stderr = _run(
        capsys, _argv(query, annot, relative_alias, "--force")
    )
    assert code == 2
    assert "alias" in stderr
    assert query.read_bytes() == query_original

    # Symlink alias to the annotation file.
    link = tmp_path / "link.tsv"
    link.symlink_to(annot)
    code, _stdout, stderr = _run(capsys, _argv(query, annot, link, "--force"))
    assert code == 2
    assert "alias" in stderr
    assert annot.read_bytes() == annot_original
    assert link.is_symlink()

    # Alias to the custom chromosome mapping file.
    mapping = tmp_path / "mapping.tsv"
    mapping.write_bytes(CUSTOM_MAPPING_BYTES)
    mapping_original = mapping.read_bytes()
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            mapping,
            "--force",
            "--chrom-mapping",
            str(mapping),
            "--chr-naming",
            "ensembl",
        ),
    )
    assert code == 2
    assert "alias" in stderr
    assert mapping.read_bytes() == mapping_original


def test_output_format_rules(tmp_path, files, capsys):
    directory, query, annot = files

    # File destination: --output-format is refused (extension inference only).
    output = directory / "out.tsv"
    code, stdout, stderr = _run(
        capsys, _argv(query, annot, output, "--output-format", "csv")
    )
    assert code == 2
    assert stdout == ""
    assert not output.exists()

    # Unknown or missing extension lists the supported extensions.
    for name in ("out.parquet", "out"):
        bad_output = directory / name
        code, stdout, stderr = _run(capsys, _argv(query, annot, bad_output))
        assert code == 2
        assert stdout == ""
        assert not bad_output.exists()
        for extension in (".csv", ".tsv", ".xlsx", ".vcf"):
            assert extension in stderr

    # stdout requires --output-format and only accepts textual formats.
    code, stdout, stderr = _run(capsys, _argv(query, annot, "-"))
    assert code == 2
    assert stdout == ""
    assert "--output-format" in stderr
    code, stdout, stderr = _run(
        capsys, _argv(query, annot, "-", "--output-format", "xlsx")
    )
    assert code == 2
    assert stdout == ""


def test_stdout_output_is_result_only_and_matches_file_output(files, capsys):
    directory, query, annot = files
    file_output = directory / "out.tsv"
    file_code, file_stdout, file_stderr = _run(
        capsys, _argv(query, annot, file_output)
    )
    assert file_code == 0 and file_stdout == "" and file_stderr == ""

    for fmt, suffix in (("csv", "csv"), ("tsv", "tsv")):
        file_path = directory / f"cmp.{suffix}"
        code, stdout, stderr = _run(capsys, _argv(query, annot, file_path))
        assert code == 0
        code, stdout, stderr = _run(
            capsys, _argv(query, annot, "-", "--output-format", fmt)
        )
        assert code == 0
        assert stdout == file_path.read_text("utf-8")
        assert stderr == ""


def test_warnings_go_to_stderr_only(files, tmp_path, capsys):
    directory, _query, _annot = files
    query = tmp_path / "no_shared_q.bed"
    query.write_bytes(b"chrZ\t100\t200\n")
    annot = tmp_path / "no_shared_a.bed"
    annot.write_bytes(b"chrA\t100\t200\n")
    code, stdout, stderr = _run(
        capsys, _argv(query, annot, "-", "--output-format", "csv")
    )
    assert code == 0
    assert stdout.startswith("coord_chr,coord_start,coord_end")
    assert "no_shared_identifiers" in stderr
    assert "warning" in stderr
    assert "no_shared_identifiers" not in stdout


def test_broken_pipe_is_exit_1(files, monkeypatch):
    _directory, query, annot = files

    class BrokenStdout:
        def write(self, _text):
            raise BrokenPipeError(32, "Broken pipe")

        def flush(self):
            raise BrokenPipeError(32, "Broken pipe")

    monkeypatch.setattr(sys, "stdout", BrokenStdout())
    error_buffer = io.StringIO()
    with contextlib.redirect_stderr(error_buffer):
        code = cli.main(_argv(query, annot, "-", "--output-format", "csv"))
    assert code == 1
    assert "failed to write output to stdout" in error_buffer.getvalue()


# ---------------------------------------------------------------------------
# Scientific option forwarding
# ---------------------------------------------------------------------------


def test_feature_filter_default_and_flags(files, tmp_path, capsys):
    directory, query, _annot = files
    gff = directory / "annot.gff3"
    gff.write_bytes(GFF_ANNOT)

    default_out = directory / "default.tsv"
    code, _stdout, stderr = _run(capsys, _argv(query, gff, default_out))
    assert code == 0, stderr
    default_rows = _tsv_rows(default_out)
    assert [row["annot_feature"] for row in default_rows] == ["gene"]

    unfiltered_out = directory / "unfiltered.tsv"
    code, _stdout, stderr = _run(
        capsys, _argv(query, gff, unfiltered_out, "--no-feature-filter")
    )
    assert code == 0, stderr
    unfiltered_rows = _tsv_rows(unfiltered_out)
    assert sorted(row["annot_feature"] for row in unfiltered_rows) == [
        "exon",
        "gene",
        "mRNA",
    ]

    explicit_out = directory / "explicit.tsv"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            gff,
            explicit_out,
            "--feature-type",
            "exon",
            "--feature-type",
            "transcript",
        ),
    )
    assert code == 0, stderr
    explicit_rows = _tsv_rows(explicit_out)
    assert sorted(row["annot_feature"] for row in explicit_rows) == [
        "exon",
        "mRNA",
    ]

    conflict_out = directory / "conflict.tsv"
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            gff,
            conflict_out,
            "--feature-type",
            "gene",
            "--no-feature-filter",
        ),
    )
    assert code == 2
    assert stdout == ""
    assert not conflict_out.exists()


def test_min_overlap_validation_and_forwarding(files, capsys):
    directory, query, annot = files
    output = directory / "out.tsv"

    code, stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--mode", "contains", "--min-overlap", "0.5"),
    )
    assert code == 2
    assert stdout == ""
    assert "--min-overlap" in stderr and "overlap" in stderr
    assert not output.exists()

    code, _stdout, stderr = _run(
        capsys, _argv(query, annot, output, "--min-overlap", "1.5")
    )
    assert code == 2
    assert "min_overlap" in stderr
    assert not output.exists()

    code, _stdout, stderr = _run(
        capsys, _argv(query, annot, output, "--min-overlap", "0")
    )
    assert code == 0, stderr
    assert output.exists()


def test_min_overlap_threshold_is_applied(files, tmp_path, capsys):
    directory, _query, _annot = files
    query = tmp_path / "q.bed"
    query.write_bytes(b"chr1\t300\t400\tq1\n")
    annot = tmp_path / "a.bed"
    annot.write_bytes(
        b"chr1\t350\t450\ta1\n"
        b"chr1\t370\t400\ta2\n"
    )
    plain = directory / "plain.tsv"
    code, _stdout, stderr = _run(capsys, _argv(query, annot, plain))
    assert code == 0, stderr
    assert len(_tsv_rows(plain)) == 2

    filtered = directory / "filtered.tsv"
    code, _stdout, stderr = _run(
        capsys,
        _argv(query, annot, filtered, "--min-overlap", "0.5"),
    )
    assert code == 0, stderr
    rows = _tsv_rows(filtered)
    assert len(rows) == 1
    assert rows[0]["annot_name"] == "a1"


def test_custom_query_mapping_required_and_single_position_rule(tmp_path, capsys):
    directory = tmp_path
    custom_query = directory / "q.csv"
    custom_query.write_bytes(
        b"Chromosome,Start,End,Strand,Name\nchr1,100,200,+,q1\n"
    )
    annot = directory / "a.bed"
    annot.write_bytes(b"chr1\t150\t250\tg1\n")
    output = directory / "out.tsv"

    code, stdout, stderr = _run(capsys, _argv(custom_query, annot, output))
    assert code == 2
    assert stdout == ""
    assert not output.exists()
    for column in ("Chromosome", "Start", "End", "Strand", "Name"):
        assert column in stderr

    code, _stdout, stderr = _run(
        capsys,
        _argv(
            custom_query,
            annot,
            output,
            "--query-chr-col",
            "Chromosome",
            "--query-start-col",
            "Start",
            "--query-end-col",
            "End",
            "--query-strand-col",
            "Strand",
        ),
    )
    assert code == 0, stderr
    assert output.exists()

    missing_column_out = directory / "missing_col.tsv"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            custom_query,
            annot,
            missing_column_out,
            "--query-chr-col",
            "Nope",
            "--query-start-col",
            "Start",
            "--query-end-col",
            "End",
        ),
    )
    assert code == 2
    assert "Nope" in stderr and "not a column" in stderr
    assert not missing_column_out.exists()

    # Single position: missing --query-end-col becomes one base.
    positions = directory / "positions.tsv"
    positions.write_bytes(b"chrom\tpos\nchr2\t50\n")
    annot_auto = directory / "a_auto.bed"
    annot_auto.write_bytes(b"chr2\t50\t51\n")
    out_auto = directory / "auto.tsv"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            positions,
            annot_auto,
            out_auto,
            "--query-chr-col",
            "chrom",
            "--query-start-col",
            "pos",
        ),
    )
    assert code == 0, stderr
    row = _tsv_rows(out_auto)[0]
    assert (row["coord_start"], row["coord_end"]) == ("50", "51")

    annot_one = directory / "a_one.bed"
    annot_one.write_bytes(b"chr2\t49\t50\n")
    out_one = directory / "one.tsv"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            positions,
            annot_one,
            out_one,
            "--query-chr-col",
            "chrom",
            "--query-start-col",
            "pos",
            "--query-coordinates",
            "1-based",
        ),
    )
    assert code == 0, stderr
    row = _tsv_rows(out_one)[0]
    assert (row["coord_start"], row["coord_end"]) == ("49", "50")

    # Mapping flags on a non-custom query are not silently ignored.
    bed_query = directory / "bed_q.bed"
    bed_query.write_bytes(b"chr1\t100\t200\n")
    bed_annot = directory / "bed_a.bed"
    bed_annot.write_bytes(b"chr1\t150\t250\n")
    bed_out = directory / "bed_out.tsv"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            bed_query,
            bed_annot,
            bed_out,
            "--query-chr-col",
            "chr",
            "--query-start-col",
            "start",
            "--query-end-col",
            "end",
        ),
    )
    assert code == 2
    assert "custom" in stderr
    assert not bed_out.exists()


def test_chromosome_source_validation_and_normalization(tmp_path, capsys):
    directory = tmp_path
    query = directory / "q.bed"
    query.write_bytes(b"chr1\t100\t200\n")
    annot = directory / "a.bed"
    annot.write_bytes(b"chr1\t150\t250\n")
    mapping = directory / "mapping.tsv"
    mapping.write_bytes(CUSTOM_MAPPING_BYTES)
    output = directory / "out.tsv"

    code, _stdout, stderr = _run(
        capsys, _argv(query, annot, output, "--assembly", "GRCh38")
    )
    assert code == 2 and "--chr-naming" in stderr
    assert not output.exists()

    code, _stdout, stderr = _run(
        capsys, _argv(query, annot, output, "--chrom-mapping", str(mapping))
    )
    assert code == 2 and "--chr-naming" in stderr
    assert not output.exists()

    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--assembly",
            "GRCh38",
            "--chrom-mapping",
            str(mapping),
            "--chr-naming",
            "ensembl",
        ),
    )
    assert code == 2
    assert "mutually exclusive" in stderr
    assert not output.exists()

    code, _stdout, stderr = _run(
        capsys, _argv(query, annot, output, "--chr-naming", "ensembl")
    )
    assert code == 2
    assert "assembly" in stderr.lower()
    assert not output.exists()

    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--assembly",
            "NoSuchAssembly",
            "--chr-naming",
            "ensembl",
        ),
    )
    assert code == 2
    assert "no chromosome registry" in stderr
    assert not output.exists()

    bad_mapping = directory / "bad_mapping.tsv"
    bad_mapping.write_bytes(b"wrong\theader\n")
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--chrom-mapping",
            str(bad_mapping),
            "--chr-naming",
            "ensembl",
        ),
    )
    assert code == 2
    assert "invalid custom chromosome mapping" in stderr
    assert not output.exists()

    # Valid bundled assembly normalization renames both sides to Ensembl.
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--assembly",
            "GRCh38",
            "--chr-naming",
            "ensembl",
        ),
    )
    assert code == 0, stderr
    row = _tsv_rows(output)[0]
    assert row["coord_chr"] == "1"
    assert row["annot_chr"] == "1"

    # Missing custom mapping file is an I/O failure (exit 1).
    missing_out = directory / "missing_out.tsv"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            missing_out,
            "--chrom-mapping",
            str(directory / "does_not_exist.tsv"),
            "--chr-naming",
            "ensembl",
        ),
    )
    assert code == 1
    assert "cannot read" in stderr
    assert not missing_out.exists()


# ---------------------------------------------------------------------------
# Exit-code classification and streams
# ---------------------------------------------------------------------------


def test_missing_input_file_is_exit_1(files, tmp_path, capsys):
    directory, _query, annot = files
    missing = tmp_path / "missing.bed"
    output = directory / "out.tsv"
    code, stdout, stderr = _run(capsys, _argv(missing, annot, output))
    assert code == 1
    assert stdout == ""
    assert "cannot read query file" in stderr
    assert not output.exists()


def test_engine_unavailable_is_exit_2_without_fallback(
    files, capsys, monkeypatch
):
    directory, query, annot = files
    output = directory / "out.tsv"
    output.write_text("precious\n", encoding="utf-8")

    monkeypatch.setattr(engine_registry, "engine_available", lambda _key: False)
    code, stdout, stderr = _run(
        capsys, _argv(query, annot, output, "--force", engine="polars-bio")
    )
    assert code == 2
    assert stdout == ""
    assert unavailable_message("polars-bio") in stderr
    assert output.read_text("utf-8") == "precious\n"
    assert list(directory.glob(".annotater-*")) == []


def test_backend_failure_is_exit_1_and_leaves_destination_untouched(
    files, capsys, monkeypatch
):
    directory, query, annot = files
    output = directory / "out.tsv"
    output.write_text("precious\n", encoding="utf-8")

    class BoomEngine:
        def intersect(self, *_args, **_kwargs):
            raise RuntimeError("backend exploded")

    monkeypatch.setattr(execution, "build_engine", lambda *a, **k: BoomEngine())
    code, stdout, stderr = _run(capsys, _argv(query, annot, output, "--force"))
    assert code == 1
    assert stdout == ""
    assert "backend exploded" in stderr
    assert output.read_text("utf-8") == "precious\n"
    assert list(directory.glob(".annotater-*")) == []


def test_validation_error_comes_from_shared_core(files, tmp_path, capsys):
    directory, _query, annot = files
    bad = tmp_path / "bad.bed"
    bad.write_bytes(b"chr1\tnotnum\t20\n")
    output = directory / "out.tsv"
    code, stdout, stderr = _run(capsys, _argv(bad, annot, output))
    assert code == 2
    assert stdout == ""
    assert "must be integers" in stderr
    assert not output.exists()
