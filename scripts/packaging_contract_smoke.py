#!/usr/bin/env python3
"""Packaging-contract smoke for the installed-wheel CI job (ADR 0001).

Run with the installed wheel's virtualenv interpreter from a working
directory OUTSIDE the repository checkout, with no ``PYTHONPATH`` pointing
at the checkout, so every ``streamlit_app`` import must resolve from the
virtualenv's site-packages:

    <venv>/bin/python packaging_contract_smoke.py core
    <venv>/bin/python packaging_contract_smoke.py cli
    <venv>/bin/python packaging_contract_smoke.py app

``core`` runs in a virtualenv where the wheel was installed WITHOUT the
``app`` extra. It asserts the web application stack is not importable,
imports the scientific core from the virtualenv, loads the bundled
chromosome registry, and runs one small real annotation through
``streamlit_app.core.execution`` (engine: ``polars-bio``, a PyPI
dependency available on both CI runners; bedtools is covered by the test
matrix and the container smoke).

``cli`` runs in the same clean virtualenv (no ``app`` extra, outside the
checkout, empty ``PYTHONPATH``) and executes the real installed
``annotater`` console script: ``--version``, ``annotate --help``, a small
real annotation with ``polars-bio``, the stdout textual path, and a
usage-error exit code. It also confirms importing and running the CLI
module never pulls in the web stack.

``app`` runs after ``annotater[app]`` is installed and asserts the FastAPI
application module imports cleanly from the virtualenv.
"""

from __future__ import annotations

import contextlib
import importlib
import importlib.metadata
import importlib.util
import io
import os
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
SMOKE_QUERY = b"chr1\t100\t200\tq1\n"
SMOKE_ANNOT = (
    b"##gff-version 3\n"
    b"chr1\tsrc\tgene\t150\t250\t.\t+\t.\tID=g1\n"
)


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


def run_core_smoke() -> None:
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
        for flag in ("--query", "--annotation", "--engine", "--output"):
            if flag not in help_result.stdout:
                _fail(f"`annotater annotate --help` missing {flag}")
        if "--provenance" in help_result.stdout:
            _fail("`annotater annotate --help` exposes reserved --provenance")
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
        f"(engine={SMOKE_ENGINE}, script={script}, cli={cli_path})"
    )


def run_app_smoke() -> None:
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
