"""M3.3e provenance record and coordinated two-file publication tests.

Covers the frozen ADR 0003 contract for ``--provenance run.json``:

* versioned schema ``annotater-run-record/1`` shipped with the package;
* actual execution metadata, requested vs effective scientific parameters,
  requested vs applied coordinate conventions, input/output digests over the
  exact consumed/emitted bytes, chromosome sources and normalization reports,
  feature filtering, statistics, warnings and output details;
* two-file validation (stdout refusal, directory refusal, alias protection
  including symlinks, relative paths and hard links, existing destinations
  with and without ``--force``) and staged backup/rollback publication with
  deterministic failure injection;
* stdout semantics (record written only for a completed stream, broken pipe
  is a failure and publishes nothing);
* no implicit provenance file and unchanged behaviour without the flag.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import platform
import subprocess
import sys
from importlib import metadata, resources
from pathlib import Path

import jsonschema
import pytest

from streamlit_app import cli
from streamlit_app.core import io_runs
from streamlit_app.core.chrom_registry import count_custom_mapping_rows
from streamlit_app.core.engine_registry import engine_available

SCHEMA_RESOURCE = "annotater_run_record_v1.schema.json"
SCHEMA_ID = "annotater-run-record/1"

QUERY_BED = b"chr1\t100\t200\tq1\n"
ANNOT_BED = b"chr1\t150\t250\tg1\n"
GFF_ANNOT = (
    b"##gff-version 3\n"
    b"chr1\tsrc\tgene\t1\t300\t.\t+\t.\tID=g1\n"
    b"chr1\tsrc\texon\t1\t300\t.\t+\t.\tID=e1\n"
    b"chr1\tsrc\tmRNA\t1\t300\t.\t+\t.\tID=t1\n"
)
CUSTOM_MAPPING_BYTES = (
    b"assembly\tucsc\tensembl\tgenbank\trefseq\n"
    b"1\tchr1\t1\tCM000001.1\tNC_000001.1\n"
    b"2\tchr2\t2\tCM000002.1\tNC_000002.1\n"
    b"MT\tchrM\tMT\tNC_000023.1\tNC_012920.1\n"
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture(scope="module")
def schema() -> dict:
    text = resources.files("streamlit_app.core").joinpath(
        SCHEMA_RESOURCE
    ).read_text(encoding="utf-8")
    return json.loads(text)


def _validate_schema(record: dict, schema: dict) -> None:
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.Draft202012Validator(schema).validate(record)


def _run(capsys, argv):
    code = cli.main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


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


def _record(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _assert_no_temp_files(directory: Path) -> None:
    leftovers = [
        path.name
        for path in directory.iterdir()
        if path.name.startswith(".annotater-")
    ]
    assert leftovers == []


def _fail_replace_on(predicate):
    real_replace = os.replace
    calls: list[tuple[str, str]] = []

    def fake_replace(src, dst):
        src_text = os.fspath(src)
        dst_text = os.fspath(dst)
        calls.append((src_text, dst_text))
        if predicate(src_text, dst_text):
            raise OSError("simulated failure")
        return real_replace(src, dst)

    return fake_replace, calls


@pytest.fixture()
def files(tmp_path):
    query = tmp_path / "query.bed"
    query.write_bytes(QUERY_BED)
    annot = tmp_path / "annot.bed"
    annot.write_bytes(ANNOT_BED)
    return tmp_path, query, annot


@pytest.fixture()
def gff_files(tmp_path):
    query = tmp_path / "query.bed"
    query.write_bytes(QUERY_BED)
    annot = tmp_path / "annot.gff3"
    annot.write_bytes(GFF_ANNOT)
    return tmp_path, query, annot


# ---------------------------------------------------------------------------
# Schema and core record content
# ---------------------------------------------------------------------------


def test_schema_resource_is_packaged_and_versioned(schema):
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["$id"] == SCHEMA_ID
    assert schema["properties"]["schema"]["const"] == SCHEMA_ID
    jsonschema.Draft202012Validator.check_schema(schema)


def test_schema_rejects_structurally_invalid_records(schema, files, capsys):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--provenance", str(provenance)),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)

    validator = jsonschema.Draft202012Validator(schema)
    bad_schema = json.loads(json.dumps(record))
    bad_schema["schema"] = "annotater-run-record/999"
    assert list(validator.iter_errors(bad_schema))
    bad_digest = json.loads(json.dumps(record))
    bad_digest["inputs"]["query"]["sha256"] = "not-a-digest"
    assert list(validator.iter_errors(bad_digest))
    missing = json.loads(json.dumps(record))
    del missing["output"]
    assert list(validator.iter_errors(missing))


def test_successful_run_writes_schema_valid_record(files, capsys, schema):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    code, stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--provenance", str(provenance)),
    )
    assert code == 0, stderr
    assert stdout == ""
    assert stderr == ""
    assert output.is_file()
    assert provenance.is_file()
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["schema"] == SCHEMA_ID
    assert record["engine"]["requested"] == "polars-bio"
    assert record["engine"]["executed"] == "polars-bio"
    assert record["parameters"]["mode"] == "overlap"
    assert record["parameters"]["join"] == "left"
    assert record["parameters"]["use_strand"] is False
    assert record["parameters"]["min_overlap"] == {
        "requested": None,
        "effective": None,
    }
    assert record["inputs"]["query"]["format"] == "bed"
    assert record["inputs"]["annotation"]["format"] == "bed"
    assert record["chromosome_source"]["kind"] == "none"
    assert record["chromosome_normalization"] is None
    assert record["statistics"]["result_rows"] == 1
    assert record["statistics"]["matched_query_count"] == 1
    assert record["warnings"] == []
    assert record["output"]["format"] == "tsv"
    assert record["output"]["filter"] == "all"
    assert record["output"]["destination"] == str(output)
    assert record["output"]["sha256"] == _sha256(output.read_bytes())
    assert record["output"]["bytes"] == len(output.read_bytes())
    _assert_no_temp_files(directory)


def test_record_versions_and_engine_identity(files, capsys, schema):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--provenance", str(provenance)),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)

    try:
        expected_version = metadata.version("annotater")
        expected_source = "installed-metadata"
    except metadata.PackageNotFoundError:
        expected_version = "source-uninstalled"
        expected_source = "source-uninstalled"
    assert record["annotater"] == {
        "version": expected_version,
        "version_source": expected_source,
    }
    assert record["runtime"]["python_version"] == platform.python_version()
    assert record["runtime"]["python_implementation"] == (
        platform.python_implementation()
    )
    assert record["runtime"]["engine_packages"]["polars-bio"] == (
        metadata.version("polars-bio")
    )
    assert record["engine"] == {
        "requested": "polars-bio",
        "executed": "polars-bio",
        "label": "Polars-Bio",
    }
    bedtools = record["runtime"]["bedtools"]
    assert bedtools["version_output"] is None
    assert isinstance(bedtools["unavailable_reason"], str)
    assert "polars-bio" in bedtools["unavailable_reason"]


def test_version_without_installed_metadata_uses_source_uninstalled_marker(
    files, capsys, monkeypatch, schema
):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    real_version = metadata.version

    def fake_version(name):
        if name == "annotater":
            raise metadata.PackageNotFoundError(name)
        return real_version(name)

    monkeypatch.setattr(cli.metadata, "version", fake_version)
    code, _stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--provenance", str(provenance)),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["annotater"] == {
        "version": "source-uninstalled",
        "version_source": "source-uninstalled",
    }


def test_unavailable_engine_package_version_is_null(
    files, capsys, monkeypatch, schema
):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    real_version = metadata.version

    def fake_version(name):
        if name == "polars-bio":
            raise metadata.PackageNotFoundError(name)
        return real_version(name)

    monkeypatch.setattr(cli.metadata, "version", fake_version)
    code, _stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--provenance", str(provenance)),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["runtime"]["engine_packages"]["polars-bio"] is None


def test_bedtools_engine_records_bedtools_version(tmp_path, capsys, schema):
    if not engine_available("bedtools"):
        pytest.skip("bedtools binary unavailable")
    query = tmp_path / "query.bed"
    query.write_bytes(QUERY_BED)
    annot = tmp_path / "annot.bed"
    annot.write_bytes(ANNOT_BED)
    output = tmp_path / "out.tsv"
    provenance = tmp_path / "run.json"
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            engine="bedtools",
        ),
    )
    assert code == 0, stderr
    assert stdout == ""
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["engine"]["requested"] == "bedtools"
    assert record["engine"]["executed"] == "bedtools"
    probe = subprocess.run(
        ["bedtools", "--version"], capture_output=True, text=True, check=True
    )
    assert record["runtime"]["bedtools"]["version_output"] == probe.stdout.strip()
    assert record["runtime"]["bedtools"]["unavailable_reason"] is None
    assert record["runtime"]["engine_packages"]["pybedtools"] == (
        metadata.version("pybedtools")
    )
    try:
        expected_pysam = metadata.version("pysam")
    except metadata.PackageNotFoundError:
        expected_pysam = None
    assert record["runtime"]["engine_packages"]["pysam"] == expected_pysam


def test_requested_and_effective_scientific_parameters(files, capsys, schema):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--mode",
            "overlap",
            "--join",
            "inner",
            "--use-strand",
            "--min-overlap",
            "0",
        ),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["parameters"]["mode"] == "overlap"
    assert record["parameters"]["join"] == "inner"
    assert record["parameters"]["use_strand"] is True
    assert record["parameters"]["min_overlap"] == {
        "requested": 0.0,
        "effective": None,
    }


def test_nonzero_min_overlap_effective_value(files, capsys, schema):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--min-overlap",
            "0.5",
        ),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["parameters"]["min_overlap"] == {
        "requested": 0.5,
        "effective": 0.5,
    }


# ---------------------------------------------------------------------------
# Coordinate declarations vs applied coordinate systems
# ---------------------------------------------------------------------------


def test_authoritative_extension_applied_differs_from_declared(tmp_path, capsys, schema):
    query = tmp_path / "query.bed"
    query.write_bytes(QUERY_BED)
    annot = tmp_path / "annot.gff3"
    annot.write_bytes(GFF_ANNOT)
    output = tmp_path / "out.tsv"
    provenance = tmp_path / "run.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--query-coordinates",
            "1-based",
            "--annotation-coordinates",
            "0-based",
        ),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["inputs"]["query"]["coordinate_system"] == {
        "declared": "1-based",
        "applied": "0-based",
        "applied_reason": None,
    }
    assert record["inputs"]["annotation"]["coordinate_system"] == {
        "declared": "0-based",
        "applied": "1-based",
        "applied_reason": None,
    }
    lines = output.read_text("utf-8").splitlines()
    header = lines[0].split("\t")
    row = dict(zip(header, lines[1].split("\t")))
    assert (row["coord_start"], row["coord_end"]) == ("100", "200")
    assert (row["annot_start"], row["annot_end"]) == ("0", "300")


def test_extension_neutral_declaration_is_the_applied_system(tmp_path, capsys, schema):
    query = tmp_path / "query.tsv"
    query.write_bytes(b"chr1\t100\t200\n")
    annot = tmp_path / "annot.bed"
    annot.write_bytes(ANNOT_BED)
    output = tmp_path / "out.tsv"
    provenance = tmp_path / "run.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--query-coordinates",
            "1-based",
        ),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["inputs"]["query"]["format"] == "bed"
    assert record["inputs"]["query"]["coordinate_system"] == {
        "declared": "1-based",
        "applied": "1-based",
        "applied_reason": None,
    }
    row = dict(
        zip(
            output.read_text("utf-8").splitlines()[0].split("\t"),
            output.read_text("utf-8").splitlines()[1].split("\t"),
        )
    )
    assert row["coord_start"] == "99"


def test_auto_detect_declaration_keeps_applied_sniffed_system(tmp_path, capsys, schema):
    query = tmp_path / "query.tsv"
    query.write_bytes(b"chr1\t100\t200\n")
    annot = tmp_path / "annot.tsv"
    annot.write_bytes(b"chr1\t150\t250\n")
    output = tmp_path / "out.tsv"
    provenance = tmp_path / "run.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--query-coordinates",
            "auto",
        ),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["inputs"]["query"]["coordinate_system"] == {
        "declared": "auto",
        "applied": "0-based",
        "applied_reason": None,
    }
    assert record["inputs"]["annotation"]["coordinate_system"] == {
        "declared": "auto",
        "applied": "0-based",
        "applied_reason": None,
    }


def test_custom_query_mapping_provenance_and_applied_system(tmp_path, capsys, schema):
    query = tmp_path / "query.csv"
    query.write_bytes(
        b"Chromosome,Start,End,Strand,Name\nchr1,100,200,+,q1\n"
    )
    annot = tmp_path / "annot.bed"
    annot.write_bytes(ANNOT_BED)
    mapping_source = (
        "Chromosome",
        "Start",
        "End",
        "Strand",
    )

    for declared, expected_start in (("auto", "100"), ("1-based", "99")):
        output = tmp_path / f"out_{declared}.tsv"
        provenance = tmp_path / f"run_{declared}.json"
        code, _stdout, stderr = _run(
            capsys,
            _argv(
                query,
                annot,
                output,
                "--provenance",
                str(provenance),
                "--query-coordinates",
                declared,
                "--query-chr-col",
                mapping_source[0],
                "--query-start-col",
                mapping_source[1],
                "--query-end-col",
                mapping_source[2],
                "--query-strand-col",
                mapping_source[3],
            ),
        )
        assert code == 0, stderr
        record = _record(provenance)
        _validate_schema(record, schema)
        applied = "0-based" if declared == "auto" else "1-based"
        assert record["inputs"]["query"]["format"] == "custom"
        assert record["inputs"]["query"]["coordinate_system"] == {
            "declared": declared,
            "applied": applied,
            "applied_reason": None,
        }
        assert record["inputs"]["query"]["custom_column_mapping"] == {
            "chr_col": "Chromosome",
            "start_col": "Start",
            "end_col": "End",
            "strand_col": "Strand",
        }
        lines = output.read_text("utf-8").splitlines()
        row = dict(zip(lines[0].split("\t"), lines[1].split("\t")))
        assert row["coord_start"] == expected_start
    assert record["inputs"]["annotation"]["custom_column_mapping"] is None


def test_custom_single_position_mapping_records_missing_end_column(tmp_path, capsys, schema):
    query = tmp_path / "positions.tsv"
    query.write_bytes(b"chrom\tpos\nchr2\t50\n")
    annot = tmp_path / "annot.bed"
    annot.write_bytes(b"chr2\t49\t51\n")
    output = tmp_path / "out.tsv"
    provenance = tmp_path / "run.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--query-chr-col",
            "chrom",
            "--query-start-col",
            "pos",
        ),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["inputs"]["query"]["custom_column_mapping"] == {
        "chr_col": "chrom",
        "start_col": "pos",
        "end_col": None,
        "strand_col": None,
    }
    lines = output.read_text("utf-8").splitlines()
    row = dict(zip(lines[0].split("\t"), lines[1].split("\t")))
    assert (row["coord_start"], row["coord_end"]) == ("50", "51")


def test_custom_annotation_applied_coordinate_system(tmp_path, capsys, schema):
    query = tmp_path / "query.bed"
    query.write_bytes(b"chr1\t0\t300\n")
    annot = tmp_path / "annot.csv"
    annot.write_bytes(b"chr,start,end,strand,feature\nchr1,80,220,+,gene\n")

    for declared, expected_start in (("auto", "80"), ("1-based", "79")):
        output = tmp_path / f"out_{declared}.tsv"
        provenance = tmp_path / f"run_{declared}.json"
        code, _stdout, stderr = _run(
            capsys,
            _argv(
                query,
                annot,
                output,
                "--provenance",
                str(provenance),
                "--annotation-coordinates",
                declared,
            ),
        )
        assert code == 0, stderr
        record = _record(provenance)
        _validate_schema(record, schema)
        applied = "0-based" if declared == "auto" else "1-based"
        assert record["inputs"]["annotation"]["format"] == "custom"
        assert record["inputs"]["annotation"]["coordinate_system"] == {
            "declared": declared,
            "applied": applied,
            "applied_reason": None,
        }
        lines = output.read_text("utf-8").splitlines()
        row = dict(zip(lines[0].split("\t"), lines[1].split("\t")))
        assert row["annot_start"] == expected_start


# ---------------------------------------------------------------------------
# Digest integrity
# ---------------------------------------------------------------------------


def test_input_digests_match_bytes_consumed_by_loaders(
    files, capsys, monkeypatch, schema
):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    consumed = {}
    real_load = io_runs.load_uploaded_dataset

    def recording_load(path, role, declared, **_kwargs):
        consumed[role] = Path(path).read_bytes()
        return real_load(path, role, declared, **_kwargs)

    monkeypatch.setattr(io_runs, "load_uploaded_dataset", recording_load)
    code, _stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--provenance", str(provenance)),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert consumed["query"] == QUERY_BED
    assert consumed["annot"] == ANNOT_BED
    assert record["inputs"]["query"]["sha256"] == _sha256(consumed["query"])
    assert record["inputs"]["annotation"]["sha256"] == _sha256(consumed["annot"])
    assert record["inputs"]["query"]["sha256"] == _sha256(QUERY_BED)
    assert record["inputs"]["annotation"]["sha256"] == _sha256(ANNOT_BED)


def test_input_digest_is_over_the_single_read_consumed_by_the_loader(
    files, capsys, monkeypatch, schema
):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    original = query.read_bytes()
    real_read = cli._read_input_bytes

    def read_then_change(path, role):
        data = real_read(path, role)
        if role == "query":
            query.write_bytes(b"chr9\t900\t950\n")
        return data

    monkeypatch.setattr(cli, "_read_input_bytes", read_then_change)
    code, _stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--provenance", str(provenance)),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["inputs"]["query"]["sha256"] == _sha256(original)
    lines = output.read_text("utf-8").splitlines()
    row = dict(zip(lines[0].split("\t"), lines[1].split("\t")))
    assert row["coord_chr"] == "chr1"
    assert row["coord_start"] == "100"


def test_output_digest_matches_published_bytes_and_is_serialized_once(
    files, capsys, monkeypatch, schema
):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    serialize_calls = []
    execute_calls = []
    real_serialize = io_runs.serialize_export
    real_execute = cli.execute_annotation

    def counting_serialize(*args, **kwargs):
        serialize_calls.append(1)
        return real_serialize(*args, **kwargs)

    def counting_execute(request):
        execute_calls.append(request)
        return real_execute(request)

    monkeypatch.setattr(io_runs, "serialize_export", counting_serialize)
    monkeypatch.setattr(cli, "execute_annotation", counting_execute)
    code, _stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--provenance", str(provenance)),
    )
    assert code == 0, stderr
    assert len(serialize_calls) == 1
    assert len(execute_calls) == 1
    published = output.read_bytes()
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["output"]["sha256"] == _sha256(published)
    assert record["output"]["bytes"] == len(published)


@pytest.mark.parametrize(
    ("suffix", "expected_format"),
    ((".csv", "csv"), (".tsv", "tsv"), (".xlsx", "xlsx")),
)
def test_output_format_and_digest_for_file_formats(
    files, capsys, schema, suffix, expected_format
):
    directory, query, annot = files
    output = directory / f"out{suffix}"
    provenance = directory / "run.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--provenance", str(provenance)),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["output"]["format"] == expected_format
    assert record["output"]["sha256"] == _sha256(output.read_bytes())
    assert record["output"]["bytes"] == len(output.read_bytes())
    assert record["statistics"]["exported_rows"] == record["statistics"]["result_rows"]


def test_vcf_output_digest_matches_published_bytes(tmp_path, capsys, schema, monkeypatch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1577836800")
    query = tmp_path / "query.vcf"
    query.write_bytes(
        b"##fileformat=VCFv4.2\n"
        b"#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        b"chr1\t101\tv1\tA\tT\t50\tPASS\t.\n"
    )
    annot = tmp_path / "annot.bed"
    annot.write_bytes(b"chr1\t100\t200\tg1\n")
    output = tmp_path / "out.vcf"
    provenance = tmp_path / "run.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--provenance", str(provenance)),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["output"]["format"] == "vcf"
    assert record["output"]["sha256"] == _sha256(output.read_bytes())


def test_stdout_record_destination_and_emitted_stream_digest(files, capsys, schema):
    directory, query, annot = files
    provenance = directory / "run.json"
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            "-",
            "--output-format",
            "tsv",
            "--provenance",
            str(provenance),
        ),
    )
    assert code == 0, stderr
    assert stdout != ""
    assert stderr == ""
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["output"]["format"] == "tsv"
    assert record["output"]["destination"] == "-"
    assert record["output"]["sha256"] == _sha256(stdout.encode("utf-8"))
    assert record["output"]["bytes"] == len(stdout.encode("utf-8"))
    assert not (directory / "-").exists()
    _assert_no_temp_files(directory)


def test_custom_mapping_digest_and_row_count(tmp_path, capsys, monkeypatch, schema):
    query = tmp_path / "query.bed"
    query.write_bytes(b"chr2\t100\t200\n")
    annot = tmp_path / "annot.bed"
    annot.write_bytes(b"chr2\t150\t250\n")
    mapping = tmp_path / "mapping.tsv"
    mapping.write_bytes(CUSTOM_MAPPING_BYTES)
    output = tmp_path / "out.tsv"
    provenance = tmp_path / "run.json"
    passed_content = {}
    real_resolve = cli.resolve_registry_source

    def capture_resolve(*, mapping=None, assembly=None, **kwargs):
        if mapping is not None:
            passed_content["mapping"] = mapping
        return real_resolve(mapping=mapping, assembly=assembly, **kwargs)

    monkeypatch.setattr(cli, "resolve_registry_source", capture_resolve)
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--chrom-mapping",
            str(mapping),
            "--chr-naming",
            "ensembl",
        ),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert passed_content["mapping"] == CUSTOM_MAPPING_BYTES
    assert record["chromosome_source"] == {
        "kind": "custom-mapping",
        "chr_naming": "ensembl",
        "assembly": None,
        "custom_mapping": {
            "path": str(mapping),
            "sha256": _sha256(CUSTOM_MAPPING_BYTES),
            "row_count": count_custom_mapping_rows(CUSTOM_MAPPING_BYTES),
        },
    }
    assert record["chromosome_source"]["custom_mapping"]["row_count"] == 3
    normalization = record["chromosome_normalization"]
    assert normalization["assembly"] is None
    assert normalization["registry_name"] == "Custom chromosome mapping"
    assert normalization["target"] == "ensembl"
    lines = output.read_text("utf-8").splitlines()
    row = dict(zip(lines[0].split("\t"), lines[1].split("\t")))
    assert row["coord_chr"] == "2"


# ---------------------------------------------------------------------------
# Chromosome source, normalization, feature filter, warnings, statistics
# ---------------------------------------------------------------------------


def test_assembly_provenance_canonical_identity_and_registry_digest(
    tmp_path, capsys, schema
):
    query = tmp_path / "query.bed"
    query.write_bytes(b"chr1\t100\t200\n")
    annot = tmp_path / "annot.bed"
    annot.write_bytes(b"chr1\t150\t250\n")
    output = tmp_path / "out.tsv"
    provenance = tmp_path / "run.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--assembly",
            "hg38",
            "--chr-naming",
            "ensembl",
        ),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    registry_bytes = (
        resources.files("streamlit_app.core.chrom_registry")
        .joinpath("data/GRCh38.tsv")
        .read_bytes()
    )
    assert record["chromosome_source"]["kind"] == "assembly"
    assert record["chromosome_source"]["chr_naming"] == "ensembl"
    assert record["chromosome_source"]["custom_mapping"] is None
    assert record["chromosome_source"]["assembly"] == {
        "requested": "hg38",
        "assembly_id": "GRCh38",
        "registry_name": "GRCh38",
        "registry_sha256": _sha256(registry_bytes),
        "registry_sha256_reason": None,
    }
    normalization = record["chromosome_normalization"]
    assert normalization["assembly"] == "GRCh38"
    assert normalization["registry_name"] == "GRCh38"
    assert normalization["target"] == "ensembl"
    for side in ("coord_report", "annot_report"):
        report = normalization[side]
        for key in (
            "renames",
            "unknown",
            "no_alias_for_target",
            "collapses",
            "unresolved_identifiers",
            "unresolved_rows",
            "complete",
        ):
            assert key in report, (side, key)
        assert report["complete"] is True
        assert report["renames"] == {"chr1": "1"}
    lines = output.read_text("utf-8").splitlines()
    row = dict(zip(lines[0].split("\t"), lines[1].split("\t")))
    assert row["coord_chr"] == "1"


def test_normalization_report_records_collapses_unknown_and_no_alias(
    tmp_path, capsys, schema
):
    query = tmp_path / "query.bed"
    query.write_bytes(
        b"chr1\t100\t200\n"
        b"1\t300\t400\n"
        b"chr10_GL383545v1_alt\t500\t600\n"
        b"chrZ\t700\t800\n"
    )
    annot = tmp_path / "annot.bed"
    annot.write_bytes(b"chr1\t50\t60\n")
    output = tmp_path / "out.tsv"
    provenance = tmp_path / "run.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--assembly",
            "GRCh38",
            "--chr-naming",
            "ensembl",
        ),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    normalization = record["chromosome_normalization"]
    coord = normalization["coord_report"]
    annot_report = normalization["annot_report"]
    assert coord["renames"] == {"chr1": "1"}
    assert coord["collapses"] == {"1": ["chr1", "1"]}
    assert coord["unknown"] == {"chrZ": 1}
    assert coord["no_alias_for_target"] == {"chr10_GL383545v1_alt": 1}
    assert coord["unresolved_identifiers"] == 2
    assert coord["unresolved_rows"] == 2
    assert coord["complete"] is False
    assert annot_report["renames"] == {"chr1": "1"}
    assert annot_report["complete"] is True


def test_feature_filter_requested_and_effective_reports(gff_files, capsys, schema):
    directory, query, annot = gff_files

    # Default --feature-type gene
    output = directory / "default.tsv"
    provenance = directory / "default.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--provenance", str(provenance)),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["parameters"]["feature_filter"] == {
        "requested": {"option": "default", "feature_types": ["gene"]},
        "effective": {
            "applied": True,
            "total_rows": 3,
            "used_rows": 1,
            "selected": ["gene"],
        },
        "reason": None,
    }
    assert record["statistics"]["annotation_rows"] == 1
    assert record["statistics"]["exported_rows"] == 1

    # Explicit repeatable feature types
    output = directory / "explicit.tsv"
    provenance = directory / "explicit.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--feature-type",
            "exon",
            "--feature-type",
            "transcript",
        ),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["parameters"]["feature_filter"]["requested"] == {
        "option": "feature-type",
        "feature_types": ["exon", "transcript"],
    }
    assert record["parameters"]["feature_filter"]["effective"] == {
        "applied": True,
        "total_rows": 3,
        "used_rows": 2,
        "selected": ["exon", "transcript"],
    }

    # --no-feature-filter: requested disabled, effective null with reason
    output = directory / "unfiltered.tsv"
    provenance = directory / "unfiltered.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--no-feature-filter",
        ),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["parameters"]["feature_filter"]["requested"] == {
        "option": "no-feature-filter",
        "feature_types": [],
    }
    assert record["parameters"]["feature_filter"]["effective"] is None
    assert "no-feature-filter" in record["parameters"]["feature_filter"]["reason"]
    assert record["statistics"]["annotation_rows"] == 3


def test_feature_filter_not_applied_to_non_gff_annotation(files, capsys, schema):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--provenance", str(provenance)),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["parameters"]["feature_filter"]["requested"] == {
        "option": "default",
        "feature_types": ["gene"],
    }
    assert record["parameters"]["feature_filter"]["effective"] is None
    assert "GFF/GTF" in record["parameters"]["feature_filter"]["reason"]


def test_warnings_are_serialized_structurally(tmp_path, capsys, schema):
    query = tmp_path / "query.bed"
    query.write_bytes(b"chrZ\t100\t200\n")
    annot = tmp_path / "annot.bed"
    annot.write_bytes(b"chrA\t150\t250\n")
    output = tmp_path / "out.tsv"
    provenance = tmp_path / "run.json"
    code, stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--provenance", str(provenance)),
    )
    assert code == 0, stderr
    assert stdout == ""
    record = _record(provenance)
    _validate_schema(record, schema)
    assert len(record["warnings"]) == 1
    warning = record["warnings"][0]
    assert set(warning) == {"code", "message"}
    assert warning["code"] == "no_shared_identifiers"
    assert isinstance(warning["message"], str) and warning["message"]
    assert "no_shared_identifiers" in stderr
    assert warning["message"] in stderr


def test_filtered_export_statistics_are_distinct_from_result_statistics(
    tmp_path, capsys, schema
):
    query = tmp_path / "query.bed"
    query.write_bytes(b"chr1\t100\t200\tq_hit\nchr2\t500\t600\tq_miss\n")
    annot = tmp_path / "annot.bed"
    annot.write_bytes(b"chr1\t150\t250\ta1\n")
    for filter_name, expected_rows, expected_chr in (
        ("all", 2, None),
        ("matched", 1, "chr1"),
        ("unmatched", 1, "chr2"),
    ):
        output = tmp_path / f"{filter_name}.tsv"
        provenance = tmp_path / f"{filter_name}.json"
        code, _stdout, stderr = _run(
            capsys,
            _argv(
                query,
                annot,
                output,
                "--provenance",
                str(provenance),
                "--filter",
                filter_name,
            ),
        )
        assert code == 0, stderr
        record = _record(provenance)
        _validate_schema(record, schema)
        assert record["output"]["filter"] == filter_name
        assert record["statistics"]["result_rows"] == 2
        assert record["statistics"]["query_rows"] == 2
        assert record["statistics"]["annotation_rows"] == 1
        assert record["statistics"]["matched_query_count"] == 1
        assert record["statistics"]["exported_rows"] == expected_rows
        assert record["output"]["sha256"] == _sha256(output.read_bytes())
        lines = output.read_text("utf-8").splitlines()
        assert len(lines) - 1 == expected_rows
        if expected_chr is not None:
            header = lines[0].split("\t")
            row = dict(zip(header, lines[1].split("\t")))
            assert row["coord_chr"] == expected_chr


# ---------------------------------------------------------------------------
# Non-ASCII metadata and paths, paths as given
# ---------------------------------------------------------------------------


def test_non_ascii_metadata_and_filenames(tmp_path, capsys, schema):
    query = tmp_path / "gènes_α.tsv"
    query.write_bytes(
        "Chromosome,PositionDébut,Fin,Nom\nchr1,100,200,gène_β\n".encode("utf-8")
    )
    annot = tmp_path / "annoté.bed"
    annot.write_bytes(b"chr1\t150\t250\tg1\n")
    output = tmp_path / "résultat.tsv"
    provenance = tmp_path / "exécution.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--query-chr-col",
            "Chromosome",
            "--query-start-col",
            "PositionDébut",
            "--query-end-col",
            "Fin",
        ),
    )
    assert code == 0, stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["inputs"]["query"]["path"] == str(query)
    assert record["inputs"]["query"]["sha256"] == _sha256(query.read_bytes())
    assert record["inputs"]["query"]["custom_column_mapping"] == {
        "chr_col": "Chromosome",
        "start_col": "PositionDébut",
        "end_col": "Fin",
        "strand_col": None,
    }
    assert record["inputs"]["annotation"]["path"] == str(annot)
    assert record["output"]["destination"] == str(output)
    output_text = output.read_text("utf-8")
    assert "gène_β" in output_text
    assert record["output"]["sha256"] == _sha256(output.read_bytes())
    raw_record = provenance.read_bytes()
    assert "gènes_α.tsv".encode("utf-8") in raw_record
    assert "gène_β".encode("utf-8") not in raw_record


def test_stdout_record_digest_for_non_ascii_stream(tmp_path, capsys, schema):
    query = tmp_path / "query.csv"
    query.write_bytes(
        "Chromosome,Start,End,Nom\nchr1,100,200,gène_β\n".encode("utf-8")
    )
    annot = tmp_path / "annot.bed"
    annot.write_bytes(b"chr1\t150\t250\tg1\n")
    provenance = tmp_path / "run.json"
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            "-",
            "--output-format",
            "tsv",
            "--provenance",
            str(provenance),
            "--query-chr-col",
            "Chromosome",
            "--query-start-col",
            "Start",
            "--query-end-col",
            "End",
        ),
    )
    assert code == 0, stderr
    assert "gène_β" in stdout
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["output"]["destination"] == "-"
    assert record["output"]["sha256"] == _sha256(stdout.encode("utf-8"))
    assert record["output"]["bytes"] == len(stdout.encode("utf-8"))


def test_paths_are_recorded_as_given(tmp_path, capsys, schema):
    query = tmp_path / "query.bed"
    query.write_bytes(QUERY_BED)
    annot = tmp_path / "annot.bed"
    annot.write_bytes(ANNOT_BED)
    query_arg = str(tmp_path) + "/./query.bed"
    annot_arg = str(tmp_path) + "/./annot.bed"
    output_arg = str(tmp_path) + "/./out.tsv"
    provenance_arg = str(tmp_path) + "/./run.json"
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query_arg,
            annot_arg,
            output_arg,
            "--provenance",
            provenance_arg,
        ),
    )
    assert code == 0, stderr
    record = _record(Path(provenance_arg))
    _validate_schema(record, schema)
    assert record["inputs"]["query"]["path"] == query_arg
    assert record["inputs"]["annotation"]["path"] == annot_arg
    assert record["output"]["destination"] == output_arg
    assert record["inputs"]["query"]["sha256"] == _sha256(QUERY_BED)
    assert record["output"]["sha256"] == _sha256(
        Path(output_arg).read_bytes()
    )


# ---------------------------------------------------------------------------
# Destination validation: stdout/directory/existing/alias protection
# ---------------------------------------------------------------------------


def test_provenance_stdout_is_refused(files, capsys):
    directory, query, annot = files
    output = directory / "out.tsv"
    code, stdout, stderr = _run(
        capsys, _argv(query, annot, output, "--provenance", "-")
    )
    assert code == 2
    assert stdout == ""
    assert "provenance" in stderr
    assert not output.exists()
    _assert_no_temp_files(directory)


def test_provenance_directory_is_refused(files, capsys):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance_dir = directory / "provenance-dir"
    provenance_dir.mkdir()
    code, stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--provenance", str(provenance_dir)),
    )
    assert code == 2
    assert stdout == ""
    assert "directory" in stderr
    assert not output.exists()
    assert provenance_dir.is_dir()


def test_existing_destinations_refused_without_force(files, capsys):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"

    # Output exists, provenance does not.
    output.write_bytes(b"old output\n")
    code, stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--provenance", str(provenance)),
    )
    assert code == 2
    assert stdout == ""
    assert "--force" in stderr
    assert output.read_bytes() == b"old output\n"
    assert not provenance.exists()
    _assert_no_temp_files(directory)
    output.unlink()

    # Provenance exists, output does not.
    provenance.write_bytes(b"old provenance\n")
    code, stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--provenance", str(provenance)),
    )
    assert code == 2
    assert stdout == ""
    assert "--force" in stderr
    assert "provenance" in stderr
    assert provenance.read_bytes() == b"old provenance\n"
    assert not output.exists()
    _assert_no_temp_files(directory)

    # Both exist.
    output.write_bytes(b"old output\n")
    code, stdout, stderr = _run(
        capsys,
        _argv(query, annot, output, "--provenance", str(provenance)),
    )
    assert code == 2
    assert stdout == ""
    assert output.read_bytes() == b"old output\n"
    assert provenance.read_bytes() == b"old provenance\n"
    _assert_no_temp_files(directory)


def test_existing_destinations_overwritten_with_force(files, capsys, schema):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    output.write_bytes(b"old output\n")
    provenance.write_bytes(b"old provenance\n")
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--force",
        ),
    )
    assert code == 0, stderr
    assert stdout == ""
    assert stderr == ""
    assert output.read_bytes() != b"old output\n"
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["output"]["sha256"] == _sha256(output.read_bytes())
    _assert_no_temp_files(directory)


@pytest.mark.parametrize("existing", ("output", "provenance"))
def test_force_replaces_only_the_existing_destination(files, capsys, existing):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    if existing == "output":
        output.write_bytes(b"old output\n")
    else:
        provenance.write_bytes(b"old provenance\n")
    code, _stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--force",
        ),
    )
    assert code == 0, stderr
    assert output.is_file()
    assert provenance.is_file()
    record = _record(provenance)
    assert record["output"]["sha256"] == _sha256(output.read_bytes())
    _assert_no_temp_files(directory)


def test_output_hardlink_alias_input_refused_even_with_force(tmp_path, capsys):
    query = tmp_path / "query.bed"
    query.write_bytes(QUERY_BED)
    annot = tmp_path / "annot.bed"
    annot.write_bytes(ANNOT_BED)
    output = tmp_path / "out.tsv"
    os.link(query, output)
    provenance = tmp_path / "run.json"
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--force",
        ),
    )
    assert code == 2
    assert stdout == ""
    assert "alias" in stderr
    assert query.read_bytes() == QUERY_BED
    assert output.read_bytes() == QUERY_BED
    assert not provenance.exists()


@pytest.mark.parametrize("input_role", ("query", "annotation", "chrom-mapping"))
@pytest.mark.parametrize("alias_kind", ("direct", "relative", "symlink", "hardlink"))
def test_provenance_aliasing_an_input_is_refused_even_with_force(
    tmp_path, capsys, input_role, alias_kind
):
    query = tmp_path / "query.bed"
    query.write_bytes(QUERY_BED)
    annot = tmp_path / "annot.bed"
    annot.write_bytes(ANNOT_BED)
    mapping = tmp_path / "mapping.tsv"
    mapping.write_bytes(CUSTOM_MAPPING_BYTES)
    output = tmp_path / "out.tsv"
    target = {"query": query, "annotation": annot, "chrom-mapping": mapping}[
        input_role
    ]
    original = target.read_bytes()

    if alias_kind == "direct":
        provenance = target
    elif alias_kind == "relative":
        provenance = Path(str(tmp_path) + "/missing/../" + target.name)
    elif alias_kind == "symlink":
        provenance = tmp_path / "provenance-link.json"
        provenance.symlink_to(target)
    else:
        provenance = tmp_path / "provenance-hardlink.json"
        os.link(target, provenance)

    extra = []
    if input_role == "chrom-mapping":
        extra = [
            "--chrom-mapping",
            str(mapping),
            "--chr-naming",
            "ensembl",
        ]
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--force",
            *extra,
        ),
    )
    assert code == 2
    assert stdout == ""
    assert "alias" in stderr
    assert target.read_bytes() == original
    assert not output.exists()
    if alias_kind == "symlink":
        assert provenance.is_symlink()
    _assert_no_temp_files(tmp_path)


@pytest.mark.parametrize("alias_kind", ("direct", "relative", "symlink", "hardlink"))
def test_provenance_aliasing_output_is_refused_even_with_force(
    tmp_path, capsys, alias_kind
):
    query = tmp_path / "query.bed"
    query.write_bytes(QUERY_BED)
    annot = tmp_path / "annot.bed"
    annot.write_bytes(ANNOT_BED)
    output = tmp_path / "out.tsv"
    provenance = tmp_path / "run.json"

    if alias_kind == "direct":
        provenance = output
    elif alias_kind == "relative":
        provenance = Path(str(tmp_path) + "/missing/../out.tsv")
    elif alias_kind == "symlink":
        output.write_bytes(b"old output\n")
        provenance.symlink_to(output)
    else:
        output.write_bytes(b"old output\n")
        os.link(output, provenance)

    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--force",
        ),
    )
    assert code == 2
    assert stdout == ""
    assert "alias" in stderr
    if alias_kind in ("symlink", "hardlink"):
        assert output.read_bytes() == b"old output\n"
    else:
        assert not output.exists()
    _assert_no_temp_files(tmp_path)


# ---------------------------------------------------------------------------
# Staging, backup, publication failure injection and rollback
# ---------------------------------------------------------------------------


def test_staging_failure_leaves_existing_destinations_untouched(
    files, capsys, monkeypatch
):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    output.write_bytes(b"old output\n")
    provenance.write_bytes(b"old provenance\n")
    real_stage = cli._stage_file

    def failing_stage(destination, data, *, label):
        if label == "provenance":
            raise OSError("simulated staging failure")
        return real_stage(destination, data, label=label)

    monkeypatch.setattr(cli, "_stage_file", failing_stage)
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--force",
        ),
    )
    assert code == 1
    assert stdout == ""
    assert "failed to stage" in stderr
    assert "simulated staging failure" in stderr
    assert output.read_bytes() == b"old output\n"
    assert provenance.read_bytes() == b"old provenance\n"
    _assert_no_temp_files(directory)


def test_output_backup_creation_failure_leaves_destinations_untouched(
    files, capsys, monkeypatch
):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    output.write_bytes(b"old output\n")
    provenance.write_bytes(b"old provenance\n")
    output_abs = str(output.resolve())

    def fail_output_backup(src, dst):
        return (
            os.path.abspath(src) == output_abs
            and os.path.basename(dst).startswith(".annotater-backup-")
        )

    fake, _calls = _fail_replace_on(fail_output_backup)
    monkeypatch.setattr(cli.os, "replace", fake)
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--force",
        ),
    )
    assert code == 1
    assert stdout == ""
    assert "failed to back up" in stderr
    assert "rollback" in stderr
    assert output.read_bytes() == b"old output\n"
    assert provenance.read_bytes() == b"old provenance\n"
    _assert_no_temp_files(directory)


def test_backup_creation_failure_restores_earlier_backup(
    files, capsys, monkeypatch
):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    output.write_bytes(b"old output\n")
    provenance.write_bytes(b"old provenance\n")
    output_abs = str(output.resolve())
    provenance_abs = str(provenance.resolve())

    def fail_provenance_backup(src, dst):
        return (
            os.path.abspath(src) == provenance_abs
            and os.path.basename(dst).startswith(".annotater-backup-")
        )

    fake, _calls = _fail_replace_on(fail_provenance_backup)
    monkeypatch.setattr(cli.os, "replace", fake)
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--force",
        ),
    )
    assert code == 1
    assert stdout == ""
    assert "failed to back up" in stderr
    assert "rollback" in stderr
    assert output.read_bytes() == b"old output\n"
    assert provenance.read_bytes() == b"old provenance\n"
    _assert_no_temp_files(directory)


def test_failure_publishing_first_artifact_restores_previous_destinations(
    files, capsys, monkeypatch
):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    output.write_bytes(b"old output\n")
    provenance.write_bytes(b"old provenance\n")
    output_abs = str(output.resolve())

    def fail_output_publish(src, dst):
        return (
            os.path.abspath(dst) == output_abs
            and os.path.basename(src).startswith(".annotater-")
            and src.endswith(".tmp")
        )

    fake, _calls = _fail_replace_on(fail_output_publish)
    monkeypatch.setattr(cli.os, "replace", fake)
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--force",
        ),
    )
    assert code == 1
    assert stdout == ""
    assert "failed to publish output" in stderr
    assert "rollback complete" in stderr
    assert output.read_bytes() == b"old output\n"
    assert provenance.read_bytes() == b"old provenance\n"
    _assert_no_temp_files(directory)


@pytest.mark.parametrize(
    "preexisting", ("both", "neither", "output-only", "provenance-only")
)
def test_failure_publishing_provenance_rolls_back_output(
    files, capsys, monkeypatch, preexisting
):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    if preexisting in ("both", "output-only"):
        output.write_bytes(b"old output\n")
    if preexisting in ("both", "provenance-only"):
        provenance.write_bytes(b"old provenance\n")
    provenance_abs = str(provenance.resolve())

    def fail_provenance_publish(src, dst):
        return (
            os.path.abspath(dst) == provenance_abs
            and os.path.basename(src).startswith(".annotater-")
            and src.endswith(".tmp")
        )

    fake, _calls = _fail_replace_on(fail_provenance_publish)
    monkeypatch.setattr(cli.os, "replace", fake)
    extra = ["--force"] if preexisting != "neither" else []
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            *extra,
        ),
    )
    assert code == 1
    assert stdout == ""
    assert "failed to publish provenance" in stderr
    assert "rollback complete" in stderr
    if preexisting in ("both", "output-only"):
        assert output.read_bytes() == b"old output\n"
    else:
        assert not output.exists()
    if preexisting in ("both", "provenance-only"):
        assert provenance.read_bytes() == b"old provenance\n"
    else:
        assert not provenance.exists()
    _assert_no_temp_files(directory)


def test_rollback_failure_preserves_recovery_material_and_names_backup(
    files, capsys, monkeypatch
):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    output.write_bytes(b"old output\n")
    provenance.write_bytes(b"old provenance\n")
    output_abs = str(output.resolve())
    provenance_abs = str(provenance.resolve())
    real_replace = os.replace

    def failing_replace(src, dst):
        src_text = os.fspath(src)
        dst_text = os.fspath(dst)
        src_abs = os.path.abspath(src_text)
        dst_abs = os.path.abspath(dst_text)
        if dst_abs == provenance_abs and src_text.endswith(".tmp"):
            raise OSError("simulated publish failure")
        if (
            dst_abs == output_abs
            and os.path.basename(src_text).startswith(".annotater-backup-")
        ):
            raise OSError("simulated rollback failure")
        return real_replace(src_text, dst_text)

    monkeypatch.setattr(cli.os, "replace", failing_replace)
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--force",
        ),
    )
    assert code == 1
    assert stdout == ""
    assert "rollback failed" in stderr
    assert "simulated rollback failure" in stderr
    assert "preserved" in stderr
    backups = list(directory.glob(".annotater-backup-*"))
    assert len(backups) == 1
    backup = backups[0]
    assert backup.read_bytes() == b"old output\n"
    assert str(backup.resolve()) in stderr or str(backup) in stderr
    assert not output.exists()
    assert provenance.read_bytes() == b"old provenance\n"
    assert list(directory.glob(".annotater-*.tmp")) == []


def test_backup_deletion_failure_keeps_published_files_and_warns(
    files, capsys, monkeypatch, schema
):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    output.write_bytes(b"old output\n")
    provenance.write_bytes(b"old provenance\n")
    real_unlink = os.unlink
    failed_backups = []

    def failing_backup_unlink(path, *args, **kwargs):
        text = os.fspath(path)
        if os.path.basename(text).startswith(".annotater-backup-"):
            failed_backups.append(os.path.abspath(text))
            raise OSError("simulated backup cleanup failure")
        return real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(cli.os, "unlink", failing_backup_unlink)
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--force",
        ),
    )
    assert code == 0, stderr
    assert stdout == ""
    assert "rollback" not in stderr
    assert "could not remove backup file" in stderr
    assert "simulated backup cleanup failure" in stderr
    assert len(failed_backups) == 2
    backups = list(directory.glob(".annotater-backup-*"))
    assert len(backups) == 2
    for backup_path in failed_backups:
        assert str(backup_path) in stderr
    assert sorted(path.read_bytes() for path in backups) == [
        b"old output\n",
        b"old provenance\n",
    ]
    record = _record(provenance)
    _validate_schema(record, schema)
    assert output.read_bytes() != b"old output\n"
    assert record["output"]["sha256"] == _sha256(output.read_bytes())
    assert list(directory.glob(".annotater-*.tmp")) == []


def test_warning_emission_failure_after_publication_keeps_published_files(
    files, capsys, monkeypatch, schema
):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    output.write_bytes(b"old output\n")
    provenance.write_bytes(b"old provenance\n")
    real_unlink = os.unlink

    def failing_backup_unlink(path, *args, **kwargs):
        text = os.fspath(path)
        if os.path.basename(text).startswith(".annotater-backup-"):
            raise OSError("simulated backup cleanup failure")
        return real_unlink(path, *args, **kwargs)

    def failing_warning(_message):
        raise OSError("simulated warning emission failure")

    monkeypatch.setattr(cli.os, "unlink", failing_backup_unlink)
    monkeypatch.setattr(cli, "_emit_warning", failing_warning)
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--force",
        ),
    )
    # Publication completed before the warning write: the warning write is
    # best-effort, so it cannot roll back or fail the published run.
    assert code == 0
    assert stdout == ""
    assert stderr == ""
    assert "rollback" not in stderr
    assert "rollback complete" not in stderr
    record = _record(provenance)
    _validate_schema(record, schema)
    assert record["schema"] == SCHEMA_ID
    assert output.read_bytes() != b"old output\n"
    assert record["output"]["sha256"] == _sha256(output.read_bytes())
    backups = list(directory.glob(".annotater-backup-*"))
    assert len(backups) == 2
    assert sorted(path.read_bytes() for path in backups) == [
        b"old output\n",
        b"old provenance\n",
    ]
    assert list(directory.glob(".annotater-*.tmp")) == []


def test_rollback_unlink_failure_with_backup_reports_rollback_failure(
    files, capsys, monkeypatch
):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    output.write_bytes(b"old output\n")
    provenance.write_bytes(b"old provenance\n")
    output_abs = str(output.resolve())
    provenance_abs = str(provenance.resolve())
    real_unlink = os.unlink

    def fail_provenance_publish(src, dst):
        return (
            os.path.abspath(dst) == provenance_abs
            and os.path.basename(src).startswith(".annotater-")
            and src.endswith(".tmp")
        )

    def failing_output_unlink(path, *args, **kwargs):
        if os.path.abspath(os.fspath(path)) == output_abs:
            raise OSError("simulated rollback unlink failure")
        return real_unlink(path, *args, **kwargs)

    fake, _calls = _fail_replace_on(fail_provenance_publish)
    monkeypatch.setattr(cli.os, "replace", fake)
    monkeypatch.setattr(cli.os, "unlink", failing_output_unlink)
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
            "--force",
        ),
    )
    assert code == 1
    assert stdout == ""
    assert "failed to publish provenance" in stderr
    assert "rollback failed" in stderr
    assert "could not remove newly published" in stderr
    assert output_abs in stderr
    assert "simulated rollback unlink failure" in stderr
    assert "backup preserved at" in stderr
    assert "rollback complete" not in stderr
    assert output.exists()
    assert output.read_bytes() != b"old output\n"
    backups = list(directory.glob(".annotater-backup-*"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == b"old output\n"
    assert str(backups[0].resolve()) in stderr
    assert provenance.read_bytes() == b"old provenance\n"
    assert list(directory.glob(".annotater-*.tmp")) == []


def test_rollback_unlink_failure_without_backup_reports_rollback_failure(
    files, capsys, monkeypatch
):
    directory, query, annot = files
    output = directory / "out.tsv"
    provenance = directory / "run.json"
    output_abs = str(output.resolve())
    provenance_abs = str(provenance.resolve())
    real_unlink = os.unlink

    def fail_provenance_publish(src, dst):
        return (
            os.path.abspath(dst) == provenance_abs
            and os.path.basename(src).startswith(".annotater-")
            and src.endswith(".tmp")
        )

    def failing_output_unlink(path, *args, **kwargs):
        if os.path.abspath(os.fspath(path)) == output_abs:
            raise OSError("simulated rollback unlink failure")
        return real_unlink(path, *args, **kwargs)

    fake, _calls = _fail_replace_on(fail_provenance_publish)
    monkeypatch.setattr(cli.os, "replace", fake)
    monkeypatch.setattr(cli.os, "unlink", failing_output_unlink)
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            output,
            "--provenance",
            str(provenance),
        ),
    )
    assert code == 1
    assert stdout == ""
    assert "failed to publish provenance" in stderr
    assert "rollback failed" in stderr
    assert "could not remove newly published" in stderr
    assert output_abs in stderr
    assert "simulated rollback unlink failure" in stderr
    assert "rollback complete" not in stderr
    assert output.exists()
    assert output.read_bytes().startswith(b"coord_chr\t")
    assert not provenance.exists()
    assert list(directory.glob(".annotater-backup-*")) == []
    assert list(directory.glob(".annotater-*.tmp")) == []


# ---------------------------------------------------------------------------
# stdout semantics with provenance
# ---------------------------------------------------------------------------


def test_broken_pipe_with_provenance_is_exit_1_and_publishes_nothing(
    files, monkeypatch
):
    directory, query, annot = files
    provenance = directory / "run.json"

    class BrokenStdout:
        def write(self, _text):
            raise BrokenPipeError(32, "Broken pipe")

        def flush(self):
            raise BrokenPipeError(32, "Broken pipe")

    monkeypatch.setattr(sys, "stdout", BrokenStdout())
    error_buffer = io.StringIO()
    with contextlib.redirect_stderr(error_buffer):
        code = cli.main(
            _argv(
                query,
                annot,
                "-",
                "--output-format",
                "tsv",
                "--provenance",
                str(provenance),
            )
        )
    assert code == 1
    assert "failed to write output to stdout" in error_buffer.getvalue()
    assert not provenance.exists()
    _assert_no_temp_files(directory)


def test_broken_pipe_preserves_existing_provenance_with_force(
    files, monkeypatch
):
    directory, query, annot = files
    provenance = directory / "run.json"
    provenance.write_bytes(b"old provenance\n")

    class BrokenStdout:
        def write(self, _text):
            raise BrokenPipeError(32, "Broken pipe")

        def flush(self):
            raise BrokenPipeError(32, "Broken pipe")

    monkeypatch.setattr(sys, "stdout", BrokenStdout())
    error_buffer = io.StringIO()
    with contextlib.redirect_stderr(error_buffer):
        code = cli.main(
            _argv(
                query,
                annot,
                "-",
                "--output-format",
                "tsv",
                "--provenance",
                str(provenance),
                "--force",
            )
        )
    assert code == 1
    assert provenance.read_bytes() == b"old provenance\n"
    _assert_no_temp_files(directory)


def test_stdout_provenance_publication_failure_restores_previous_provenance(
    files, capsys, monkeypatch
):
    directory, query, annot = files
    provenance = directory / "run.json"
    provenance.write_bytes(b"old provenance\n")
    provenance_abs = str(provenance.resolve())

    def fail_provenance_publish(src, dst):
        return (
            os.path.abspath(dst) == provenance_abs
            and os.path.basename(src).startswith(".annotater-")
            and src.endswith(".tmp")
        )

    fake, _calls = _fail_replace_on(fail_provenance_publish)
    monkeypatch.setattr(cli.os, "replace", fake)
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            "-",
            "--output-format",
            "tsv",
            "--provenance",
            str(provenance),
            "--force",
        ),
    )
    assert code == 1
    assert stdout != ""
    assert "failed to publish provenance" in stderr
    assert "cannot be retracted" in stderr
    assert "rollback complete" in stderr
    assert provenance.read_bytes() == b"old provenance\n"
    _assert_no_temp_files(directory)


def test_stdout_provenance_refused_without_force_if_exists(files, capsys):
    directory, query, annot = files
    provenance = directory / "run.json"
    provenance.write_bytes(b"old provenance\n")
    code, stdout, stderr = _run(
        capsys,
        _argv(
            query,
            annot,
            "-",
            "--output-format",
            "tsv",
            "--provenance",
            str(provenance),
        ),
    )
    assert code == 2
    assert stdout == ""
    assert provenance.read_bytes() == b"old provenance\n"


# ---------------------------------------------------------------------------
# Backward compatibility without --provenance
# ---------------------------------------------------------------------------


def test_without_provenance_no_record_file_is_created(files, capsys):
    directory, query, annot = files
    output = directory / "out.tsv"
    before = {path.name for path in directory.iterdir()}
    code, stdout, stderr = _run(capsys, _argv(query, annot, output))
    assert code == 0, stderr
    assert stdout == ""
    assert stderr == ""
    after = {path.name for path in directory.iterdir()}
    assert after - before == {"out.tsv"}
    assert list(directory.glob("*.json")) == []
    _assert_no_temp_files(directory)
    lines = output.read_text("utf-8").splitlines()
    assert len(lines) == 2
