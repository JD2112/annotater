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
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from importlib import metadata, resources
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from streamlit_app.core import io_runs
from streamlit_app.core.chrom_registry import (
    CustomRegistryError,
    RegistryError,
    count_custom_mapping_rows,
    find_assembly,
    resolve_registry_source,
)
from streamlit_app.core.execution import (
    AnnotationError,
    AnnotationExecutionError,
    AnnotationRequest,
    _min_overlap_for,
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

PROVENANCE_SCHEMA = "annotater-run-record/1"
PROVENANCE_SCHEMA_RESOURCE = "annotater_run_record_v1.schema.json"
BEDTOOLS_VERSION_TIMEOUT_SECONDS = 10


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
        "--provenance",
        metavar="PATH",
        help=(
            "Write a versioned JSON reproducibility record "
            "(annotater-run-record/1) to FILE; file only, never stdout."
        ),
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


def _same_path(first: str, second: str) -> bool:
    """True when two paths alias the same file (resolved, symlink or hard link)."""
    if _resolve_path(first) == _resolve_path(second):
        return True
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


def _validate_destinations(
    parser: argparse.ArgumentParser, args: argparse.Namespace
) -> None:
    inputs = [
        (flag, value)
        for flag, value in (
            ("--query", args.query),
            ("--annotation", args.annotation),
            ("--chrom-mapping", args.chrom_mapping),
        )
        if value is not None
    ]

    destinations: List[Tuple[str, str]] = []
    if args.output != "-":
        if os.path.isdir(args.output):
            parser.error(f"output path {args.output!r} is a directory")
        destinations.append(("output", args.output))
    if args.provenance is not None:
        if args.provenance == "-":
            parser.error(
                "--provenance requires a file path; '-' (stdout) is not supported"
            )
        if not args.provenance:
            parser.error("--provenance requires a non-empty file path")
        if os.path.isdir(args.provenance):
            parser.error(f"provenance path {args.provenance!r} is a directory")
        destinations.append(("provenance", args.provenance))

    for role, path in destinations:
        for flag, value in inputs:
            if _same_path(path, value):
                if role == "output":
                    parser.error(
                        f"refusing output path {path!r}: it aliases the "
                        f"{flag} input file {value!r}; an output must never "
                        "overwrite an input"
                    )
                parser.error(
                    f"refusing provenance path {path!r}: it aliases the "
                    f"{flag} input file {value!r}; a provenance record must "
                    "never overwrite an input"
                )

    if len(destinations) == 2:
        output_path = destinations[0][1]
        provenance_path = destinations[1][1]
        if _same_path(output_path, provenance_path):
            parser.error(
                f"refusing output path {output_path!r}: it aliases the "
                f"provenance path {provenance_path!r}; the two destinations "
                "must be distinct files"
            )

    for role, path in destinations:
        if os.path.lexists(path) and not args.force:
            parser.error(
                f"{role} file {path!r} already exists; "
                "pass --force to overwrite it"
            )


def _load_dataset(
    path: str,
    role: str,
    declared,
    *,
    staged_path: Optional[str] = None,
):
    load_path = path if staged_path is None else staged_path
    try:
        fmt, df, needs_mapping = io_runs.load_uploaded_dataset(
            str(load_path), role, declared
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


def _read_input_bytes(path: str, role: str) -> bytes:
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError as exc:
        raise _CommandError(
            EXIT_FAILURE, f"cannot read {role} file {path!r}: {exc}"
        ) from None


def _stage_input(path: str, role: str, data: bytes, directory: str) -> str:
    suffix = Path(path).suffix
    try:
        fd, staged_path = tempfile.mkstemp(
            prefix=f"annotater-input-{role}-", suffix=suffix, dir=directory
        )
    except OSError as exc:
        raise _CommandError(
            EXIT_FAILURE, f"failed to stage {role} file {path!r}: {exc}"
        ) from None
    try:
        with os.fdopen(fd, "wb") as handle:
            fd = -1
            handle.write(data)
    except BaseException as exc:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            os.unlink(staged_path)
        except OSError:
            pass
        if isinstance(exc, OSError):
            raise _CommandError(
                EXIT_FAILURE, f"failed to stage {role} file {path!r}: {exc}"
            ) from None
        raise
    return staged_path


def _read_mapping_bytes(path: str) -> bytes:
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError as exc:
        raise _CommandError(
            EXIT_FAILURE, f"cannot read chromosome mapping file {path!r}: {exc}"
        ) from None


def _load_custom_mapping(path: str, content: Optional[bytes] = None):
    if content is None:
        content = _read_mapping_bytes(path)
    try:
        return resolve_registry_source(mapping=content)
    except (CustomRegistryError, RegistryError) as exc:
        raise _CommandError(EXIT_USAGE, str(exc)) from None


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _metadata_version(distribution: str) -> Optional[str]:
    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError:
        return None


def _bedtools_version_info() -> Tuple[Optional[str], Optional[str]]:
    binary = shutil.which("bedtools")
    if binary is None:
        return None, "bedtools binary not found on PATH"
    try:
        completed = subprocess.run(
            [binary, "--version"],
            capture_output=True,
            text=True,
            timeout=BEDTOOLS_VERSION_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"bedtools --version failed: {exc}"
    output = completed.stdout.strip()
    if completed.returncode != 0:
        detail = completed.stderr.strip() or output
        return (
            None,
            f"bedtools --version exited {completed.returncode}"
            + (f": {detail}" if detail else ""),
        )
    if not output:
        return None, "bedtools --version produced no output"
    return output, None


def _bundled_registry_digest(
    assembly_id: Optional[str],
) -> Tuple[Optional[str], Optional[str]]:
    if not assembly_id:
        return None, "canonical assembly id is unavailable"
    info = find_assembly(assembly_id)
    if info is None:
        return None, f"assembly {assembly_id!r} not found in bundled catalog"
    try:
        registry_bytes = (
            resources.files("streamlit_app.core.chrom_registry")
            .joinpath(info.registry_file)
            .read_bytes()
        )
    except OSError as exc:
        return None, f"cannot read bundled registry bytes: {exc}"
    return _sha256_hex(registry_bytes), None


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


def _unlink_quietly(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def _stage_file(destination: str, data: bytes, *, label: str) -> str:
    """Write complete artifact bytes to a temp file in destination's directory."""
    target = os.path.abspath(destination)
    directory = os.path.dirname(target) or os.curdir
    fd, temp_path = tempfile.mkstemp(
        prefix=".annotater-", suffix=".tmp", dir=directory
    )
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
    except BaseException:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass
        _unlink_quietly(temp_path)
        raise
    return temp_path


def _stage_artifact(destination: str, data: bytes, *, label: str) -> str:
    try:
        return _stage_file(destination, data, label=label)
    except OSError as exc:
        raise _CommandError(
            EXIT_FAILURE, f"failed to stage {label} {destination!r}: {exc}"
        ) from None


def _backup_file(path: str, *, label: str) -> str:
    """Rename an existing destination aside to a backup beside it."""
    target = os.path.abspath(path)
    directory = os.path.dirname(target) or os.curdir
    try:
        fd, backup_path = tempfile.mkstemp(
            prefix=".annotater-backup-", suffix=".bak", dir=directory
        )
        os.close(fd)
    except OSError as exc:
        raise _CommandError(
            EXIT_FAILURE,
            f"failed to create backup for {label} {path!r}: {exc}",
        ) from None
    try:
        os.replace(target, backup_path)
    except OSError as exc:
        _unlink_quietly(backup_path)
        raise _CommandError(
            EXIT_FAILURE,
            f"failed to back up existing {label} {path!r}: {exc}",
        ) from None
    return backup_path


def _rollback_publication(destinations, backups, published):
    """Best-effort restore to the pre-publication state; return problems."""
    problems = []
    for destination in destinations:
        backup_path = backups.get(destination)
        if backup_path is not None:
            if destination in published:
                try:
                    os.unlink(destination)
                except FileNotFoundError:
                    pass
                except OSError as exc:
                    problems.append(
                        f"could not remove newly published {destination!r} "
                        f"during rollback: {exc} (backup preserved at "
                        f"{backup_path!r})"
                    )
                    continue
            try:
                os.replace(backup_path, destination)
            except OSError as exc:
                problems.append(
                    f"could not restore {destination!r} from backup "
                    f"{backup_path!r}: {exc}"
                )
        elif destination in published:
            try:
                os.unlink(destination)
            except FileNotFoundError:
                pass
            except OSError as exc:
                problems.append(
                    f"could not remove newly published {destination!r}: {exc}"
                )
    return problems


def _publish_files_with_rollback(artifacts) -> None:
    """Publish staged artifacts in order with pre-publish backup and rollback.

    ``artifacts`` is an ordered sequence of ``(label, destination, temp_path)``.
    Existing destinations are renamed aside to backups beside them before the
    first artifact is published. A failure at any publication step triggers a
    best-effort rollback: previous destinations are restored by renaming the
    backups back and newly published destinations without a backup are
    removed. On success the backups are deleted; if deleting a backup fails
    after both destinations were published, the new destinations stay
    published (exit 0), the undeleted backup survives beside them with the
    previous destination bytes, and a best-effort warning names each preserved
    backup. That warning emission happens after publication is definitively
    complete and outside the rollback guard: a failure to write the warning is
    suppressed and never rolls back, unlinks or fails a completed publication.
    If rollback itself fails the backup paths are preserved and named in the
    error message.

    Honest crash window (ADR 0003, non-transactional): separate filesystem
    steps (backup renames, output rename, provenance rename, backup deletion)
    are not one atomic transaction, and concurrent writers to the same
    destinations are outside the single-writer contract (the existence check
    and the publish rename are not atomic). A crash can therefore leave:
    the new output published without the provenance record; a destination
    briefly absent with its ``.annotater-backup-*.bak`` backup beside it
    (crash between backup and publish); or an orphaned backup beside a
    successfully published destination (crash before cleanup). Every
    surviving backup holds the previous destination bytes for manual
    recovery.
    """
    destinations = [path for _label, path, _temp in artifacts]
    backups: Dict[str, str] = {}
    published: List[str] = []
    cleanup_problems: List[str] = []
    try:
        for label, path, _temp in artifacts:
            if os.path.lexists(path):
                backups[path] = _backup_file(path, label=label)
        for label, path, temp_path in artifacts:
            try:
                os.replace(temp_path, os.path.abspath(path))
            except Exception as exc:
                raise _CommandError(
                    EXIT_FAILURE,
                    f"failed to publish {label} {path!r}: {exc}",
                ) from None
            published.append(path)
        for _path, backup_path in list(backups.items()):
            try:
                os.unlink(backup_path)
            except OSError as exc:
                cleanup_problems.append(f"{backup_path!r}: {exc}")
    except Exception as exc:
        original_message = (
            exc.message if isinstance(exc, _CommandError) else str(exc)
        )
        problems = _rollback_publication(destinations, backups, published)
        if problems:
            raise _CommandError(
                EXIT_FAILURE,
                f"{original_message}; rollback failed: {'; '.join(problems)}. "
                "Recovery material was preserved; restore manually from the "
                "named backup path(s).",
            ) from None
        raise _CommandError(
            EXIT_FAILURE,
            f"{original_message}; rollback complete: pre-publication state "
            "restored",
        ) from None
    # Publication is complete; warning emission is best-effort diagnostics
    # outside the rollback guard and cannot undo a finished publication.
    for problem in cleanup_problems:
        try:
            _emit_warning(
                f"published files but could not remove backup file "
                f"{problem}; remove it manually"
            )
        except Exception:
            pass
    backups.clear()


def _publish_two_files(
    output_path: str,
    output_data: bytes,
    provenance_path: str,
    provenance_data: bytes,
) -> None:
    """Stage both artifacts, then publish output first and provenance second."""
    staged: List[str] = []
    try:
        output_temp = _stage_artifact(
            output_path, output_data, label="output"
        )
        staged.append(output_temp)
        provenance_temp = _stage_artifact(
            provenance_path, provenance_data, label="provenance"
        )
        staged.append(provenance_temp)
        _publish_files_with_rollback(
            [
                ("output", output_path, output_temp),
                ("provenance", provenance_path, provenance_temp),
            ]
        )
    finally:
        for temp_path in staged:
            _unlink_quietly(temp_path)


def _publish_stdout_and_provenance(
    payload: str,
    data: bytes,
    provenance_path: str,
    provenance_data: bytes,
) -> None:
    """Emit stdout, then publish provenance; a failed stream publishes nothing."""
    provenance_temp = _stage_artifact(
        provenance_path, provenance_data, label="provenance"
    )
    try:
        try:
            stdout_buffer = getattr(sys.stdout, "buffer", None)
            if stdout_buffer is not None:
                stdout_buffer.write(data)
                stdout_buffer.flush()
            else:
                sys.stdout.write(payload)
                sys.stdout.flush()
        except (BrokenPipeError, OSError) as exc:
            _discard_broken_stdout()
            raise _CommandError(
                EXIT_FAILURE, f"failed to write output to stdout: {exc}"
            ) from None
        try:
            _publish_files_with_rollback(
                [("provenance", provenance_path, provenance_temp)]
            )
        except _CommandError as exc:
            raise _CommandError(
                EXIT_FAILURE,
                f"{exc.message}; output already written to stdout cannot be "
                "retracted",
            ) from None
    finally:
        _unlink_quietly(provenance_temp)


def _serialize_provenance_record(record: Dict[str, Any]) -> bytes:
    try:
        text = json.dumps(
            record,
            ensure_ascii=False,
            indent=2,
            sort_keys=False,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise _CommandError(
            EXIT_FAILURE, f"failed to serialize provenance record: {exc}"
        ) from None
    return (text + "\n").encode("utf-8")


def _build_provenance_record(
    *,
    args: argparse.Namespace,
    outcome,
    request: AnnotationRequest,
    output_format: str,
    query_format: str,
    annotation_format: str,
    input_digests: Dict[str, str],
    query_custom_mapping: Optional[Dict[str, Optional[str]]],
    query_applied_system: Optional[str],
    annotation_applied_system: Optional[str],
    custom_mapping_info: Optional[Dict[str, Any]],
    feature_filter_requested: Dict[str, Any],
    exported_rows: int,
    output_bytes: bytes,
) -> Dict[str, Any]:
    annotater_version = _package_version()
    version_source = (
        "source-uninstalled"
        if annotater_version == "source-uninstalled"
        else "installed-metadata"
    )

    if outcome.engine == "bedtools":
        bedtools_version, bedtools_reason = _bedtools_version_info()
    else:
        bedtools_version = None
        bedtools_reason = (
            f"not queried: executed engine is {outcome.engine!r}"
        )

    feature_filter_effective = (
        outcome.feature_filter.as_dict()
        if outcome.feature_filter is not None
        else None
    )
    if feature_filter_effective is not None:
        feature_filter_reason = None
    elif args.no_feature_filter:
        feature_filter_reason = "feature filter disabled by --no-feature-filter"
    elif annotation_format not in ("gff", "gtf"):
        feature_filter_reason = (
            "feature filtering applies only to GFF/GTF annotations; "
            f"detected annotation format is {annotation_format!r}"
        )
    else:
        feature_filter_reason = (
            "the execution layer reported no applied feature filter"
        )

    if custom_mapping_info is not None:
        chromosome_source: Dict[str, Any] = {
            "kind": "custom-mapping",
            "chr_naming": args.chr_naming,
            "assembly": None,
            "custom_mapping": custom_mapping_info,
        }
    elif args.assembly is not None:
        normalization = outcome.chromosome_normalization
        assembly_id = (
            normalization.assembly_id if normalization is not None else None
        )
        registry_name = (
            normalization.registry_name if normalization is not None else None
        )
        registry_digest, digest_reason = _bundled_registry_digest(assembly_id)
        chromosome_source = {
            "kind": "assembly",
            "chr_naming": args.chr_naming,
            "assembly": {
                "requested": args.assembly,
                "assembly_id": assembly_id,
                "registry_name": registry_name,
                "registry_sha256": registry_digest,
                "registry_sha256_reason": digest_reason,
            },
            "custom_mapping": None,
        }
    else:
        chromosome_source = {
            "kind": "none",
            "chr_naming": args.chr_naming,
            "assembly": None,
            "custom_mapping": None,
        }

    normalization_dict = (
        outcome.chromosome_normalization.as_dict()
        if outcome.chromosome_normalization is not None
        else None
    )

    return {
        "schema": PROVENANCE_SCHEMA,
        "annotater": {
            "version": annotater_version,
            "version_source": version_source,
        },
        "runtime": {
            "python_version": platform.python_version(),
            "python_implementation": platform.python_implementation(),
            "engine_packages": {
                "polars-bio": _metadata_version("polars-bio"),
                "pybedtools": _metadata_version("pybedtools"),
                "pysam": _metadata_version("pysam"),
            },
            "bedtools": {
                "version_output": bedtools_version,
                "unavailable_reason": bedtools_reason,
            },
        },
        "engine": {
            "requested": request.engine,
            "executed": outcome.engine,
            "label": outcome.engine_label,
        },
        "parameters": {
            "mode": outcome.mode,
            "join": outcome.join,
            "use_strand": request.use_strand,
            "min_overlap": {
                "requested": request.min_overlap,
                "effective": _min_overlap_for(
                    outcome.mode, request.min_overlap
                ),
            },
            "feature_filter": {
                "requested": feature_filter_requested,
                "effective": feature_filter_effective,
                "reason": feature_filter_reason,
            },
        },
        "inputs": {
            "query": {
                "path": args.query,
                "sha256": input_digests["query"],
                "format": query_format,
                "coordinate_system": {
                    "declared": args.query_coordinates,
                    "applied": query_applied_system,
                    "applied_reason": (
                        None
                        if query_applied_system is not None
                        else "parser did not report source_coordinate_system"
                    ),
                },
                "custom_column_mapping": query_custom_mapping,
            },
            "annotation": {
                "path": args.annotation,
                "sha256": input_digests["annot"],
                "format": annotation_format,
                "coordinate_system": {
                    "declared": args.annotation_coordinates,
                    "applied": annotation_applied_system,
                    "applied_reason": (
                        None
                        if annotation_applied_system is not None
                        else "parser did not report source_coordinate_system"
                    ),
                },
                "custom_column_mapping": None,
            },
        },
        "chromosome_source": chromosome_source,
        "chromosome_normalization": normalization_dict,
        "statistics": {
            "query_rows": len(outcome.coord_df),
            "annotation_rows": len(outcome.annot_df),
            "result_rows": len(outcome.result_df),
            "matched_query_count": outcome.matched_query_count,
            "exported_rows": exported_rows,
            "elapsed_seconds": outcome.elapsed_seconds,
        },
        "warnings": [
            warning.as_dict() for warning in outcome.warnings
        ],
        "output": {
            "format": output_format,
            "filter": args.filter_type,
            "destination": args.output,
            "sha256": _sha256_hex(output_bytes),
            "bytes": len(output_bytes),
        },
    }


def _run_annotation(
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
    output_format: str,
    mapping_flags_provided: bool,
) -> int:
    if args.provenance is not None:
        with tempfile.TemporaryDirectory(prefix="annotater-inputs-") as staging:
            return _execute_annotation_run(
                args,
                parser,
                output_format,
                mapping_flags_provided,
                staging_dir=staging,
            )
    return _execute_annotation_run(
        args,
        parser,
        output_format,
        mapping_flags_provided,
        staging_dir=None,
    )


def _execute_annotation_run(
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
    output_format: str,
    mapping_flags_provided: bool,
    *,
    staging_dir: Optional[str],
) -> int:
    provenance_enabled = args.provenance is not None
    declared_query = (
        None if args.query_coordinates == "auto" else args.query_coordinates
    )
    declared_annot = (
        None
        if args.annotation_coordinates == "auto"
        else args.annotation_coordinates
    )
    input_digests: Dict[str, str] = {}

    def load_input(path: str, role: str, declared):
        if not provenance_enabled:
            return _load_dataset(path, role, declared)
        data = _read_input_bytes(path, role)
        staged = _stage_input(path, role, data, staging_dir)
        fmt, df, needs_mapping = _load_dataset(
            path, role, declared, staged_path=staged
        )
        input_digests[role] = _sha256_hex(data)
        return fmt, df, needs_mapping

    query_format, query_df, _query_needs_mapping = load_input(
        args.query, "query", declared_query
    )
    query_custom_mapping = None
    query_applied_system = None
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
        mapped_coord_system = (
            "1-based"
            if args.query_coordinates == "1-based"
            else "0-based"
        )
        try:
            query_df = io_runs.apply_custom_mapping(
                query_df,
                chr_col=args.query_chr_col,
                start_col=args.query_start_col,
                end_col=args.query_end_col or None,
                strand_col=args.query_strand_col or None,
                coord_system=mapped_coord_system,
            )
        except (CanonicalSchemaError, ValueError, KeyError) as exc:
            raise _CommandError(
                EXIT_USAGE, f"Column mapping failed: {exc}"
            ) from None
        query_custom_mapping = {
            "chr_col": args.query_chr_col,
            "start_col": args.query_start_col,
            "end_col": args.query_end_col or None,
            "strand_col": args.query_strand_col or None,
        }
        query_applied_system = io_runs.resolve_custom_coordinate_system(
            mapped_coord_system
        )
    elif mapping_flags_provided:
        raise _CommandError(
            EXIT_USAGE,
            "--query-chr-col/--query-start-col/--query-end-col/"
            "--query-strand-col are only valid for a custom query file; "
            f"this query file was detected as format {query_format!r}",
        )
    else:
        query_applied_system = query_df.attrs.get("source_coordinate_system")

    annotation_format, annot_df, _annot_needs_mapping = load_input(
        args.annotation, "annot", declared_annot
    )
    if annotation_format == "custom":
        annotation_applied_system = (
            io_runs.resolve_custom_coordinate_system(declared_annot)
        )
    else:
        annotation_applied_system = annot_df.attrs.get(
            "source_coordinate_system"
        )

    registry = None
    custom_mapping_info = None
    if args.chrom_mapping is not None:
        if provenance_enabled:
            mapping_content = _read_mapping_bytes(args.chrom_mapping)
            registry = _load_custom_mapping(
                args.chrom_mapping, content=mapping_content
            )
            custom_mapping_info = {
                "path": args.chrom_mapping,
                "sha256": _sha256_hex(mapping_content),
                "row_count": count_custom_mapping_rows(mapping_content),
            }
        else:
            registry = _load_custom_mapping(args.chrom_mapping)

    if args.no_feature_filter:
        feature_types = ()
        feature_filter_requested = {
            "option": "no-feature-filter",
            "feature_types": [],
        }
    elif args.feature_types is not None:
        feature_types = tuple(args.feature_types)
        feature_filter_requested = {
            "option": "feature-type",
            "feature_types": list(feature_types),
        }
    else:
        feature_types = ("gene",)
        feature_filter_requested = {
            "option": "default",
            "feature_types": list(feature_types),
        }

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
        data = payload.encode("utf-8")
    else:
        data = (
            payload.encode("utf-8") if isinstance(payload, str) else bytes(payload)
        )

    provenance_bytes = None
    if provenance_enabled:
        record = _build_provenance_record(
            args=args,
            outcome=outcome,
            request=request,
            output_format=output_format,
            query_format=query_format,
            annotation_format=annotation_format,
            input_digests=input_digests,
            query_custom_mapping=query_custom_mapping,
            query_applied_system=query_applied_system,
            annotation_applied_system=annotation_applied_system,
            custom_mapping_info=custom_mapping_info,
            feature_filter_requested=feature_filter_requested,
            exported_rows=len(export_df),
            output_bytes=data,
        )
        provenance_bytes = _serialize_provenance_record(record)

    if args.output == "-":
        if provenance_enabled:
            _publish_stdout_and_provenance(
                payload, data, args.provenance, provenance_bytes
            )
            return EXIT_SUCCESS
        try:
            sys.stdout.write(payload)
            sys.stdout.flush()
        except (BrokenPipeError, OSError) as exc:
            _discard_broken_stdout()
            raise _CommandError(
                EXIT_FAILURE, f"failed to write output to stdout: {exc}"
            ) from None
        return EXIT_SUCCESS

    if provenance_enabled:
        _publish_two_files(
            args.output, data, args.provenance, provenance_bytes
        )
        return EXIT_SUCCESS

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
    _validate_destinations(parser, args)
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
