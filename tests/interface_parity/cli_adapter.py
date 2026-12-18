"""CLI adapter for the interface-parity harness (M3.3d).

Drives the real CLI in-process (``streamlit_app.cli.main(argv)``) on a
temporary directory.  The parsed request and the execution outcome are
captured through a non-invasive wrapper around the CLI's call to the shared
core execution service (the CLI itself is not modified, and no presentation
transformation is applied): exit code, streams, the canonical result frame,
provenance per side, warnings, feature/chromosome reports and the actual
bytes the CLI publishes are returned raw for comparison with the core
reference and the committed API golden baseline.

The baseline files under ``tests/interface_parity/baseline/`` are read-only
inputs; this module never writes them.
"""

from __future__ import annotations

import contextlib
import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import pandas as pd

from streamlit_app import cli
from streamlit_app.core.execution import AnnotationOutcome, AnnotationRequest

from .cases import (
    ASSEMBLY_ID,
    ASSEMBLY_NAMING,
    CUSTOM_MAPPING_BYTES,
    CUSTOM_NAMING,
    MatrixCase,
)
from .golden import baseline_path, xlsx_semantics


@dataclass
class CliRun:
    """Raw observation of one in-process CLI invocation."""

    exit_code: int
    stdout: str
    stderr: str
    request: Optional[AnnotationRequest]
    outcome: Optional[AnnotationOutcome]

    @property
    def executed(self) -> bool:
        return self.outcome is not None and self.request is not None

    @property
    def result_df(self) -> Optional[pd.DataFrame]:
        return None if self.outcome is None else self.outcome.result_df

    @property
    def matched_query_count(self) -> Optional[int]:
        return None if self.outcome is None else self.outcome.matched_query_count

    @property
    def warnings(self) -> Optional[List[Dict[str, str]]]:
        if self.outcome is None:
            return None
        return [warning.as_dict() for warning in self.outcome.warnings]

    @property
    def chromosome_normalization(self) -> Optional[Dict[str, Any]]:
        if self.outcome is None or self.outcome.chromosome_normalization is None:
            return None
        return self.outcome.chromosome_normalization.as_dict()

    @property
    def feature_filter(self) -> Optional[Dict[str, Any]]:
        if self.outcome is None or self.outcome.feature_filter is None:
            return None
        return self.outcome.feature_filter.as_dict()

    @property
    def engine(self) -> Optional[str]:
        return None if self.outcome is None else self.outcome.engine

    @property
    def provenance(self) -> Optional[Dict[str, Dict[str, Any]]]:
        if self.request is None:
            return None
        return {
            "query_source_coordinate_system": _source_provenance(self.request.query),
            "annot_source_coordinate_system": _source_provenance(
                self.request.annotation
            ),
        }


def _source_provenance(df: pd.DataFrame) -> Dict[str, Any]:
    return {
        "present": "source_coordinate_system" in df.attrs,
        "value": df.attrs.get("source_coordinate_system"),
    }


def run_cli(argv: Sequence[str]) -> CliRun:
    """Run ``cli.main(argv)`` in-process and capture its raw observation."""
    captured: Dict[str, Any] = {}
    original_execute = cli.execute_annotation

    def recording_execute(request):
        captured["request"] = request
        outcome = original_execute(request)
        captured["outcome"] = outcome
        return outcome

    cli.execute_annotation = recording_execute
    stdout_buffer = io.StringIO()
    stderr_buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(stdout_buffer), contextlib.redirect_stderr(
            stderr_buffer
        ):
            exit_code = cli.main(list(argv))
    finally:
        cli.execute_annotation = original_execute
    return CliRun(
        exit_code=int(exit_code),
        stdout=stdout_buffer.getvalue(),
        stderr=stderr_buffer.getvalue(),
        request=captured.get("request"),
        outcome=captured.get("outcome"),
    )


def cli_coordinate_label(option: Optional[str]) -> str:
    """Translate a harness coordinate-system selector to the CLI flag value."""
    if not option:
        return "auto"
    if "1-based" in option:
        return "1-based"
    if "0-based" in option:
        return "0-based"
    return "auto"


def write_matrix_fixtures(
    case: MatrixCase, directory: Path
) -> tuple[Path, Path, Optional[Path]]:
    """Materialize the case fixtures under ``directory``."""
    directory.mkdir(parents=True, exist_ok=True)
    fixture = case.fixture
    query_path = directory / fixture.query_name
    query_path.write_bytes(fixture.query_bytes)
    annot_path = directory / fixture.annot_name
    annot_path.write_bytes(fixture.annot_bytes)
    mapping_path: Optional[Path] = None
    if case.chrom_source == "custom-mapping":
        mapping_path = directory / "mapping.tsv"
        mapping_path.write_bytes(CUSTOM_MAPPING_BYTES)
    return query_path, annot_path, mapping_path


def matrix_argv(
    case: MatrixCase,
    *,
    query_path: Path,
    annot_path: Path,
    mapping_path: Optional[Path],
    output_path: Path,
) -> List[str]:
    """The CLI argv for one matrix case and output destination."""
    fixture = case.fixture
    argv: List[str] = [
        "annotate",
        "--query",
        str(query_path),
        "--annotation",
        str(annot_path),
        "--engine",
        case.engine,
        "--mode",
        case.mode,
        "--join",
        case.join,
    ]
    if case.use_strand:
        argv.append("--use-strand")
    if case.mode == "overlap":
        argv += ["--min-overlap", f"{case.min_overlap:g}"]
    if fixture.mapping is not None:
        mapping = fixture.mapping
        argv += [
            "--query-chr-col",
            mapping.chr_col,
            "--query-start-col",
            mapping.start_col,
        ]
        if mapping.end_col is not None:
            argv += ["--query-end-col", mapping.end_col]
        if mapping.strand_col is not None:
            argv += ["--query-strand-col", mapping.strand_col]
    argv += [
        "--query-coordinates",
        cli_coordinate_label(fixture.query_coord_option),
        "--annotation-coordinates",
        cli_coordinate_label(fixture.annot_coord_option),
    ]
    if case.chrom_source == "assembly":
        argv += ["--assembly", ASSEMBLY_ID, "--chr-naming", ASSEMBLY_NAMING]
    elif case.chrom_source == "custom-mapping":
        assert mapping_path is not None
        argv += [
            "--chrom-mapping",
            str(mapping_path),
            "--chr-naming",
            CUSTOM_NAMING,
        ]
    argv += ["--filter", case.export_filter, "--output", str(output_path)]
    return argv


def cli_export_observation(path: Path, fmt: str) -> Dict[str, Any]:
    """Normalized observation of a published CLI output file."""
    content = path.read_bytes()
    if fmt == "xlsx":
        return {"status": 200, "xlsx": xlsx_semantics(content)}
    return {"status": 200, "text": content.decode("utf-8")}


def load_golden_cases(section: str) -> Dict[str, Any]:
    """Read-only access to one committed API golden baseline section."""
    return json.loads(baseline_path(section).read_text("utf-8"))["cases"]
