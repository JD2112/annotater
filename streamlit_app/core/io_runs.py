"""Shared internal load/serialize helpers for interface layers (ADR 0002).

This module is the single home for the framework-free interface-layer logic
that the FastAPI server and the future CLI both need:

1. Input loading: format detection -> parse -> the custom/needs-mapping
   branch, custom column mapping (``CustomParser.map_columns``, optional
   strand column, the end-from-start single-base rule), the declared
   coordinate-system default and normalization via the existing
   ``parse_and_normalize`` / ``normalize_intervals`` (including the
   ``source_coordinate_system`` provenance attribute carried by the parser).
2. Outcome serialization: the all/matched/unmatched export filter and the
   CSV / TSV / XLSX / VCF serializers (VCF only for VCF queries, preserving
   the existing restriction and header restoration).

It is an **internal** module: it is not re-exported from
``streamlit_app.core.__init__`` and is not a public Python API.  It imports
no FastAPI, Streamlit, session or HTTP code; HTTP status codes, headers,
sessions, revisions, cookies and the registry-XOR-assembly refusal stay in
the interface layer.
"""

from __future__ import annotations

import io
from typing import Optional, Sequence, Union

import pandas as pd

from .normalization import normalize_intervals, parse_and_normalize
from .parsers import CustomParser, FormatDetector
from .vcf_export import build_annotated_vcf


class UnsupportedExportFormatError(ValueError):
    """The requested export format is not one of CSV/TSV/XLSX/VCF."""

    def __init__(self, fmt: str):
        self.fmt = fmt
        super().__init__(f"Unsupported format {fmt}")


class VCFQueryRequiredError(ValueError):
    """VCF export was requested for a non-VCF query result."""


def resolve_custom_coordinate_system(option: Optional[str]) -> str:
    """UI coordinate-system selector -> explicit system for custom tables.

    Only an explicit ``1-based`` declaration selects 1-based; everything else
    (including ``Auto-detect``) defaults to ``0-based``, exactly as the
    historical custom-file mapping behavior.
    """
    if option and option.startswith("1-based"):
        return "1-based"
    return "0-based"


def load_uploaded_dataset(
    temp_path: str,
    role: str,
    declared: Optional[str],
    *,
    parse_and_normalize_fn=None,
    normalize_intervals_fn=None,
):
    """Detect, parse and normalize one uploaded file, synchronously.

    Returns ``(fmt, df, needs_mapping)``.  A custom coordinate file always
    requires an explicit column mapping for the query side; a custom
    annotation with canonical ``chr``/``start``/``end`` columns is
    normalized in place with the declared system defaulting to 0-based.

    The optional function hooks let the HTTP layer forward its current
    module-level bindings so existing monkeypatch seams keep applying at
    call time; they default to the core functions for other callers.
    """
    parse = parse_and_normalize if parse_and_normalize_fn is None else parse_and_normalize_fn
    normalize = normalize_intervals if normalize_intervals_fn is None else normalize_intervals_fn
    fmt = FormatDetector.detect(temp_path)
    if fmt == "custom":
        df = CustomParser.parse(temp_path)
        # A custom coordinate file always requires an explicit column
        # mapping: the declared coordinate system cannot be inferred from
        # the file. A custom annotation is normalized in place when it
        # already exposes the canonical columns.
        needs_mapping = role == "query" or not all(
            c in df.columns for c in ("chr", "start", "end")
        )
        if not needs_mapping and role == "annot":
            df = normalize(df, coordinate_system=declared or "0-based")
    else:
        df = parse(temp_path, fmt=fmt, declared_system=declared)
        needs_mapping = False
    return fmt, df, needs_mapping


