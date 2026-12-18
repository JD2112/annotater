#!/usr/bin/env python3
"""Packaging-contract smoke for the installed-wheel CI job (ADR 0001).

Run with the installed wheel's virtualenv interpreter from a working
directory OUTSIDE the repository checkout, with no ``PYTHONPATH`` pointing
at the checkout, so every ``streamlit_app`` import must resolve from the
virtualenv's site-packages:

    <venv>/bin/python packaging_contract_smoke.py core
    <venv>/bin/python packaging_contract_smoke.py cli
    <venv>/bin/python packaging_contract_smoke.py app

Every mode prints the observed runtime identity (system, machine, Python
version and the ``WHEEL`` tags of the installed binary dependencies) so a
CI log records the architecture that actually executed instead of
inferring it from a runner label.

``core`` runs in a virtualenv where the wheel was installed WITHOUT the
``app`` extra. It asserts the web application stack is not importable,
imports the scientific core from the virtualenv, loads the bundled
chromosome registry, and runs one small real annotation through
``streamlit_app.core.execution`` (engine: ``polars-bio``, a PyPI
dependency available on both CI runners).

``cli`` runs in the same clean virtualenv (no ``app`` extra, outside the
checkout, empty ``PYTHONPATH``) and executes the real installed
``annotater`` console script: ``--version``, ``annotate --help``, small
real annotations with BOTH engines (``polars-bio`` and ``bedtools``), the
stdout textual path, real annotations with ``--provenance run.json``
(verifying both files, the shipped ``annotater-run-record/1`` schema
resource, schema conformance without extra dependencies, independent
input/output SHA-256 digests, engine metadata and — for Bedtools — the
actual ``bedtools --version`` output, with ``engine.executed == "bedtools"``
proving no silent fallback to Polars-Bio), and a usage-error exit code. It
also confirms importing and running the CLI module never pulls in the web
stack.

``app`` runs after ``annotater[app]`` is installed and asserts the FastAPI
application module imports cleanly from the virtualenv.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib
import importlib.metadata
import importlib.resources
import importlib.util
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

FORBIDDEN_IN_CORE = ("streamlit", "fastapi", "anyio", "starlette", "plotly")
FORBIDDEN_IN_CLI = FORBIDDEN_IN_CORE + (
    "streamlit_app.api_server",
    "streamlit_app.api_sessions",
    "streamlit_app.api_registry",
)
SMOKE_ENGINE = "polars-bio"
SMOKE_BEDTOOLS_ENGINE = "bedtools"
RUNTIME_WHEEL_DISTRIBUTIONS = ("polars-bio", "pybedtools", "pysam")
SMOKE_QUERY = b"chr1\t100\t200\tq1\n"
SMOKE_ANNOT = (
    b"##gff-version 3\n"
    b"chr1\tsrc\tgene\t150\t250\t.\t+\t.\tID=g1\n"
)
PROVENANCE_SCHEMA_ID = "annotater-run-record/1"
PROVENANCE_SCHEMA_RESOURCE = "annotater_run_record_v1.schema.json"


def _fail(message: str) -> None:
    print(f"packaging-contract smoke: FAIL: {message}", file=sys.stderr)
    raise SystemExit(1)


def _assert_not_importable(module_name: str) -> None:
    if importlib.util.find_spec(module_name) is not None:
        _fail(f"{module_name} is importable in the core-only environment")
    try:
        importlib.import_module(module_name)
    except ModuleNotFoundError:
        pass
    else:
        _fail(f"{module_name} imported in the core-only environment")


def _import_from_venv(module_name: str):
    """Import ``module_name`` and assert its file lives in this virtualenv."""
    module = importlib.import_module(module_name)
    module_file = getattr(module, "__file__", None)
    if module_file is None:
        _fail(f"{module_name} has no __file__; expected a packaged module")
    resolved = Path(module_file).resolve()
    prefix = Path(sys.prefix).resolve()
    if not resolved.is_relative_to(prefix):
        _fail(
            f"{module_name} resolved outside the virtualenv: "
            f"{resolved} is not under {prefix}"
        )
    return module, resolved


def _wheel_tags(distribution: str) -> list[str]:
    """WHEEL tags recorded for an installed dependency (the wheel pip used)."""
    try:
        wheel = importlib.metadata.distribution(distribution).read_text("WHEEL")
    except (importlib.metadata.PackageNotFoundError, OSError):
        return []
    if not wheel:
        return []
    return [
        line.split(":", 1)[1].strip()
        for line in wheel.splitlines()
        if line.startswith("Tag:")
    ]


def _runtime_identity() -> dict:
    """Observed runtime architecture, recorded from the actual execution."""
    return {
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "wheel_tags": {
            name: _wheel_tags(name) for name in RUNTIME_WHEEL_DISTRIBUTIONS
        },
    }


def _record_runtime_identity() -> dict:
    identity = _runtime_identity()
    if not identity["machine"]:
        _fail("platform.machine() returned an empty architecture")
    for name in ("polars-bio", "pybedtools"):
        if not identity["wheel_tags"].get(name):
            _fail(
                f"no installed WHEEL tag recorded for {name}; cannot record "
                "the architecture of the wheel pip downloaded"
            )
    print(
        "packaging-contract smoke: runtime "
        + json.dumps(identity, sort_keys=True)
    )
    return identity


def _schema_type_matches(value, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return False


def _validate_against_schema(instance, schema, root=None, path: str = "$") -> None:
    """Dependency-free validator for the JSON Schema subset the record uses.

    The clean no-extra wheel environment does not install ``jsonschema``; the
    test suite validates with ``jsonschema`` (Draft 2020-12), while this
    smoke checks the shipped schema resource itself with the subset of
    keywords it uses: ``$ref`` (local ``#/$defs/...``), ``type``, ``const``,
    ``enum``, ``required``, ``properties``, ``additionalProperties``,
    ``items``, ``pattern``, ``minLength`` and ``minimum``.
    """
    if root is None:
        root = schema
    if "$ref" in schema:
        reference = schema["$ref"]
        if not reference.startswith("#/"):
            raise ValueError(f"{path}: unsupported schema $ref {reference!r}")
        target = root
        for part in reference[2:].split("/"):
            target = target[part]
        _validate_against_schema(instance, target, root, path)
        return
    if "const" in schema and instance != schema["const"]:
        raise ValueError(
            f"{path}: expected {schema['const']!r}, got {instance!r}"
        )
    if "enum" in schema and instance not in schema["enum"]:
        raise ValueError(
            f"{path}: value {instance!r} is not one of {schema['enum']!r}"
        )
    if "type" in schema:
        expected_types = schema["type"]
        if isinstance(expected_types, str):
            expected_types = [expected_types]
        if not any(_schema_type_matches(instance, t) for t in expected_types):
            raise ValueError(
                f"{path}: expected type {expected_types!r}, got "
                f"{type(instance).__name__} ({instance!r})"
            )
    if isinstance(instance, dict):
        for required in schema.get("required", []):
            if required not in instance:
                raise ValueError(f"{path}: missing required key {required!r}")
        properties = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        for key, item in instance.items():
            if key in properties:
                _validate_against_schema(
                    item, properties[key], root, f"{path}.{key}"
                )
            elif additional is False:
                raise ValueError(f"{path}: unexpected key {key!r}")
            elif isinstance(additional, dict):
                _validate_against_schema(
                    item, additional, root, f"{path}.{key}"
                )
    if isinstance(instance, list) and "items" in schema:
        for index, item in enumerate(instance):
            _validate_against_schema(
                item, schema["items"], root, f"{path}[{index}]"
            )
    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            raise ValueError(f"{path}: string shorter than {schema['minLength']}")
        if "pattern" in schema and re.search(schema["pattern"], instance) is None:
            raise ValueError(
                f"{path}: {instance!r} does not match {schema['pattern']!r}"
            )
    if (
        isinstance(instance, (int, float))
        and not isinstance(instance, bool)
        and "minimum" in schema
        and instance < schema["minimum"]
    ):
        raise ValueError(
            f"{path}: {instance!r} is below minimum {schema['minimum']}"
        )


def run_core_smoke() -> None:
    _record_runtime_identity()
    for name in FORBIDDEN_IN_CORE:
        _assert_not_importable(name)

    import pandas as pd

    execution, execution_path = _import_from_venv("streamlit_app.core.execution")
    _import_from_venv("streamlit_app.core")
    _import_from_venv("streamlit_app.core.annotator")
    catalog, catalog_path = _import_from_venv(
        "streamlit_app.core.chrom_registry.catalog"
    )
    loader, loader_path = _import_from_venv(
        "streamlit_app.core.chrom_registry.loader"
    )

    # (c) Bundled chromosome registry data is reachable from the wheel.
    assemblies = catalog.load_catalog()
    if not assemblies:
        _fail("bundled chromosome catalog is empty")
    if catalog.find_assembly("GRCh38") is None:
        _fail("bundled GRCh38 assembly is missing from catalog.json")
    registry = loader.load_registry("GRCh38")
    if registry.assembly_id != "GRCh38":
        _fail(f"unexpected assembly id loaded: {registry.assembly_id!r}")
    resolved = registry.resolve("chr1")
    if not resolved.resolved:
        _fail("bundled GRCh38 registry cannot resolve chr1")

    # (d) A real annotation run on a small synthetic fixture produces the
    # expected canonical rows.
    query = pd.DataFrame(
        {
            "chr": ["chrA", "chrA", "chrB"],
            "start": [10, 100, 0],
            "end": [20, 200, 5],
            "gene": ["g1", "g2", "g3"],
        }
    )
    annotation = pd.DataFrame(
        {
            "chr": ["chrA", "chrA"],
            "start": [5, 25],
            "end": [15, 35],
            "feature": ["gene", "exon"],
        }
    )
    outcome = execution.execute_annotation(
        execution.AnnotationRequest(
            query=query,
            annotation=annotation,
            annotation_format="gff",
            engine=SMOKE_ENGINE,
        )
    )
    frame = outcome.result_df
    expected_columns = [
        "coord_chr",
        "coord_start",
        "coord_end",
        "coord_gene",
        "annot_chr",
        "annot_start",
        "annot_end",
        "annot_feature",
        "has_overlap",
    ]
    if list(frame.columns) != expected_columns:
        _fail(f"unexpected canonical columns: {list(frame.columns)}")
    if len(frame) != 3:
        _fail(f"unexpected canonical row count: {len(frame)}")
    rows = frame.to_dict("records")
    if [row["coord_chr"] for row in rows] != ["chrA", "chrA", "chrB"]:
        _fail(f"unexpected coord_chr order: {[row['coord_chr'] for row in rows]}")
    intervals = [
        (int(row["coord_start"]), int(row["coord_end"])) for row in rows
    ]
    if intervals != [(10, 20), (100, 200), (0, 5)]:
        _fail(f"unexpected canonical intervals: {intervals}")
    if [bool(row["has_overlap"]) for row in rows] != [True, False, False]:
        _fail(
            "unexpected has_overlap values: "
            f"{[bool(row['has_overlap']) for row in rows]}"
        )
    matched = rows[0]
    if (
        matched["coord_gene"] != "g1"
        or matched["annot_chr"] != "chrA"
        or (int(matched["annot_start"]), int(matched["annot_end"])) != (5, 15)
        or matched["annot_feature"] != "gene"
    ):
        _fail(f"unexpected matched row: {matched}")
    if rows[1]["coord_gene"] != "g2" or rows[2]["coord_gene"] != "g3":
        _fail("query metadata was not preserved on unmatched rows")
    for row in rows[1:]:
        for column in ("annot_chr", "annot_start", "annot_end", "annot_feature"):
            if not pd.isna(row[column]):
                _fail(
                    f"unmatched row has non-missing {column}: {row[column]!r}"
                )
    if outcome.matched_query_count != 1:
        _fail(
            f"unexpected matched_query_count: {outcome.matched_query_count}"
        )
    if outcome.engine != SMOKE_ENGINE:
        _fail(f"unexpected engine: {outcome.engine!r}")

    for name in FORBIDDEN_IN_CORE:
        _assert_not_importable(name)

    print(
        "packaging-contract smoke: core OK "
        f"(engine={SMOKE_ENGINE}, execution={execution_path}, "
        f"catalog={catalog_path}, loader={loader_path})"
    )


def _run_console_script(
    script: Path,
    args: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: int,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(script), *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def run_cli_smoke() -> None:
    _record_runtime_identity()
    script = Path(sys.executable).with_name("annotater")
    if not script.is_file():
        _fail(f"installed console script not found beside interpreter: {script}")

    environment = os.environ.copy()
    environment["PYTHONPATH"] = ""
    environment["SOURCE_DATE_EPOCH"] = "1577836800"

    with tempfile.TemporaryDirectory(prefix="annotater-cli-smoke-") as tmp:
        workdir = Path(tmp)

        version = _run_console_script(
            script, ["--version"], cwd=workdir, env=environment, timeout=120
        )
        if version.returncode != 0:
            _fail(
                f"`annotater --version` exited {version.returncode}: "
                f"{version.stdout}{version.stderr}"
            )
        expected_version = importlib.metadata.version("annotater")
        if version.stdout.strip() != f"annotater {expected_version}":
            _fail(
                "unexpected `annotater --version` output: "
                f"{version.stdout!r} (expected annotater {expected_version})"
            )
        if version.stderr != "":
            _fail(f"`annotater --version` wrote to stderr: {version.stderr!r}")

        help_result = _run_console_script(
            script,
            ["annotate", "--help"],
            cwd=workdir,
            env=environment,
            timeout=120,
        )
        if help_result.returncode != 0:
            _fail(
                f"`annotater annotate --help` exited {help_result.returncode}: "
                f"{help_result.stdout}{help_result.stderr}"
            )
        for flag in ("--query", "--annotation", "--engine", "--output",
                     "--provenance"):
            if flag not in help_result.stdout:
                _fail(f"`annotater annotate --help` missing {flag}")
        if help_result.stderr != "":
            _fail(f"`annotater annotate --help` wrote to stderr: {help_result.stderr!r}")

        query = workdir / "query.bed"
        query.write_bytes(SMOKE_QUERY)
        annotation = workdir / "annot.gff3"
        annotation.write_bytes(SMOKE_ANNOT)
        output = workdir / "result.tsv"
        common = [
            "annotate",
            "--query",
            str(query),
            "--annotation",
            str(annotation),
            "--engine",
            SMOKE_ENGINE,
        ]
        annotation_run = _run_console_script(
            script,
            [*common, "--output", str(output)],
            cwd=workdir,
            env=environment,
            timeout=300,
        )
        if annotation_run.returncode != 0:
            _fail(
                f"`annotater annotate` exited {annotation_run.returncode}: "
                f"{annotation_run.stdout}{annotation_run.stderr}"
            )
        if annotation_run.stdout != "" or annotation_run.stderr != "":
            _fail(
                "`annotater annotate` (file output) must keep stdout and "
                f"stderr clean, got stdout={annotation_run.stdout!r} "
                f"stderr={annotation_run.stderr!r}"
            )
        lines = output.read_text("utf-8").splitlines()
        if len(lines) != 2:
            _fail(f"unexpected CLI result line count: {len(lines)}")
        header = lines[0].split("\t")
        row = dict(zip(header, lines[1].split("\t")))
        expected_cells = {
            "coord_chr": "chr1",
            "coord_start": "100",
            "coord_end": "200",
            "annot_chr": "chr1",
            "annot_start": "149",
            "annot_end": "250",
            "annot_feature": "gene",
            "has_overlap": "True",
        }
        for key, value in expected_cells.items():
            if row.get(key) != value:
                _fail(f"unexpected CLI result cell {key}: {row.get(key)!r} != {value!r}")

        stdout_run = _run_console_script(
            script,
            [*common, "--output", "-", "--output-format", "tsv"],
            cwd=workdir,
            env=environment,
            timeout=300,
        )
        if stdout_run.returncode != 0:
            _fail(
                f"`annotater annotate --output -` exited {stdout_run.returncode}: "
                f"{stdout_run.stdout}{stdout_run.stderr}"
            )
        if stdout_run.stdout != output.read_text("utf-8"):
            _fail("CLI stdout output differs from the equivalent file output")
        if stdout_run.stderr != "":
            _fail(f"CLI stdout run wrote to stderr: {stdout_run.stderr!r}")

        # Provenance record: real annotation with --provenance, both files,
        # shipped schema resource, schema conformance (dependency-free
        # validation), independent digests and version/engine metadata.
        provenance_output = workdir / "with_provenance.tsv"
        provenance_path = workdir / "run.json"
        provenance_run = _run_console_script(
            script,
            [
                *common,
                "--output",
                str(provenance_output),
                "--provenance",
                str(provenance_path),
            ],
            cwd=workdir,
            env=environment,
            timeout=300,
        )
        if provenance_run.returncode != 0:
            _fail(
                f"`annotater annotate --provenance` exited "
                f"{provenance_run.returncode}: "
                f"{provenance_run.stdout}{provenance_run.stderr}"
            )
        if provenance_run.stdout != "" or provenance_run.stderr != "":
            _fail(
                "`annotater annotate --provenance` must keep stdout and "
                f"stderr clean, got stdout={provenance_run.stdout!r} "
                f"stderr={provenance_run.stderr!r}"
            )
        if not provenance_output.is_file() or not provenance_path.is_file():
            _fail("`--provenance` did not publish both files")
        if provenance_output.read_text("utf-8") != output.read_text("utf-8"):
            _fail("provenance run output differs from the plain CLI output")

        core_module, core_path = _import_from_venv("streamlit_app.core")
        schema_resource = importlib.resources.files(core_module).joinpath(
            PROVENANCE_SCHEMA_RESOURCE
        )
        if not schema_resource.is_file():
            _fail(
                f"shipped provenance schema {PROVENANCE_SCHEMA_RESOURCE} is "
                f"not present in the installed package ({core_path})"
            )
        schema = json.loads(schema_resource.read_text("utf-8"))
        if schema.get("$schema") != "https://json-schema.org/draft/2020-12/schema":
            _fail("shipped provenance schema is not JSON Schema draft 2020-12")
        if schema.get("$id") != PROVENANCE_SCHEMA_ID:
            _fail(
                f"shipped provenance schema id is {schema.get('$id')!r}, "
                f"expected {PROVENANCE_SCHEMA_ID!r}"
            )
        record = json.loads(provenance_path.read_text("utf-8"))
        try:
            _validate_against_schema(record, schema)
        except ValueError as exc:
            _fail(f"provenance record violates the shipped schema: {exc}")
        if record.get("schema") != PROVENANCE_SCHEMA_ID:
            _fail(f"unexpected record schema: {record.get('schema')!r}")

        expected_version = importlib.metadata.version("annotater")
        if record["annotater"] != {
            "version": expected_version,
            "version_source": "installed-metadata",
        }:
            _fail(
                f"provenance annotater metadata mismatch: "
                f"{record['annotater']!r} (expected {expected_version!r} "
                "from installed metadata)"
            )
        if record["engine"]["requested"] != SMOKE_ENGINE:
            _fail(f"unexpected requested engine: {record['engine']['requested']!r}")
        if record["engine"]["executed"] != SMOKE_ENGINE:
            _fail(f"unexpected executed engine: {record['engine']['executed']!r}")
        if record["runtime"]["python_version"] != platform.python_version():
            _fail(
                f"unexpected python version in record: "
                f"{record['runtime']['python_version']!r}"
            )
        expected_engine_package = importlib.metadata.version(SMOKE_ENGINE)
        if (
            record["runtime"]["engine_packages"].get(SMOKE_ENGINE)
            != expected_engine_package
        ):
            _fail(
                f"unexpected {SMOKE_ENGINE} package version in record: "
                f"{record['runtime']['engine_packages'].get(SMOKE_ENGINE)!r} "
                f"(expected {expected_engine_package!r})"
            )
        query_bytes = query.read_bytes()
        annot_bytes = annotation.read_bytes()
        query_digest = hashlib.sha256(query_bytes).hexdigest()
        annot_digest = hashlib.sha256(annot_bytes).hexdigest()
        if record["inputs"]["query"]["sha256"] != query_digest:
            _fail("provenance query digest does not match the input bytes")
        if record["inputs"]["annotation"]["sha256"] != annot_digest:
            _fail("provenance annotation digest does not match the input bytes")
        if record["inputs"]["query"]["coordinate_system"] != {
            "declared": "auto",
            "applied": "0-based",
            "applied_reason": None,
        }:
            _fail(
                "unexpected query coordinate provenance: "
                f"{record['inputs']['query']['coordinate_system']!r}"
            )
        if record["inputs"]["annotation"]["coordinate_system"] != {
            "declared": "auto",
            "applied": "1-based",
            "applied_reason": None,
        }:
            _fail(
                "unexpected annotation coordinate provenance: "
                f"{record['inputs']['annotation']['coordinate_system']!r}"
            )
        published_output_bytes = provenance_output.read_bytes()
        if record["output"]["destination"] != str(provenance_output):
            _fail(
                f"unexpected output destination: "
                f"{record['output']['destination']!r}"
            )
        if record["output"]["format"] != "tsv" or record["output"]["filter"] != "all":
            _fail(f"unexpected output metadata: {record['output']!r}")
        output_digest = hashlib.sha256(published_output_bytes).hexdigest()
        if record["output"]["sha256"] != output_digest:
            _fail("provenance output digest does not match the published bytes")
        if record["output"]["bytes"] != len(published_output_bytes):
            _fail("provenance output byte count does not match the published bytes")

        # Bedtools engine from the installed wheel: real annotation with
        # --provenance, actual bedtools --version output, canonical output
        # content, digests, and engine.executed == "bedtools" (no fallback).
        bedtools_binary = shutil.which("bedtools")
        if bedtools_binary is None:
            _fail(
                "bedtools binary not found on PATH; the installed-wheel "
                "Bedtools smoke requires it"
            )
        bedtools_probe = subprocess.run(
            [bedtools_binary, "--version"],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        actual_bedtools_version = bedtools_probe.stdout.strip()
        if bedtools_probe.returncode != 0 or not actual_bedtools_version:
            _fail(
                f"`bedtools --version` failed ({bedtools_probe.returncode}): "
                f"{bedtools_probe.stdout}{bedtools_probe.stderr}"
            )

        bedtools_output = workdir / "with_provenance_bedtools.tsv"
        bedtools_provenance = workdir / "run_bedtools.json"
        bedtools_run = _run_console_script(
            script,
            [
                "annotate",
                "--query",
                str(query),
                "--annotation",
                str(annotation),
                "--engine",
                SMOKE_BEDTOOLS_ENGINE,
                "--output",
                str(bedtools_output),
                "--provenance",
                str(bedtools_provenance),
            ],
            cwd=workdir,
            env=environment,
            timeout=300,
        )
        if bedtools_run.returncode != 0:
            _fail(
                f"`annotater annotate --engine bedtools --provenance` exited "
                f"{bedtools_run.returncode}: "
                f"{bedtools_run.stdout}{bedtools_run.stderr}"
            )
        if bedtools_run.stdout != "" or bedtools_run.stderr != "":
            _fail(
                "`annotater annotate --engine bedtools --provenance` must keep "
                "stdout and stderr clean, got "
                f"stdout={bedtools_run.stdout!r} stderr={bedtools_run.stderr!r}"
            )
        if not bedtools_output.is_file() or not bedtools_provenance.is_file():
            _fail("Bedtools run with --provenance did not publish both files")
        bedtools_output_bytes = bedtools_output.read_bytes()
        if bedtools_output_bytes != output.read_bytes():
            _fail(
                "Bedtools canonical TSV output differs from the Polars-Bio "
                "canonical output"
            )
        bedtools_lines = bedtools_output_bytes.decode("utf-8").splitlines()
        if len(bedtools_lines) != 2:
            _fail(
                f"unexpected Bedtools CLI result line count: {len(bedtools_lines)}"
            )
        bedtools_header = bedtools_lines[0].split("\t")
        bedtools_row = dict(zip(bedtools_header, bedtools_lines[1].split("\t")))
        for key, value in expected_cells.items():
            if bedtools_row.get(key) != value:
                _fail(
                    f"unexpected Bedtools CLI result cell {key}: "
                    f"{bedtools_row.get(key)!r} != {value!r}"
                )

        bedtools_record = json.loads(bedtools_provenance.read_text("utf-8"))
        try:
            _validate_against_schema(bedtools_record, schema)
        except ValueError as exc:
            _fail(
                "Bedtools provenance record violates the shipped schema: "
                f"{exc}"
            )
        if bedtools_record.get("schema") != PROVENANCE_SCHEMA_ID:
            _fail(
                f"unexpected Bedtools record schema: "
                f"{bedtools_record.get('schema')!r}"
            )
        if bedtools_record["engine"] != {
            "requested": SMOKE_BEDTOOLS_ENGINE,
            "executed": SMOKE_BEDTOOLS_ENGINE,
            "label": "Bedtools",
        }:
            _fail(
                "Bedtools provenance engine metadata mismatch (a silent "
                f"fallback or wrong engine): {bedtools_record['engine']!r}"
            )
        if bedtools_record["runtime"]["bedtools"] != {
            "version_output": actual_bedtools_version,
            "unavailable_reason": None,
        }:
            _fail(
                "Bedtools provenance version metadata mismatch: "
                f"{bedtools_record['runtime']['bedtools']!r} "
                f"(actual `bedtools --version` {actual_bedtools_version!r})"
            )
        if bedtools_record["runtime"]["engine_packages"].get(
            "pybedtools"
        ) != importlib.metadata.version("pybedtools"):
            _fail(
                "Bedtools provenance pybedtools package version mismatch: "
                f"{bedtools_record['runtime']['engine_packages'].get('pybedtools')!r}"
            )
        if bedtools_record["inputs"]["query"]["sha256"] != query_digest:
            _fail("Bedtools provenance query digest does not match input bytes")
        if bedtools_record["inputs"]["annotation"]["sha256"] != annot_digest:
            _fail(
                "Bedtools provenance annotation digest does not match input bytes"
            )
        bedtools_output_digest = hashlib.sha256(bedtools_output_bytes).hexdigest()
        if bedtools_record["output"]["sha256"] != bedtools_output_digest:
            _fail(
                "Bedtools provenance output digest does not match the "
                "published bytes"
            )
        if bedtools_record["output"]["bytes"] != len(bedtools_output_bytes):
            _fail(
                "Bedtools provenance output byte count does not match the "
                "published bytes"
            )

        missing_engine_output = workdir / "missing_engine.tsv"
        usage_error = _run_console_script(
            script,
            [
                "annotate",
                "--query",
                str(query),
                "--annotation",
                str(annotation),
                "--output",
                str(missing_engine_output),
            ],
            cwd=workdir,
            env=environment,
            timeout=120,
        )
        if usage_error.returncode != 2:
            _fail(
                "missing --engine must exit 2, got "
                f"{usage_error.returncode}: {usage_error.stderr}"
            )
        if usage_error.stdout != "" or "usage:" not in usage_error.stderr.lower():
            _fail(f"unexpected usage-error streams: {usage_error.stdout!r} {usage_error.stderr!r}")
        if missing_engine_output.exists():
            _fail("usage error created an output file")

        cli_module, cli_path = _import_from_venv("streamlit_app.cli")
        inproc_output = workdir / "inproc.tsv"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(
            io.StringIO()
        ):
            exit_code = cli_module.main(
                [*common, "--output", str(inproc_output)]
            )
        if exit_code != 0:
            _fail(f"in-process CLI main returned {exit_code}")
        if inproc_output.read_text("utf-8") != output.read_text("utf-8"):
            _fail("in-process CLI output differs from the console-script output")
        leaked = [name for name in FORBIDDEN_IN_CLI if name in sys.modules]
        if leaked:
            _fail("CLI path imported web/session modules: " + ", ".join(leaked))

    for name in FORBIDDEN_IN_CORE:
        _assert_not_importable(name)
    print(
        "packaging-contract smoke: cli OK "
        f"(engines={SMOKE_ENGINE}+{SMOKE_BEDTOOLS_ENGINE}, "
        f"script={script}, cli={cli_path})"
    )


def run_app_smoke() -> None:
    _record_runtime_identity()
    api_server, api_path = _import_from_venv("streamlit_app.api_server")
    _import_from_venv("streamlit")
    _import_from_venv("fastapi")
    import fastapi

    if not hasattr(api_server, "app"):
        _fail("streamlit_app.api_server has no `app` attribute")
    if not isinstance(api_server.app, fastapi.FastAPI):
        _fail("streamlit_app.api_server.app is not a FastAPI application")
    print(f"packaging-contract smoke: app OK (api_server={api_path})")


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in {"core", "cli", "app"}:
        print(
            "usage: packaging_contract_smoke.py {core|cli|app}",
            file=sys.stderr,
        )
        return 2
    if argv[1] == "core":
        run_core_smoke()
    elif argv[1] == "cli":
        run_cli_smoke()
    else:
        run_app_smoke()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
