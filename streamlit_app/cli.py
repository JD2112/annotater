"""AnnotateR command-line interface (ADR 0003, M3.3d).

Thin terminal interface over the shared scientific core
(``streamlit_app.core.execution``) and the shared internal load/serialize
module (``streamlit_app.core.io_runs``).  It contains no scientific logic of
its own and imports no HTTP, session or Streamlit code.

Frozen grammar::

    annotater --version
    annotater annotate [options]

Results go only to the destination file (or stdout with ``--output -``);
all diagnostics, warnings and errors go to stderr.  Exit codes:
``0`` success, ``2`` usage/validation/``AnnotationError`` (including
``no_feature_match``) and engine-unavailable, ``1`` execution/backend and
environment/I/O failures.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from importlib import metadata
from pathlib import Path
from typing import List, Optional, Sequence

from streamlit_app.core import io_runs
from streamlit_app.core.chrom_registry import (
    CustomRegistryError,
    RegistryError,
    resolve_registry_source,
)
from streamlit_app.core.execution import (
    AnnotationError,
    AnnotationExecutionError,
    AnnotationRequest,
    execute_annotation,
)
from streamlit_app.core.schema import CanonicalSchemaError
from streamlit_app.core.vcf_contigs import ChromosomeContigCollisionError
from streamlit_app.core.vcf_export import VCFExportError

OUTPUT_EXTENSIONS = {
    ".csv": "csv",
    ".tsv": "tsv",
    ".xlsx": "xlsx",
    ".vcf": "vcf",
}

EXIT_SUCCESS = 0
EXIT_FAILURE = 1
EXIT_USAGE = 2


class _CommandError(Exception):
    """Internal control-flow error carrying a stable exit code."""

    def __init__(self, exit_code: int, message: str):
        self.exit_code = exit_code
        self.message = message
        super().__init__(message)


def _emit_error(message: str) -> None:
    print(f"annotater: error: {message}", file=sys.stderr)


def _emit_warning(message: str) -> None:
    print(f"annotater: warning: {message}", file=sys.stderr)


def _package_version() -> str:
    """Installed package version from metadata, never hardcoded."""
    try:
        return metadata.version("annotater")
    except metadata.PackageNotFoundError:
        return "source-uninstalled"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="annotater",
        allow_abbrev=False,
        description="AnnotateR — genomic interval annotation CLI.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {_package_version()}",
    )
    subparsers = parser.add_subparsers(
        dest="command", metavar="COMMAND", required=True
    )
    annotate = subparsers.add_parser(
        "annotate",
        allow_abbrev=False,
        help="Annotate genomic intervals with a genomic annotation file.",
        description="Run one annotation through the shared AnnotateR core.",
    )
    annotate.add_argument(
        "--query",
        metavar="FILE",
        required=True,
        help="Query interval file (BED/GFF/GTF/VCF or custom table).",
    )
    annotate.add_argument(
        "--annotation",
        metavar="FILE",
        required=True,
        help="Annotation interval file.",
    )
    annotate.add_argument(
        "--engine",
        choices=("bedtools", "polars-bio"),
        required=True,
        help="Execution engine (required; no default, no fallback).",
    )
    annotate.add_argument(
        "--mode",
        choices=("overlap", "contains", "within", "closest"),
        default="overlap",
        help="Annotation operation (default: overlap).",
    )
    annotate.add_argument(
        "--join",
        choices=("left", "inner"),
        default="left",
        help="Join direction (default: left).",
    )
    feature_group = annotate.add_mutually_exclusive_group()
    feature_group.add_argument(
        "--feature-type",
        dest="feature_types",
        action="append",
        metavar="NAME",
        help="Feature type to keep for GFF/GTF annotation (repeatable; default: gene).",
    )
    feature_group.add_argument(
        "--no-feature-filter",
        action="store_true",
        help="Disable the GFF/GTF feature filter.",
    )
    annotate.add_argument(
        "--use-strand",
        action="store_true",
        help="Require matching explicit strands.",
    )
    annotate.add_argument(
        "--min-overlap",
        type=float,
        metavar="FLOAT",
        default=None,
        help="Minimum overlap fraction in [0, 1] for overlap mode (0 means no minimum).",
    )
    annotate.add_argument(
        "--query-coordinates",
        choices=("auto", "0-based", "1-based"),
        default="auto",
        help="Coordinate system declaration for the query file (default: auto).",
    )
    annotate.add_argument(
        "--annotation-coordinates",
        choices=("auto", "0-based", "1-based"),
        default="auto",
        help="Coordinate system declaration for the annotation file (default: auto).",
    )
    annotate.add_argument(
        "--query-chr-col",
        metavar="NAME",
        help="Custom query chromosome column name.",
    )
    annotate.add_argument(
        "--query-start-col",
        metavar="NAME",
        help="Custom query start column name.",
    )
    annotate.add_argument(
        "--query-end-col",
        metavar="NAME",
        help="Custom query end column name (omit for single positions).",
    )
    annotate.add_argument(
        "--query-strand-col",
        metavar="NAME",
        help="Custom query strand column name (optional).",
    )
    annotate.add_argument(
        "--assembly",
        metavar="ID",
        help=(
            "Bundled genome assembly id or alias (requires --chr-naming; "
            "mutually exclusive with --chrom-mapping)."
        ),
    )
    annotate.add_argument(
        "--chrom-mapping",
        metavar="FILE",
        help=(
            "Custom chromosome mapping file (requires --chr-naming; "
            "mutually exclusive with --assembly)."
        ),
    )
    annotate.add_argument(
        "--chr-naming",
        choices=("ensembl", "ucsc", "refseq", "genbank", "assembly"),
        help="Target chromosome naming; omit to keep names as provided.",
    )
    annotate.add_argument(
        "--output",
        metavar="PATH",
        required=True,
        help="Output file path (.csv/.tsv/.xlsx/.vcf) or '-' for stdout.",
    )
    annotate.add_argument(
        "--output-format",
        choices=("csv", "tsv", "vcf"),
        help="Text format required with --output - (refused for files).",
    )
    annotate.add_argument(
        "--filter",
        dest="filter_type",
        choices=("all", "matched", "unmatched"),
        default="all",
        help="Export row filter (default: all).",
    )
    annotate.add_argument(
        "--force",
        action="store_true",
        help="Atomically overwrite an existing output destination.",
    )
    return parser


def _resolve_path(path: str) -> str:
    return os.path.realpath(os.path.abspath(path))


def _validate_output_format(
    parser: argparse.ArgumentParser, args: argparse.Namespace
) -> str:
    if args.output == "-":
        if args.output_format is None:
            parser.error(
                "--output - requires --output-format (one of: csv, tsv, vcf)"
            )
        return args.output_format
    if args.output_format is not None:
        parser.error(
            "--output-format is only accepted with --output -; "
            "file destinations infer the format from the extension"
        )
    suffix = Path(args.output).suffix.lower()
    output_format = OUTPUT_EXTENSIONS.get(suffix)
    if output_format is None:
        supported = ", ".join(OUTPUT_EXTENSIONS)
        parser.error(
            f"cannot infer output format from {args.output!r}; "
            f"supported extensions: {supported}"
        )
    return output_format


def _validate_chromosome_source(
    parser: argparse.ArgumentParser, args: argparse.Namespace
) -> None:
    if args.assembly is not None and args.chrom_mapping is not None:
        parser.error(
            "--assembly and --chrom-mapping are mutually exclusive; "
            "choose one chromosome source"
        )
    if (
        args.assembly is not None or args.chrom_mapping is not None
    ) and args.chr_naming is None:
        parser.error(
            "--assembly and --chrom-mapping require --chr-naming "
            "(omit both to keep chromosome names as provided)"
        )


def _validate_destination(
    parser: argparse.ArgumentParser, args: argparse.Namespace
) -> None:
    if args.output == "-":
        return
    if os.path.isdir(args.output):
        parser.error(f"output path {args.output!r} is a directory")
    resolved_output = _resolve_path(args.output)
    for flag, value in (
        ("--query", args.query),
        ("--annotation", args.annotation),
        ("--chrom-mapping", args.chrom_mapping),
    ):
        if value is not None and _resolve_path(value) == resolved_output:
            parser.error(
                f"refusing output path {args.output!r}: it aliases the "
                f"{flag} input file {value!r}; an output must never "
                "overwrite an input"
            )
    if os.path.lexists(args.output) and not args.force:
        parser.error(
            f"output file {args.output!r} already exists; "
            "pass --force to overwrite it"
        )


def _load_dataset(path: str, role: str, declared):
    try:
        fmt, df, needs_mapping = io_runs.load_uploaded_dataset(
            str(path), role, declared
        )
    except OSError as exc:
        raise _CommandError(
            EXIT_FAILURE, f"cannot read {role} file {path!r}: {exc}"
        ) from None
    except Exception as exc:
        raise _CommandError(
            EXIT_USAGE, f"cannot load {role} file {path!r}: {exc}"
        ) from None
    return fmt, df, needs_mapping


def _load_custom_mapping(path: str):
    try:
        with open(path, "rb") as handle:
            content = handle.read()
    except OSError as exc:
        raise _CommandError(
            EXIT_FAILURE, f"cannot read chromosome mapping file {path!r}: {exc}"
        ) from None
    try:
        return resolve_registry_source(mapping=content)
    except (CustomRegistryError, RegistryError) as exc:
        raise _CommandError(EXIT_USAGE, str(exc)) from None


def _atomic_write(destination: str, data: bytes) -> None:
    """Publish ``data`` atomically via a temp file in the destination directory."""
    target = os.path.abspath(destination)
    directory = os.path.dirname(target) or os.curdir
    fd, temp_path = tempfile.mkstemp(
        prefix=".annotater-", suffix=".tmp", dir=directory
    )
    published = False
    try:
        try:
            current_umask = os.umask(0)
            os.umask(current_umask)
            os.chmod(temp_path, 0o666 & ~current_umask)
        except OSError:
            pass
        with os.fdopen(fd, "wb") as handle:
            fd = -1
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, target)
        published = True
    finally:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass
        if not published:
            try:
                os.unlink(temp_path)
            except OSError:
                pass


def _discard_broken_stdout() -> None:
    """Best-effort redirect of a broken stdout so shutdown cannot re-raise."""
    try:
        devnull = os.open(os.devnull, os.O_WRONLY)
        try:
            os.dup2(devnull, sys.stdout.fileno())
        finally:
            os.close(devnull)
    except Exception:
        pass


def _run_annotation(
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
    output_format: str,
    mapping_flags_provided: bool,
) -> int:
    declared_query = (
        None if args.query_coordinates == "auto" else args.query_coordinates
    )
    declared_annot = (
        None
        if args.annotation_coordinates == "auto"
        else args.annotation_coordinates
    )

    query_format, query_df, _query_needs_mapping = _load_dataset(
        args.query, "query", declared_query
    )
    if query_format == "custom":
        if not mapping_flags_provided:
            detected = ", ".join(repr(column) for column in query_df.columns)
            raise _CommandError(
                EXIT_USAGE,
                "query file is a custom coordinate file and requires an "
                f"explicit column mapping; detected columns: {detected}. "
                "Use --query-chr-col and --query-start-col (and optionally "
                "--query-end-col, --query-strand-col).",
            )
        for field_name, column in (
            ("chr_col", args.query_chr_col),
            ("start_col", args.query_start_col),
            ("end_col", args.query_end_col),
            ("strand_col", args.query_strand_col),
        ):
            if column is not None and column not in query_df.columns:
                raise _CommandError(
                    EXIT_USAGE,
                    f"{field_name} {column!r} is not a column of the query file",
                )
        try:
            query_df = io_runs.apply_custom_mapping(
                query_df,
                chr_col=args.query_chr_col,
                start_col=args.query_start_col,
                end_col=args.query_end_col or None,
                strand_col=args.query_strand_col or None,
                coord_system=(
                    "1-based"
                    if args.query_coordinates == "1-based"
                    else "0-based"
                ),
            )
        except (CanonicalSchemaError, ValueError, KeyError) as exc:
            raise _CommandError(
                EXIT_USAGE, f"Column mapping failed: {exc}"
            ) from None
    elif mapping_flags_provided:
        raise _CommandError(
            EXIT_USAGE,
            "--query-chr-col/--query-start-col/--query-end-col/"
            "--query-strand-col are only valid for a custom query file; "
            f"this query file was detected as format {query_format!r}",
        )

    annotation_format, annot_df, _annot_needs_mapping = _load_dataset(
        args.annotation, "annot", declared_annot
    )

    registry = None
    if args.chrom_mapping is not None:
        registry = _load_custom_mapping(args.chrom_mapping)

    if args.no_feature_filter:
        feature_types = ()
    elif args.feature_types is not None:
        feature_types = tuple(args.feature_types)
    else:
        feature_types = ("gene",)

    request = AnnotationRequest(
        query=query_df,
        annotation=annot_df,
        annotation_format=annotation_format,
        engine=args.engine,
        mode=args.mode,
        join=args.join,
        use_strand=args.use_strand,
        min_overlap=args.min_overlap,
        feature_types=feature_types,
        chr_naming=args.chr_naming,
        assembly=args.assembly if args.chrom_mapping is None else None,
        registry=registry,
        coord_vcf_header_lines=query_df.attrs.get("vcf_header_lines"),
    )

    try:
        outcome = execute_annotation(request)
    except AnnotationExecutionError as exc:
        raise _CommandError(EXIT_FAILURE, exc.message) from None
    except AnnotationError as exc:
        raise _CommandError(EXIT_USAGE, exc.message) from None
    except RegistryError as exc:
        raise _CommandError(EXIT_USAGE, str(exc)) from None

    for warning in outcome.warnings:
        _emit_warning(f"{warning.code}: {warning.message}")

    export_df = io_runs.filter_export_rows(
        outcome.result_df, args.filter_type
    )
    try:
        payload = io_runs.serialize_export(
            export_df,
            output_format,
            coord_format=query_format,
            original_header_lines=outcome.vcf_header_lines,
            contig_renames=outcome.vcf_contig_renames,
        )
    except (
        io_runs.UnsupportedExportFormatError,
        io_runs.VCFQueryRequiredError,
        VCFExportError,
        ChromosomeContigCollisionError,
        ValueError,
    ) as exc:
        raise _CommandError(EXIT_USAGE, str(exc)) from None
    except Exception as exc:
        raise _CommandError(
            EXIT_FAILURE, f"failed to serialize output: {exc}"
        ) from None

    if args.output == "-":
        if not isinstance(payload, str):
            raise _CommandError(
                EXIT_USAGE, "stdout output requires a textual format"
            )
        try:
            sys.stdout.write(payload)
            sys.stdout.flush()
        except (BrokenPipeError, OSError) as exc:
            _discard_broken_stdout()
            raise _CommandError(
                EXIT_FAILURE, f"failed to write output to stdout: {exc}"
            ) from None
        return EXIT_SUCCESS

    data = (
        payload.encode("utf-8") if isinstance(payload, str) else bytes(payload)
    )
    try:
        _atomic_write(args.output, data)
    except OSError as exc:
        raise _CommandError(
            EXIT_FAILURE, f"failed to write output {args.output!r}: {exc}"
        ) from None
    return EXIT_SUCCESS


def _run(argv: Optional[Sequence[str]]) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command != "annotate":  # pragma: no cover - argparse enforces
        parser.error("a subcommand is required")

    output_format = _validate_output_format(parser, args)
    _validate_chromosome_source(parser, args)
    if args.min_overlap is not None and args.mode != "overlap":
        parser.error("--min-overlap is only valid with --mode overlap")
    mapping_flags_provided = any(
        value is not None
        for value in (
            args.query_chr_col,
            args.query_start_col,
            args.query_end_col,
            args.query_strand_col,
        )
    )
    if mapping_flags_provided and (
        args.query_chr_col is None or args.query_start_col is None
    ):
        parser.error(
            "custom query mapping requires both --query-chr-col and "
            "--query-start-col"
        )
    _validate_destination(parser, args)
    return _run_annotation(args, parser, output_format, mapping_flags_provided)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Console-script entry point; returns the process exit code."""
    try:
        return _run(argv)
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return EXIT_SUCCESS
        return code if isinstance(code, int) else EXIT_USAGE
    except _CommandError as exc:
        _emit_error(exc.message)
        return exc.exit_code
    except BrokenPipeError as exc:
        _discard_broken_stdout()
        _emit_error(f"failed to write output: {exc}")
        return EXIT_FAILURE
    except Exception as exc:
        _emit_error(str(exc))
        return EXIT_FAILURE