def apply_custom_mapping(
    raw_df: pd.DataFrame,
    *,
    chr_col: str,
    start_col: str,
    end_col: Optional[str] = None,
    strand_col: Optional[str] = None,
    coord_system: str = "0-based",
    normalize_intervals_fn=None,
) -> pd.DataFrame:
    """Apply custom column mapping and normalize the mapped table.

    ``coord_system`` is the interface declaration label; the declared default
    rule (only explicit ``1-based`` selects 1-based) is applied here, as in
    the historical HTTP mapping path.  ``normalize_intervals_fn`` is the
    optional call-time hook used by the HTTP layer's monkeypatch seams.
    """
    end_col = end_col or None
    strand_col = strand_col or None
    system = resolve_custom_coordinate_system(coord_system)
    unmapped_cols = [
        c
        for c in raw_df.columns
        if c not in (chr_col, start_col, end_col, strand_col)
    ]
    normalize = (
        normalize_intervals
        if normalize_intervals_fn is None
        else normalize_intervals_fn
    )
    mapped_df = CustomParser.map_columns(
        raw_df, chr_col, start_col, end_col, unmapped_cols
    )
    if strand_col is not None:
        mapped_df["strand"] = raw_df[strand_col]
    if end_col is None:
        # A single position is exactly one base in the declared source
        # system.
        start_numeric = pd.to_numeric(mapped_df["start"], errors="coerce")
        mapped_df["end"] = (
            start_numeric if system == "1-based" else start_numeric + 1
        )
    return normalize(mapped_df, coordinate_system=system)


def filter_export_rows(df: pd.DataFrame, filter_type: str) -> pd.DataFrame:
    """Apply the matched/unmatched/all export filter (``has_overlap``)."""
    if filter_type == "matched" and "has_overlap" in df.columns:
        return df[df["has_overlap"] == True]
    if filter_type == "unmatched" and "has_overlap" in df.columns:
        return df[df["has_overlap"] == False]
    return df


def serialize_csv(df: pd.DataFrame) -> str:
    """CSV bytes as UTF-8 text (no index column)."""
    return df.to_csv(index=False)


def serialize_tsv(df: pd.DataFrame) -> str:
    """TSV bytes as UTF-8 text (no index column)."""
    return df.to_csv(index=False, sep="\t")


def serialize_xlsx(df: pd.DataFrame) -> bytes:
    """XLSX workbook bytes with the historical ``Annotated`` sheet."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Annotated")
    return buffer.getvalue()


def serialize_vcf(
    df: pd.DataFrame,
    *,
    coord_format: Optional[str],
    original_header_lines: Optional[Sequence[str]] = None,
    contig_renames=None,
) -> str:
    """Annotated VCF text, only for VCF queries (existing restriction).

    VCF export is only meaningful for VCF query input: the exporter
    fabricates records from canonical intervals, so REF/ALT would be
    synthetic placeholders for BED/GFF/custom input.  ``original_header_lines``
    and ``contig_renames`` preserve/restore the source VCF header metadata.
    """
    if coord_format != "vcf":
        raise VCFQueryRequiredError(
            "VCF export is only available when the query input is a "
            "VCF file; this result was produced from "
            f"{coord_format or 'an unknown'} input. Export "
            "as CSV, TSV or Excel instead."
        )
    return build_annotated_vcf(
        df,
        original_header_lines=original_header_lines,
        contig_renames=contig_renames,
    )


def serialize_export(
    df: pd.DataFrame,
    fmt: str,
    *,
    coord_format: Optional[str] = None,
    original_header_lines: Optional[Sequence[str]] = None,
    contig_renames=None,
) -> Union[str, bytes]:
    """Serialize an export frame in the requested format."""
    if fmt == "csv":
        return serialize_csv(df)
    if fmt == "tsv":
        return serialize_tsv(df)
    if fmt == "xlsx":
        return serialize_xlsx(df)
    if fmt == "vcf":
        return serialize_vcf(
            df,
            coord_format=coord_format,
            original_header_lines=original_header_lines,
            contig_renames=contig_renames,
        )
    raise UnsupportedExportFormatError(fmt)
