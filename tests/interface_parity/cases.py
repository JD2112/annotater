"""Case matrix and fixtures for the interface-parity harness (M3.3c).

Covering design
---------------
The ADR 0003 case-matrix categories are the factors below.  Running their
full cross-product would produce 5*4*2*2*2*3*3*2 = 2,880 cases, so the
matrix is a **pairwise covering array**: a deterministic greedy generator
builds a small list of cases such that

* every level of every factor appears at least once, and
* every pair of levels from any two distinct factors appears together in
  at least one case.

``test_matrix_coverage.py`` verifies both properties programmatically, so a
change to the generator or the factor levels cannot silently drop coverage.
Because every pair is covered, every format level is paired with every
mode/join/strand/min_overlap/chromosome-source/filter/engine level at least
once, without paying for the full cross-product.

Factors
-------
``format``          bed, gff, gtf, vcf, custom-with-mapping
``mode``            overlap, contains, within, closest
``join``            left, inner
``use_strand``      False, True
``min_overlap``     0.0 (server maps 0.0 -> None), 0.5
``chrom_source``    none, assembly, custom-mapping
``export_filter``   all, matched, unmatched
``engine``          bedtools, polars-bio

All successful matrix cases exercise CSV/TSV/XLSX exports (byte-equal for
CSV/TSV, semantic for XLSX) and VCF export; VCF export on a non-VCF query is
expected to be refused with HTTP 400 (the existing restriction).  Provenance
fields are captured per case: the response-basis provenance fields
(``matched_query_count``, normalization report, warnings, feature filter) via
the execute response body, and ``source_coordinate_system`` per side via the
session's stored canonical table metadata (the byte the shared loader
produces).  Extension-neutral declarations, the custom single-base rule and
custom annotation normalization are pinned by the declarations suite.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from streamlit_app.core import (
    CustomParser,
    FormatDetector,
    normalize_intervals,
    parse_and_normalize,
)
from streamlit_app.core.execution import (
    AnnotationError,
    AnnotationRequest,
    execute_annotation,
)
from streamlit_app.core.schema import (
    InvalidIntervalError,
    MalformedFileError,
)

# ---------------------------------------------------------------------------
# Canonical synthetic genomic fixture
#
# Every format level encodes the same semantic intervals in its own source
# convention.  Coordinates below are canonical 0-based half-open intervals.
#
# Query rows:
#   q_hit      chr1 [100,200) +  fully inside a0
#   q_multi    chr1 [300,400) -  overlaps a1 (50%, opposite strand) and
#                                a2 (30%, same strand)
#   q_unmatched chr2 [500,600) + no overlap (far from a4)
#   q_within   chrM [50,70)   -  fully inside a3
#   q_no_annot chr3 [100,200) + no annotation on chr3 (closest unmatched)
# Annotation rows (all feature="gene", 0-based half-open):
#   a0 chr1 [80,220)  +  g_plus
#   a1 chr1 [350,450) +  g_opp
#   a2 chr1 [370,400) -  g_same
#   a3 chrM [40,120)  -  g_chrM
#   a4 chr2 [900,950) +  g_far
# ---------------------------------------------------------------------------

QUERY_ROWS = (
    ("chr1", 100, 200, "+", "q_hit"),
    ("chr1", 300, 400, "-", "q_multi"),
    ("chr2", 500, 600, "+", "q_unmatched"),
    ("chrM", 50, 70, "-", "q_within"),
    ("chr3", 100, 200, "+", "q_no_annot"),
)

ANNOT_ROWS = (
    ("chr1", 80, 220, "+", "gene", "g_plus"),
    ("chr1", 350, 450, "+", "gene", "g_opp"),
    ("chr1", 370, 400, "-", "gene", "g_same"),
    ("chrM", 40, 120, "-", "gene", "g_chrM"),
    ("chr2", 900, 950, "+", "gene", "g_far"),
)


def _bed_query() -> bytes:
    lines = [
        f"{chrom}\t{start}\t{end}\t{name}\t0\t{strand}\n"
        for chrom, start, end, strand, name in QUERY_ROWS
    ]
    return "".join(lines).encode("utf-8")


def _bed_annot() -> bytes:
    lines = [
        f"{chrom}\t{start}\t{end}\t{name}\t0\t{strand}\n"
        for chrom, start, end, strand, _, name in ANNOT_ROWS
    ]
    return "".join(lines).encode("utf-8")


def _gff_query() -> bytes:
    lines = ["##gff-version 3\n"]
    lines += [
        f"{chrom}\tquery\tregion\t{start + 1}\t{end}\t.\t{strand}\t.\t"
        f"ID={name};Name={name}\n"
        for chrom, start, end, strand, name in QUERY_ROWS
    ]
    return "".join(lines).encode("utf-8")


def _gff_annot() -> bytes:
    lines = ["##gff-version 3\n"]
    lines += [
        f"{chrom}\tsrc\t{feature}\t{start + 1}\t{end}\t.\t{strand}\t.\t"
        f"ID={name};Name={name}\n"
        for chrom, start, end, strand, feature, name in ANNOT_ROWS
    ]
    return "".join(lines).encode("utf-8")


def _gtf_query() -> bytes:
    lines = [
        f"{chrom}\tquery\tregion\t{start + 1}\t{end}\t.\t{strand}\t.\t"
        f'gene_id "{name}"; transcript_id "{name}";\n'
        for chrom, start, end, strand, name in QUERY_ROWS
    ]
    return "".join(lines).encode("utf-8")


def _gtf_annot() -> bytes:
    lines = [
        f"{chrom}\tsrc\t{feature}\t{start + 1}\t{end}\t.\t{strand}\t.\t"
        f'gene_id "{name}"; gene_name "{name}";\n'
        for chrom, start, end, strand, feature, name in ANNOT_ROWS
    ]
    return "".join(lines).encode("utf-8")


def _vcf_query() -> bytes:
    lines = [
        "##fileformat=VCFv4.2\n",
        "##contig=<ID=chr1>\n",
        "##contig=<ID=chr2>\n",
        "##contig=<ID=chrM>\n",
        "##contig=<ID=chr3>\n",
        '##INFO=<ID=END,Number=1,Type=Integer,Description="End position">\n',
        '##INFO=<ID=DP,Number=1,Type=Integer,Description="Read depth">\n',
        '##FORMAT=<ID=GT,Number=1,Type=String,Description="Genotype">\n',
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tS1\n",
    ]
    qualities = ("50", "40", ".", "60", "30")
    filters = ("PASS", "PASS", ".", "LowQual", "PASS")
    samples = ("0/1", "0/1", "./.", "1/1", "0/1")
    for row, qual, filt, sample in zip(QUERY_ROWS, qualities, filters, samples):
        chrom, start, end, _strand, name = row
        vid = "." if name == "q_unmatched" else name
        lines.append(
            f"{chrom}\t{start + 1}\t{vid}\tA\tT\t{qual}\t{filt}\t"
            f"END={end};DP=10\tGT\t{sample}\n"
        )
    return "".join(lines).encode("utf-8")


def _vcf_annot() -> bytes:
    lines = [
        "##fileformat=VCFv4.2\n",
        "##contig=<ID=chr1>\n",
        "##contig=<ID=chr2>\n",
        "##contig=<ID=chrM>\n",
        '##INFO=<ID=END,Number=1,Type=Integer,Description="End position">\n',
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n",
    ]
    for chrom, start, end, _strand, _feature, name in ANNOT_ROWS:
        lines.append(
            f"{chrom}\t{start + 1}\t{name}\tA\tT\t50\tPASS\tEND={end}\n"
        )
    return "".join(lines).encode("utf-8")


def _custom_query() -> bytes:
    lines = ["Chromosome,Start,End,Strand,Name\n"]
    lines += [
        f"{chrom},{start},{end},{strand},{name}\n"
        for chrom, start, end, strand, name in QUERY_ROWS
    ]
    return "".join(lines).encode("utf-8")


def _custom_annot() -> bytes:
    lines = ["chr,start,end,strand,feature,name\n"]
    lines += [
        f"{chrom},{start},{end},{strand},{feature},{name}\n"
        for chrom, start, end, strand, feature, name in ANNOT_ROWS
    ]
    return "".join(lines).encode("utf-8")


#: Bundled assembly used by the ``assembly`` chromosome-source level.
ASSEMBLY_ID = "GRCh38"
ASSEMBLY_NAMING = "ensembl"

#: Custom chromosome mapping used by the ``custom-mapping`` level and the
#: custom-registry error case.  It shares the five-column custom format.
CUSTOM_MAPPING_BYTES = (
    b"assembly\tucsc\tensembl\tgenbank\trefseq\n"
    b"1\tchr1\t1\tCM000001.1\tNC_000001.1\n"
    b"2\tchr2\t2\tCM000002.1\tNC_000002.1\n"
    b"MT\tchrM\tMT\tNC_000023.1\tNC_012920.1\n"
    b"3\tchr3\t3\tCM000003.1\tNC_000003.1\n"
)
CUSTOM_NAMING = "ensembl"

#: Pinned VCF ``##date`` source epoch: 2020-01-01 UTC -> ``20200101``.
SOURCE_DATE_EPOCH = "1577836800"


@dataclass(frozen=True)
class MappingSpec:
    chr_col: str
    start_col: str
    end_col: Optional[str]
    strand_col: Optional[str]
    coord_system_option: str
    effective_system: str

    def payload(self) -> Dict[str, Any]:
        return {
            "chr_col": self.chr_col,
            "start_col": self.start_col,
            "end_col": self.end_col,
            "strand_col": self.strand_col,
            "coord_system": self.coord_system_option,
        }


@dataclass(frozen=True)
class FormatFixture:
    query_name: str
    query_bytes: bytes
    query_format: str
    query_coord_option: Optional[str]
    query_declared_system: Optional[str]
    annot_name: str
    annot_bytes: bytes
    annot_format: str
    annot_coord_option: Optional[str]
    annot_declared_system: Optional[str]
    mapping: Optional[MappingSpec] = None


CUSTOM_QUERY_MAPPING = MappingSpec(
    chr_col="Chromosome",
    start_col="Start",
    end_col="End",
    strand_col="Strand",
    coord_system_option="Auto-detect",
    effective_system="0-based",
)

FORMAT_FIXTURES: Dict[str, FormatFixture] = {
    "bed": FormatFixture(
        query_name="query.bed",
        query_bytes=_bed_query(),
        query_format="bed",
        query_coord_option="Auto-detect",
        query_declared_system=None,
        annot_name="annot.bed",
        annot_bytes=_bed_annot(),
        annot_format="bed",
        annot_coord_option="Auto-detect",
        annot_declared_system=None,
    ),
    "gff": FormatFixture(
        query_name="query.gff3",
        query_bytes=_gff_query(),
        query_format="gff",
        query_coord_option="Auto-detect",
        query_declared_system=None,
        annot_name="annot.gff3",
        annot_bytes=_gff_annot(),
        annot_format="gff",
        annot_coord_option="Auto-detect",
        annot_declared_system=None,
    ),
    "gtf": FormatFixture(
        query_name="query.gtf",
        query_bytes=_gtf_query(),
        query_format="gtf",
        query_coord_option="Auto-detect",
        query_declared_system=None,
        annot_name="annot.gtf",
        annot_bytes=_gtf_annot(),
        annot_format="gtf",
        annot_coord_option="Auto-detect",
        annot_declared_system=None,
    ),
    "vcf": FormatFixture(
        query_name="query.vcf",
        query_bytes=_vcf_query(),
        query_format="vcf",
        query_coord_option="Auto-detect",
        query_declared_system=None,
        annot_name="annot.vcf",
        annot_bytes=_vcf_annot(),
        annot_format="vcf",
        annot_coord_option="Auto-detect",
        annot_declared_system=None,
    ),
    "custom-with-mapping": FormatFixture(
        query_name="query.csv",
        query_bytes=_custom_query(),
        query_format="custom",
        query_coord_option="Auto-detect",
        query_declared_system=None,
        annot_name="annot.csv",
        annot_bytes=_custom_annot(),
        annot_format="custom",
        annot_coord_option="Auto-detect",
        annot_declared_system=None,
        mapping=CUSTOM_QUERY_MAPPING,
    ),
}


# ---------------------------------------------------------------------------
# Action vocabulary (used by the API adapter)
# ---------------------------------------------------------------------------


def upload_action(
    role: str,
    name: str,
    content: bytes,
    coord_system: Optional[str] = None,
    *,
    label: Optional[str] = None,
    media_type: str = "text/plain",
) -> Dict[str, Any]:
    return {
        "op": "upload",
        "label": label or f"upload_{role}",
        "role": role,
        "name": name,
        "content": content,
        "coord_system": coord_system,
        "media_type": media_type,
    }


def apply_mapping_action(payload: Dict[str, Any], *, label: str = "apply_mapping") -> Dict[str, Any]:
    return {"op": "apply_mapping", "label": label, "payload": dict(payload)}


def registry_action(content: bytes, *, label: str = "upload_registry") -> Dict[str, Any]:
    return {"op": "registry", "label": label, "content": content}


def execute_action(payload: Dict[str, Any], *, label: str = "execute") -> Dict[str, Any]:
    return {"op": "execute", "label": label, "payload": dict(payload)}


def export_action(fmt: str, filter_type: str, *, label: Optional[str] = None) -> Dict[str, Any]:
    return {
        "op": "export",
        "label": label or f"export_{fmt}",
        "fmt": fmt,
        "filter_type": filter_type,
    }


# ---------------------------------------------------------------------------
# Matrix case model and covering design
# ---------------------------------------------------------------------------

MATRIX_FACTORS: Tuple[Tuple[str, Tuple[Any, ...]], ...] = (
    ("format", ("bed", "gff", "gtf", "vcf", "custom-with-mapping")),
    ("mode", ("overlap", "contains", "within", "closest")),
    ("join", ("left", "inner")),
    ("use_strand", (False, True)),
    ("min_overlap", (0.0, 0.5)),
    ("chrom_source", ("none", "assembly", "custom-mapping")),
    ("export_filter", ("all", "matched", "unmatched")),
    ("engine", ("bedtools", "polars-bio")),
)


@dataclass(frozen=True)
class MatrixCase:
    id: str
    format: str
    mode: str
    join: str
    use_strand: bool
    min_overlap: float
    chrom_source: str
    export_filter: str
    engine: str

    @property
    def fixture(self) -> FormatFixture:
        return FORMAT_FIXTURES[self.format]

    @property
    def feature_types(self) -> Tuple[str, ...]:
        return ("gene",)


def _pairwise_rows(
    factors: Sequence[Tuple[str, Tuple[Any, ...]]],
) -> List[Dict[str, Any]]:
    """Deterministic greedy pairwise covering array.

    Starts from the first uncovered level pair (factor/level order is
    deterministic), extends each remaining factor with the level covering the
    most still-uncovered pairs, and removes the newly covered pairs.  The
    result covers every level of every factor and every pair of levels of any
    two distinct factors (verified in ``test_matrix_coverage.py``).
    """
    level_lists = [list(levels) for _name, levels in factors]
    window = len(factors)
    uncovered = set()
    for i in range(window):
        for j in range(i + 1, window):
            for a in level_lists[i]:
                for b in level_lists[j]:
                    uncovered.add((i, a, j, b))

    rows: List[Dict[str, Any]] = []
    while uncovered:
        # Deterministic first uncovered pair, independent of set iteration.
        i, a, j, b = min(
            uncovered,
            key=lambda p: (
                p[0],
                level_lists[p[0]].index(p[1]),
                p[2],
                level_lists[p[2]].index(p[3]),
            ),
        )
        row: List[Any] = [None] * window
        row[i] = a
        row[j] = b
        for k in range(window):
            if row[k] is not None:
                continue
            best_level = None
            best_count = -1
            for level in level_lists[k]:
                count = 0
                for m in range(window):
                    if m == k or row[m] is None:
                        continue
                    pair = (
                        (m, row[m], k, level)
                        if m < k
                        else (k, level, m, row[m])
                    )
                    if pair in uncovered:
                        count += 1
                if count > best_count:
                    best_count = count
                    best_level = level
            row[k] = best_level
        for i2 in range(window):
            for j2 in range(i2 + 1, window):
                uncovered.discard((i2, row[i2], j2, row[j2]))
        rows.append({name: row[idx] for idx, (name, _levels) in enumerate(factors)})
    return rows


def _case_id(index: int, row: Dict[str, Any]) -> str:
    strand = "stranded" if row["use_strand"] else "unstranded"
    min_overlap = "0" if row["min_overlap"] == 0 else str(row["min_overlap"])
    return (
        f"case-{index:02d}-{row['format']}-{row['mode']}-{row['join']}-"
        f"{strand}-min{min_overlap}-{row['chrom_source']}-"
        f"{row['export_filter']}-{row['engine']}"
    )


MATRIX_CASES: Tuple[MatrixCase, ...] = tuple(
    MatrixCase(
        id=_case_id(index, row),
        format=row["format"],
        mode=row["mode"],
        join=row["join"],
        use_strand=row["use_strand"],
        min_overlap=row["min_overlap"],
        chrom_source=row["chrom_source"],
        export_filter=row["export_filter"],
        engine=row["engine"],
    )
    for index, row in enumerate(_pairwise_rows(MATRIX_FACTORS), start=1)
)


def matrix_execute_payload(case: MatrixCase) -> Dict[str, Any]:
    """The /api/execute request body implied by a matrix case.

    ``assembly`` is omitted (not ``None``) unless selected so the tab client
    can attach the custom registry revision when the chromosome source is a
    custom mapping; the server-side registry-XOR-assembly refusal is covered
    by the error suite.
    """
    payload: Dict[str, Any] = {
        "engine": case.engine,
        "mode": case.mode,
        "join": case.join,
        "feature_types": list(case.feature_types),
        "use_strand": case.use_strand,
        "min_overlap": float(case.min_overlap),
    }
    if case.chrom_source == "assembly":
        payload["assembly"] = ASSEMBLY_ID
        payload["chr_naming"] = ASSEMBLY_NAMING
    elif case.chrom_source == "custom-mapping":
        payload["chr_naming"] = CUSTOM_NAMING
    return payload


def matrix_actions(case: MatrixCase) -> List[Dict[str, Any]]:
    fixture = case.fixture
    actions: List[Dict[str, Any]] = [
        upload_action(
            "query",
            fixture.query_name,
            fixture.query_bytes,
            fixture.query_coord_option,
            label="upload_query",
        )
    ]
    if fixture.mapping is not None:
        actions.append(
            apply_mapping_action(fixture.mapping.payload(), label="apply_mapping")
        )
    actions.append(
        upload_action(
            "annot",
            fixture.annot_name,
            fixture.annot_bytes,
            fixture.annot_coord_option,
            label="upload_annot",
        )
    )
    if case.chrom_source == "custom-mapping":
        actions.append(registry_action(CUSTOM_MAPPING_BYTES, label="upload_registry"))
    actions.append(
        execute_action(matrix_execute_payload(case), label="execute")
    )
    for fmt in ("csv", "tsv", "xlsx", "vcf"):
        actions.append(
            export_action(fmt, case.export_filter, label=f"export_{fmt}")
        )
    return actions


# ---------------------------------------------------------------------------
# Error cases (in-scope interface/loading/export failures)
# ---------------------------------------------------------------------------


def _valid_interval_df() -> pd.DataFrame:
    return pd.DataFrame({
        "chr": ["chr1"],
        "start": [100],
        "end": [200],
    })


def _probe_bed_inverted(tmp_path) -> None:
    path = tmp_path / "bad.bed"
    path.write_bytes(b"chr1\t100\t50\n")
    parse_and_normalize(str(path))


def _probe_bed_non_numeric(tmp_path) -> None:
    path = tmp_path / "bad.bed"
    path.write_bytes(b"chr1\tnotnum\t20\n")
    parse_and_normalize(str(path))


def _probe_gff_wrong_fields(tmp_path) -> None:
    path = tmp_path / "bad.gff3"
    path.write_bytes(b"chr1\tsrc\tgene\n")
    parse_and_normalize(str(path))


def _probe_vcf_bad_pos(tmp_path) -> None:
    path = tmp_path / "bad.vcf"
    path.write_bytes(
        b"##fileformat=VCFv4.2\n"
        b"#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        b"chr1\tnotnum\tv1\tA\tT\t50\tPASS\t.\n"
    )
    parse_and_normalize(str(path))


def _probe_mapping_duplicate_roles(tmp_path) -> None:
    path = tmp_path / "q.csv"
    path.write_bytes(b"Chromosome\tStart\tEnd\nchr1\t10\t20\n")
    raw = CustomParser.parse(str(path))
    CustomParser.map_columns(raw, "Chromosome", "Chromosome", "End", [])


def _probe_mapping_invalid_start(tmp_path) -> None:
    path = tmp_path / "q.tsv"
    path.write_bytes(b"chrom\tpos\nchr1\tnotanumber\n")
    raw = CustomParser.parse(str(path))
    mapped = CustomParser.map_columns(raw, "chrom", "pos", None, [])
    start_numeric = pd.to_numeric(mapped["start"], errors="coerce")
    mapped["end"] = start_numeric + 1
    normalize_intervals(mapped, coordinate_system="0-based")


def _probe_execute_invalid_engine(tmp_path) -> None:
    df = _valid_interval_df()
    execute_annotation(
        AnnotationRequest(query=df, annotation=df.copy(), engine="nope")
    )


def _probe_execute_invalid_mode(tmp_path) -> None:
    df = _valid_interval_df()
    execute_annotation(
        AnnotationRequest(query=df, annotation=df.copy(), mode="sideways")
    )


def _probe_execute_invalid_join(tmp_path) -> None:
    df = _valid_interval_df()
    execute_annotation(
        AnnotationRequest(query=df, annotation=df.copy(), join="outer")
    )


def _probe_custom_query_without_mapping(tmp_path) -> None:
    path = tmp_path / "q.csv"
    path.write_bytes(b"Chromosome,Start,End,Strand,Name\nchr1,10,20,+,q1\n")
    raw = CustomParser.parse(str(path))
    execute_annotation(
        AnnotationRequest(query=raw, annotation=_valid_interval_df())
    )


def _probe_custom_annot_without_columns(tmp_path) -> None:
    path = tmp_path / "a.csv"
    path.write_bytes(b"Chromosome,Start,End\nchr1,10,20\n")
    raw = CustomParser.parse(str(path))
    execute_annotation(
        AnnotationRequest(query=_valid_interval_df(), annotation=raw)
    )


@dataclass(frozen=True)
class ErrorCase:
    id: str
    description: str
    actions: Tuple[Dict[str, Any], ...]
    core_error: Optional[type] = None
    core_probe: Optional[Callable[[Any], None]] = None


_VALID_QUERY_BED = upload_action(
    "query", "q.bed", b"chr1\t10\t20\n", "Auto-detect", label="upload_query"
)
_VALID_ANNOT_BED = upload_action(
    "annot", "a.bed", b"chr1\t15\t25\n", "Auto-detect", label="upload_annot"
)
_CUSTOM_QUERY_CSV = (
    b"Chromosome,Start,End,Strand,Name\n"
    b"chr1,100,200,+,q1\n"
)

ERROR_CASES: Tuple[ErrorCase, ...] = (
    ErrorCase(
        id="upload_bed_inverted_coordinates",
        description="BED interval with end <= start is refused at upload (400)",
        actions=(
            upload_action(
                "query", "bad.bed", b"chr1\t100\t50\n", "Auto-detect"
            ),
        ),
        core_error=InvalidIntervalError,
        core_probe=_probe_bed_inverted,
    ),
    ErrorCase(
        id="upload_bed_non_numeric_start",
        description="BED non-integer coordinate is refused at upload (400)",
        actions=(
            upload_action(
                "query", "bad.bed", b"chr1\tnotnum\t20\n", "Auto-detect"
            ),
        ),
        core_error=MalformedFileError,
        core_probe=_probe_bed_non_numeric,
    ),
    ErrorCase(
        id="upload_gff_wrong_field_count",
        description="GFF record without 9 columns is refused at upload (400)",
        actions=(
            upload_action(
                "query", "bad.gff3", b"chr1\tsrc\tgene\n", "Auto-detect"
            ),
        ),
        core_error=MalformedFileError,
        core_probe=_probe_gff_wrong_fields,
    ),
    ErrorCase(
        id="upload_vcf_bad_pos",
        description="VCF record with non-integer POS is refused at upload (400)",
        actions=(
            upload_action(
                "query",
                "bad.vcf",
                b"##fileformat=VCFv4.2\n"
                b"#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
                b"chr1\tnotnum\tv1\tA\tT\t50\tPASS\t.\n",
                "Auto-detect",
            ),
        ),
        core_error=MalformedFileError,
        core_probe=_probe_vcf_bad_pos,
    ),
    ErrorCase(
        id="apply_mapping_missing_column",
        description="Mapping a column that does not exist is refused (400)",
        actions=(
            upload_action(
                "query", "q.csv", _CUSTOM_QUERY_CSV, "Auto-detect"
            ),
            apply_mapping_action({
                "chr_col": "Nope",
                "start_col": "Start",
                "end_col": "End",
                "strand_col": None,
                "coord_system": "Auto-detect",
            }),
        ),
    ),
    ErrorCase(
        id="apply_mapping_duplicate_roles",
        description="One source column mapped to chr and start is refused (400)",
        actions=(
            upload_action(
                "query", "q.csv", _CUSTOM_QUERY_CSV, "Auto-detect"
            ),
            apply_mapping_action({
                "chr_col": "Chromosome",
                "start_col": "Chromosome",
                "end_col": "End",
                "strand_col": None,
                "coord_system": "Auto-detect",
            }),
        ),
        core_error=ValueError,
        core_probe=_probe_mapping_duplicate_roles,
    ),
    ErrorCase(
        id="apply_mapping_invalid_start_value",
        description="Non-numeric single-position start is refused at mapping (400)",
        actions=(
            upload_action(
                "query",
                "q.tsv",
                b"chrom\tpos\nchr1\tnotanumber\n",
                "Auto-detect",
            ),
            apply_mapping_action({
                "chr_col": "chrom",
                "start_col": "pos",
                "end_col": None,
                "strand_col": None,
                "coord_system": "Auto-detect",
            }),
        ),
        core_error=InvalidIntervalError,
        core_probe=_probe_mapping_invalid_start,
    ),
    ErrorCase(
        id="apply_mapping_no_query_loaded",
        description="Mapping with no query dataset loaded is refused (400)",
        actions=(
            apply_mapping_action({
                "chr_col": "chrom",
                "start_col": "start",
                "end_col": "end",
                "strand_col": None,
                "coord_system": "Auto-detect",
            }),
        ),
    ),
    ErrorCase(
        id="custom_query_without_mapping_execute",
        description="Executing an unmapped custom query is refused (400)",
        actions=(
            upload_action(
                "query", "q.csv", _CUSTOM_QUERY_CSV, "Auto-detect"
            ),
            _VALID_ANNOT_BED,
            execute_action({"engine": "bedtools", "mode": "overlap"}),
        ),
        core_error=AnnotationError,
        core_probe=_probe_custom_query_without_mapping,
    ),
    ErrorCase(
        id="custom_annotation_without_canonical_columns_execute",
        description="Executing with a custom annotation lacking canonical columns is refused (400)",
        actions=(
            _VALID_QUERY_BED,
            upload_action(
                "annot",
                "a.csv",
                b"Chromosome,Start,End\nchr1,10,20\n",
                "Auto-detect",
            ),
            execute_action({"engine": "bedtools", "mode": "overlap"}),
        ),
        core_error=AnnotationError,
        core_probe=_probe_custom_annot_without_columns,
    ),
    ErrorCase(
        id="execute_invalid_engine",
        description="Unknown engine is refused with AnnotationError 400",
        actions=(
            _VALID_QUERY_BED,
            _VALID_ANNOT_BED,
            execute_action({"engine": "nope", "mode": "overlap"}),
        ),
        core_error=AnnotationError,
        core_probe=_probe_execute_invalid_engine,
    ),
    ErrorCase(
        id="execute_invalid_mode",
        description="Unknown operation is refused with AnnotationError 400",
        actions=(
            _VALID_QUERY_BED,
            _VALID_ANNOT_BED,
            execute_action({"engine": "bedtools", "mode": "sideways"}),
        ),
        core_error=AnnotationError,
        core_probe=_probe_execute_invalid_mode,
    ),
    ErrorCase(
        id="execute_invalid_join",
        description="Unknown join is refused with AnnotationError 400",
        actions=(
            _VALID_QUERY_BED,
            _VALID_ANNOT_BED,
            execute_action({"engine": "bedtools", "join": "outer"}),
        ),
        core_error=AnnotationError,
        core_probe=_probe_execute_invalid_join,
    ),
    ErrorCase(
        id="export_unsupported_format",
        description="Unsupported export format is refused (400)",
        actions=(
            _VALID_QUERY_BED,
            _VALID_ANNOT_BED,
            execute_action({"engine": "bedtools", "mode": "overlap"}),
            export_action("parquet", "all"),
        ),
    ),
    ErrorCase(
        id="export_vcf_without_vcf_query",
        description="VCF export for a BED query is refused (400)",
        actions=(
            _VALID_QUERY_BED,
            _VALID_ANNOT_BED,
            execute_action({"engine": "bedtools", "mode": "overlap"}),
            export_action("vcf", "all"),
        ),
    ),
    ErrorCase(
        id="registry_source_conflict",
        description="Naming both a bundled assembly and a custom registry is refused (400, interface validation)",
        actions=(
            _VALID_QUERY_BED,
            _VALID_ANNOT_BED,
            registry_action(CUSTOM_MAPPING_BYTES, label="upload_registry"),
            execute_action({
                "engine": "bedtools",
                "mode": "overlap",
                "chr_naming": "ensembl",
                "assembly": ASSEMBLY_ID,
                "registry_rev": "__registry_rev__",
            }),
        ),
    ),
)


# ---------------------------------------------------------------------------
# Declaration / provenance cases (extension-neutral + custom single-base)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DeclarationCase:
    id: str
    description: str
    actions: Tuple[Dict[str, Any], ...]
    provenance_roles: Tuple[str, ...]
    expected_provenance: Dict[str, Dict[str, Any]]
    preview_step_label: str
    expected_preview_first: Dict[str, Any]


_TSV_BED_LIKE = b"chr1\t100\t200\n"
_CUSTOM_SINGLE_POSITION = b"chrom\tpos\nchr2\t50\n"
_CUSTOM_CANONICAL_ANNOT = b"chr,start,end,strand,feature\nchr1,80,220,+,gene\n"


def _single_position_mapping(option: str) -> Dict[str, Any]:
    return {
        "chr_col": "chrom",
        "start_col": "pos",
        "end_col": None,
        "strand_col": None,
        "coord_system": option,
    }


DECLARATION_CASES: Tuple[DeclarationCase, ...] = (
    DeclarationCase(
        id="tsv_query_auto_detect",
        description="Extension-neutral BED-like query keeps sniffed 0-based system",
        actions=(
            upload_action("query", "q.tsv", _TSV_BED_LIKE, "Auto-detect"),
        ),
        provenance_roles=("query",),
        expected_provenance={
            "query": {"present": True, "value": "0-based"},
        },
        preview_step_label="upload_query",
        expected_preview_first={"chr": "chr1", "start": 100, "end": 200},
    ),
    DeclarationCase(
        id="tsv_query_declared_one_based",
        description="Extension-neutral query honors explicit 1-based declaration",
        actions=(
            upload_action(
                "query", "q.tsv", _TSV_BED_LIKE, "1-based (GFF/GTF/VCF)"
            ),
        ),
        provenance_roles=("query",),
        expected_provenance={
            "query": {"present": True, "value": "1-based"},
        },
        preview_step_label="upload_query",
        expected_preview_first={"chr": "chr1", "start": 99, "end": 200},
    ),
    DeclarationCase(
        id="tsv_annot_auto_detect",
        description="Extension-neutral BED-like annotation keeps 0-based system",
        actions=(
            upload_action("annot", "a.tsv", _TSV_BED_LIKE, "Auto-detect"),
        ),
        provenance_roles=("annot",),
        expected_provenance={
            "annot": {"present": True, "value": "0-based"},
        },
        preview_step_label="upload_annot",
        expected_preview_first={"chr": "chr1", "start": 100, "end": 200},
    ),
    DeclarationCase(
        id="tsv_annot_declared_one_based",
        description="Extension-neutral annotation honors explicit 1-based declaration",
        actions=(
            upload_action(
                "annot", "a.tsv", _TSV_BED_LIKE, "1-based (GFF/GTF/VCF)"
            ),
        ),
        provenance_roles=("annot",),
        expected_provenance={
            "annot": {"present": True, "value": "1-based"},
        },
        preview_step_label="upload_annot",
        expected_preview_first={"chr": "chr1", "start": 99, "end": 200},
    ),
    DeclarationCase(
        id="custom_mapping_single_position_auto_detect",
        description="Missing end_col: single position becomes one base in default 0-based system",
        actions=(
            upload_action(
                "query", "s.tsv", _CUSTOM_SINGLE_POSITION, "Auto-detect"
            ),
            apply_mapping_action(_single_position_mapping("Auto-detect")),
        ),
        provenance_roles=("query",),
        expected_provenance={
            "query": {"present": False, "value": None},
        },
        preview_step_label="apply_mapping",
        expected_preview_first={"chr": "chr2", "start": 50, "end": 51},
    ),
    DeclarationCase(
        id="custom_mapping_single_position_one_based",
        description="Missing end_col: single position becomes one base in declared 1-based system",
        actions=(
            upload_action(
                "query",
                "s.tsv",
                _CUSTOM_SINGLE_POSITION,
                "1-based (GFF/GTF/VCF)",
            ),
            apply_mapping_action(
                _single_position_mapping("1-based (GFF/GTF/VCF)")
            ),
        ),
        provenance_roles=("query",),
        expected_provenance={
            "query": {"present": False, "value": None},
        },
        preview_step_label="apply_mapping",
        expected_preview_first={"chr": "chr2", "start": 49, "end": 50},
    ),
    DeclarationCase(
        id="custom_annotation_canonical_auto_detect",
        description="Canonical-column custom annotation normalizes in place with default 0-based",
        actions=(
            upload_action(
                "annot",
                "a.csv",
                _CUSTOM_CANONICAL_ANNOT,
                "Auto-detect",
            ),
        ),
        provenance_roles=("annot",),
        expected_provenance={
            "annot": {"present": False, "value": None},
        },
        preview_step_label="upload_annot",
        expected_preview_first={"chr": "chr1", "start": 80, "end": 220},
    ),
    DeclarationCase(
        id="custom_annotation_canonical_one_based",
        description="Canonical-column custom annotation normalizes in place under declared 1-based",
        actions=(
            upload_action(
                "annot",
                "a.csv",
                _CUSTOM_CANONICAL_ANNOT,
                "1-based (GFF/GTF/VCF)",
            ),
        ),
        provenance_roles=("annot",),
        expected_provenance={
            "annot": {"present": False, "value": None},
        },
        preview_step_label="upload_annot",
        expected_preview_first={"chr": "chr1", "start": 79, "end": 220},
    ),
)
