"""
File format parsers for genomic files

Supports:
- Standard formats: BED, GFF, GTF, VCF
- Custom formats: BioMart, UCSC Table Browser, CSV/TSV
- Auto-detection of file format
"""

import io
import pandas as pd
from pathlib import Path
from typing import Optional, Dict, List, Tuple
import re

from .schema import MalformedFileError


class FormatDetector:
    """Auto-detect file format based on extension and content"""
    
    @staticmethod
    def detect(filepath: str) -> str:
        """
        Detect file format
        
        Args:
            filepath: Path to file
            
        Returns:
            Detected format: 'bed', 'gff', 'gtf', 'vcf', 'custom'
        """
        path = Path(filepath)
        ext = path.suffix.lower().lstrip(".")
        
        # Check extension first
        if ext in ["bed"]:
            return "bed"
        elif ext in ["gff", "gff3"]:
            return "gff"
        elif ext in ["gtf"]:
            return "gtf"
        elif ext in ["vcf"]:
            return "vcf"
        
        # Check content for ambiguous extensions
        if ext in ["txt", "tsv", "csv", ""]:
            return FormatDetector._detect_from_content(filepath)
        
        return "custom"
    
    #: GFF3 ``key=value`` attribute pair.
    _GFF3_ATTRIBUTE = re.compile(r'(^|;)\s*[^=;\s]+=')
    #: GTF ``key "value";`` / ``key value;`` attribute pair.
    _GTF_ATTRIBUTE = re.compile(r'^\s*[\w.]+\s+("[^"]*"|[^\s;"]+)\s*;')
    
    @staticmethod
    def _looks_like_gff_record(fields: List[str], directive: bool = False) -> bool:
        """
        Structural test for one GFF/GTF annotation record.
        
        The feature type (column 3) is deliberately not consulted: valid
        GFF3/GTF files use many type names (mRNA, lnc_RNA, ...). Evidence
        required: exactly 9 columns, integer start/end (cols 4-5), score
        ``.`` or numeric (col 6), strand ``+ - . ?`` (col 7), frame
        ``0 1 2 .`` (col 8), and either attribute syntax in col 9 (GFF3
        ``k=v`` or GTF ``k "v";``, ``.`` for none) or a ``##gff-version``
        directive earlier in the file.
        """
        if len(fields) != 9:
            return False
        seqid, _source, ftype, start, end, score, strand, frame, attrs = fields
        if not seqid or not ftype.strip():
            return False
        if not (start.isdigit() and end.isdigit()):
            return False
        if score != '.':
            try:
                float(score)
            except ValueError:
                return False
        if strand not in ('+', '-', '.', '?') or frame not in ('0', '1', '2', '.'):
            return False
        if directive or attrs == '.':
            return True
        return bool(
            FormatDetector._GFF3_ATTRIBUTE.search(attrs)
            or FormatDetector._GTF_ATTRIBUTE.match(attrs)
        )
    
    @staticmethod
    def _detect_from_content(filepath: str) -> str:
        """Detect format from file content"""
        try:
            gff_directive = False
            with open(filepath, 'r') as f:
                # Read first non-comment line
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    if line.startswith('#'):
                        if line.lower().startswith('##gff-version'):
                            gff_directive = True
                        continue
                    
                    fields = line.split('\t')
                    
                    # BED: 3-12 columns, chr/start/end
                    if len(fields) >= 3:
                        if fields[1].isdigit() and fields[2].isdigit():
                            return "bed"
                    
                    # GFF/GTF: decided by record structure, not feature type
                    if FormatDetector._looks_like_gff_record(fields, gff_directive):
                        # Existing GFF3-vs-GTF policy: GTF-style gene_id
                        if 'gene_id' in fields[8]:
                            return "gtf"
                        return "gff"
                    
                    break
        except Exception:
            pass
        
        return "custom"


class BEDParser:
    """Parser for BED format files (BED3..BED12+)"""
    
    #: Optional BED column names after the required chrom/start/end.
    #: Deeper fields (7+) keep generic names.
    _OPTIONAL_COLUMNS = {4: 'name', 5: 'score', 6: 'strand'}
    
    @staticmethod
    def parse(filepath: str) -> pd.DataFrame:
        """
        Parse BED file (BED3, BED6, or BED12+)
        
        BED is 0-based half-open [start, end), so the source-level output
        is already in the canonical coordinate convention; normalization is
        a no-op for BED coordinates.
        
        Variable-width rows are supported: optional fields present on some
        rows are missing (NA) on rows that lack them. Structurally invalid
        rows (fewer than 3 fields, or non-integer coordinates) raise
        MalformedFileError with the offending physical line number —
        records are never silently dropped.
        
        Args:
            filepath: Path to BED file
            
        Returns:
            DataFrame with columns: chr, start, end, [name, score, strand, ...]
        """
        rows: List[Dict] = []
        max_cols = 3
        
        with open(filepath, 'r') as handle:
            for line_number, line in enumerate(handle, start=1):
                line = line.rstrip('\n')
                if not line.strip() or line.startswith('#'):
                    continue
                fields = line.split('\t')
                if len(fields) < 3:
                    raise MalformedFileError(
                        f'line {line_number}: expected at least 3 '
                        f'tab-separated fields, got {len(fields)}'
                    )
                try:
                    start = int(fields[1])
                    end = int(fields[2])
                except ValueError:
                    raise MalformedFileError(
                        f'line {line_number}: start/end must be integers, '
                        f'got {fields[1]!r}/{fields[2]!r}'
                    )
                row = {'chr': fields[0], 'start': start, 'end': end}
                for index, value in enumerate(fields[3:], start=4):
                    row[BEDParser._OPTIONAL_COLUMNS.get(index, f'col{index}')] = value
                max_cols = max(max_cols, len(fields))
                rows.append(row)
        
        if not rows:
            return pd.DataFrame(columns=['chr', 'start', 'end'])
        
        df = pd.DataFrame(rows)
        ordered = ['chr', 'start', 'end'] + [
            BEDParser._OPTIONAL_COLUMNS.get(index, f'col{index}')
            for index in range(4, max_cols + 1)
            if BEDParser._OPTIONAL_COLUMNS.get(index, f'col{index}') in df.columns
        ]
        return df[ordered]
    
    @staticmethod
    def validate(df: pd.DataFrame) -> Tuple[bool, Optional[str]]:
        """
        Validate BED format
        
        Returns:
            (is_valid, error_message)
        """
        required_cols = ['chr', 'start', 'end']
        
        for col in required_cols:
            if col not in df.columns:
                return False, f"Missing required column: {col}"
        
        # Check data types
        if not pd.api.types.is_numeric_dtype(df['start']):
            return False, "'start' column must be numeric"
        
        if not pd.api.types.is_numeric_dtype(df['end']):
            return False, "'end' column must be numeric"
        
        # Check start < end
        if (df['start'] >= df['end']).any():
            return False, "Some intervals have start >= end"
        
        return True, None


class GFFParser:
    """Parser for GFF/GTF format files"""
    
    @staticmethod
    def parse(
        filepath: str,
        feature_types: Optional[List[str]] = None,
    ) -> pd.DataFrame:
        """
        Parse GFF/GTF file
        
        GFF is 1-based inclusive [start, end]; conversion to the canonical
        0-based half-open model is applied later by normalization, not here.
        
        Args:
            filepath: Path to GFF/GTF file
            feature_types: List of feature types to extract (e.g., ['gene', 'exon'])
                          If None, extract all features
            
        Only the annotation section is parsed: a ``##FASTA`` directive ends
        it, and everything after that line (the embedded sequence) is
        ignored. Every annotation record must have exactly 9 tab-separated
        columns, otherwise MalformedFileError names the physical line.

        The GFF/GTF unknown-strand token ``?`` is treated like ``.``
        (missing strand); other strand tokens are validated at
        normalization.

        Returns:
            DataFrame with genomic features
        """
        annotation_lines: List[str] = []
        with open(filepath, 'r') as handle:
            for line_number, line in enumerate(handle, start=1):
                line = line.rstrip('\r\n')
                if line.strip() == '##FASTA':
                    break
                if not line.strip() or line.startswith('#'):
                    continue
                n_fields = len(line.split('\t'))
                if n_fields != 9:
                    raise MalformedFileError(
                        f'line {line_number}: expected 9 tab-separated '
                        f'GFF/GTF columns, got {n_fields}'
                    )
                annotation_lines.append(line)

        # Read GFF/GTF (9 standard columns)
        df = pd.read_csv(
            io.StringIO('\n'.join(annotation_lines)),
            sep='\t',
            header=None,
            comment='#',
            names=['chr', 'source', 'feature', 'start', 'end', 'score', 'strand', 'frame', 'attributes'],
            dtype={'chr': str},
        )
        df['strand'] = df['strand'].replace('?', '.')
        # A present-but-empty attributes field means "no attributes".
        df['attributes'] = df['attributes'].fillna('')
        if feature_types:
            df = df[df['feature'].isin(feature_types)]
        df = GFFParser._parse_attributes(df)
        return df
    
    @staticmethod
    def _parse_attributes(df: pd.DataFrame) -> pd.DataFrame:
        """Parse the attributes column into separate columns"""
        df = df.copy()
        
        # Extract common attributes (including GFF3 Name and ID)
        common_attrs = ['ID', 'Name', 'gene_id', 'gene_name', 'transcript_id', 'gene_type', 'gene_biotype', 'Parent']
        
        for attr in common_attrs:
            df[attr] = df['attributes'].apply(
                lambda x: GFFParser._extract_attribute(x, attr)
            )
        
        return df
    
    @staticmethod
    def _extract_attribute(attr_string: str, attr_name: str) -> Optional[str]:
        """
        Extract a specific attribute from the attributes string.

        A key matches only when it is the complete key: preceded by the
        start of the string or by ``;`` (optional whitespace after ``;``
        is tolerated). The GTF syntax is tried first, then the GFF3
        syntax, both with the key escaped literally. The first occurrence
        of a duplicate key wins; empty values yield ``None``; values are
        returned raw (no percent-decoding, no splitting, trailing spaces
        kept).

        GTF format: gene_id "ENSG00000123"; gene_name "TP53";
        GFF3 format: ID=gene:ENSG00000123;Name=TP53
        """
        key = re.escape(attr_name)

        # Try GTF format first
        pattern = rf'(?:^|;)\s*{key}\s+"([^"]+)"'
        match = re.search(pattern, attr_string)
        if match:
            return match.group(1)

        # Try GFF3 format
        pattern = rf'(?:^|;)\s*{key}=([^;]+)'
        match = re.search(pattern, attr_string)
        if match:
            return match.group(1)

        return None


class VCFParser:
    """Parser for VCF format files"""
    
    _COLUMNS = ['chr', 'start', 'end', 'id', 'ref', 'alt', 'qual', 'filter']
    
    @staticmethod
    def _variant_span(ref, end_info, pos: int) -> int:
        """
        Number of bases occupied by a variant at 1-based ``pos``.
        
        Per the VCF specification the reference interval occupied by a
        variant is ``[POS, POS + max(1, len(REF)) - 1]``; when ``INFO/END``
        is present the occupied interval is ``[POS, END]`` (both ends
        1-based inclusive).
        """
        if end_info is not None:
            span = int(end_info) - pos + 1
            if span < 1:
                raise MalformedFileError(
                    f'VCF variant at POS {pos}: INFO/END {end_info} precedes POS'
                )
            return span
        ref_len = len(ref) if isinstance(ref, str) else 0
        return max(1, ref_len)
    
    @staticmethod
    def _info_end(info_field, line_number: Optional[int] = None) -> Optional[int]:
        """
        Extract INFO/END from a raw INFO field under the strict VCF contract.

        INFO is split on ``;`` and a subfield is END only when its key is
        exactly ``END``. With no END key (including INFO ``.``) the result
        is ``None``. Exactly one END whose value fully matches ASCII digits
        ``[0-9]+`` returns ``int(value)`` (no sign, decimal, suffix, comma
        or whitespace); ``END=.`` (VCF MISSING) is treated as absent and
        also returns ``None``. Any other explicitly provided END — for
        example ``END=200garbage``, ``END=200.5``, ``END=bad``, ``END=``,
        a bare ``END`` flag, ``END=-5``, ``END=+200``, ``END=200,300``,
        ``END= 200``, or duplicate END keys (VCF forbids duplicate INFO
        keys) — raises ``MalformedFileError`` naming the physical line
        (when ``line_number`` is given) and the raw offending value.
        """
        info = info_field or ''
        end_fields = []
        for subfield in info.split(';'):
            if not subfield:
                continue
            key, has_equals, value = subfield.partition('=')
            if key == 'END':
                end_fields.append((subfield, bool(has_equals), value))

        if not end_fields:
            return None

        prefix = f'line {line_number}: ' if line_number is not None else ''
        if len(end_fields) > 1:
            raise MalformedFileError(
                f'{prefix}duplicate INFO/END key in INFO field {info!r}'
            )

        subfield, has_equals, value = end_fields[0]
        if has_equals and value == '.':
            return None
        if has_equals and re.fullmatch(r'[0-9]+', value):
            return int(value)

        raise MalformedFileError(
            f'{prefix}malformed INFO/END field {subfield!r}'
        )
    
    @staticmethod
    def _missing(value: str):
        """Map the VCF MISSING value ``.`` to canonical missing; keep everything else verbatim."""
        return pd.NA if value == '.' else value
    
    @classmethod
    def parse(cls, filepath: str) -> pd.DataFrame:
        """
        Parse VCF file into a source-level 1-based inclusive table.
        
        Each variant becomes the interval occupied by its reference
        sequence (see ``_variant_span``): ``start = POS`` and
        ``end = POS + span - 1``, both 1-based inclusive. Normalization
        later converts that span to the canonical 0-based half-open
        model. Task 2 limitation: the span is derived from INFO/END or
        REF length only; broader structural-variant interpretation is not
        performed.
        
        Parsing is explicit and line-based: the VCF specification fixes
        the first eight tab-separated fields (CHROM POS ID REF ALT QUAL
        FILTER INFO) and tabs inside INFO values are escaped, so plain
        text parsing is complete for the fields this app needs. This
        avoids version-dependent behavior of external VCF libraries
        (e.g. pysam builds that do not expose INFO/END through their
        record API). Structurally invalid lines raise
        MalformedFileError with the offending physical line number —
        records are never silently dropped.
        
        Source metadata is preserved (Task 2 metadata-preservation
        contract):
        
        - the raw INFO field is kept as the ``info`` metadata column
          (``.`` -> canonical missing); INFO/END is also extracted from
          it for the span calculation. Only a subfield whose key is
          exactly ``END`` counts; a lone END value must fully match ASCII
          digits (``END=.`` is treated as absent), while any malformed or
          duplicate INFO/END fails explicitly with ``MalformedFileError``
          naming the physical line and the raw offending value;
        - when the ``#CHROM`` header declares a FORMAT column and sample
          columns, ``format`` and one column per sample (named from the
          header, in source order) are preserved with VCF ``.`` mapped
          to canonical missing; the parser does not expand INFO keys or
          decode FORMAT sub-fields; the biological meaning of sample
          values is left untouched;
        - FILTER is preserved verbatim: ``PASS`` stays ``PASS``, a
          semicolon-separated failed-filter list stays as-is, and ``.``
          (filters not applied) is canonical missing — it is NOT
          converted to ``PASS``;
        - the original ``##`` metadata lines (before the ``#CHROM``
          line) are retained verbatim, in source order, in
          ``df.attrs['vcf_header_lines']``. They are provenance /
          serialization metadata for the VCF export — never interval
          columns: the DataFrame schema is unchanged and a VCF without
          ``##`` lines yields an empty list.
        
        Sample names are used verbatim as column names except when one
        collides with a parser/core column name (for example a sample
        literally called ``start``): such a column is renamed
        deterministically to ``sample_<name>``. Duplicate sample IDs are
        rejected (sample columns are identified by name in the canonical
        table), as are names
        using the reserved ``coord_``/``annot_`` prefixes. Data records
        must carry exactly the fields declared by the header (8 fixed +
        FORMAT + n samples when FORMAT/samples are present); records
        with more or fewer fields fail explicitly.
        
        Args:
            filepath: Path to VCF file
            
        Returns:
            DataFrame with columns: chr, start, end, id, ref, alt, qual,
            filter, info, [format, <sample columns in header order>]
        """
        rows: List[Dict] = []
        samples: Optional[List[str]] = None  # None: no #CHROM line seen yet
        header_expected_fields: Optional[int] = None
        header_lines: List[str] = []  # original ## metadata, source order
        
        with open(filepath, 'r') as handle:
            for line_number, line in enumerate(handle, start=1):
                line = line.rstrip('\n')
                if not line.strip():
                    continue
                if line.startswith('#'):
                    if line.startswith('#CHROM'):
                        header_fields = line.split('\t')
                        if len(header_fields) < 8:
                            raise MalformedFileError(
                                f'#CHROM header line must have at least 8 '
                                f'tab-separated fields, got {len(header_fields)}'
                            )
                        names = header_fields[9:]
                        # FORMAT is optional per the VCF specification: it
                        # is present exactly when sample columns follow it.
                        # A 9-field header (FORMAT but no samples) is
                        # inconsistent and rejected.
                        if len(header_fields) == 9:
                            raise MalformedFileError(
                                f'#CHROM header declares a FORMAT column '
                                f'but no sample columns'
                            )
                        has_format = len(names) > 0
                        if len(set(names)) != len(names):
                            dupes = sorted({n for n in names if names.count(n) > 1})
                            raise MalformedFileError(
                                f'line {line_number}: duplicate sample ID(s) '
                                f'{dupes} are rejected because sample columns '
                                f'are identified by name'
                            )
                        mapped: List[str] = []
                        used = set(cls._COLUMNS) | {'info', 'format', 'strand'}
                        for n in names:
                            if n.startswith(('coord_', 'annot_')):
                                raise MalformedFileError(
                                    f'line {line_number}: sample name {n!r} uses '
                                    f'the reserved coord_/annot_ result prefixes'
                                )
                            # Deterministic rename on collision with a
                            # parser/core column name (e.g. a sample
                            # literally called "start").
                            column = n if n not in used else f'sample_{n}'
                            if column in used:
                                raise MalformedFileError(
                                    f'line {line_number}: sample name {n!r} '
                                    f'renames to {column!r}, which is already '
                                    f'in use'
                                )
                            used.add(column)
                            mapped.append(column)
                        samples = mapped
                        header_expected_fields = (
                            8 + (1 if has_format else 0) + len(names)
                        )
                    elif line.startswith('##') and samples is None:
                        # Original ## metadata before #CHROM: retained
                        # verbatim (serialization provenance for the VCF
                        # export; see the docstring). Lines after #CHROM
                        # are not VCF metadata and are skipped as before.
                        header_lines.append(line)
                    continue
                
                fields = line.split('\t')
                if len(fields) < 8:
                    raise MalformedFileError(
                        f'line {line_number}: expected at least 8 tab-separated '
                        f'fields (CHROM POS ID REF ALT QUAL FILTER INFO), '
                        f'got {len(fields)}'
                    )
                if samples is not None:
                    expected = header_expected_fields
                    if len(fields) != expected:
                        raise MalformedFileError(
                            f'line {line_number}: expected {expected} tab-separated '
                            f'fields (8 fixed + FORMAT + {len(samples)} sample '
                            f'column(s) per the #CHROM header), got {len(fields)}'
                        )
                elif len(fields) > 8:
                    raise MalformedFileError(
                        f'line {line_number}: record carries {len(fields) - 8} '
                        f'FORMAT/sample field(s) but the file has no #CHROM '
                        f'header line declaring them'
                    )
                
                chrom, pos_s, vid, ref, alt, qual, filt, info = fields[:8]
                try:
                    pos = int(pos_s)
                except ValueError:
                    raise MalformedFileError(
                        f'line {line_number}: POS must be an integer, got {pos_s!r}'
                    )
                try:
                    qual_value = pd.NA if qual == '.' else float(qual)
                except ValueError:
                    raise MalformedFileError(
                        f'line {line_number}: QUAL must be a number or ".", '
                        f'got {qual!r}'
                    )
                span = cls._variant_span(
                    ref, cls._info_end(info, line_number), pos
                )
                row = {
                    'chr': chrom,
                    'start': pos,
                    'end': pos + span - 1,
                    'id': cls._missing(vid),
                    'ref': ref,
                    'alt': alt,
                    'qual': qual_value,
                    # FILTER semantics (VCF spec 1.6.1/7): PASS, a
                    # semicolon-separated failed-filter list, or MISSING
                    # (filters not applied) — never silently converted.
                    'filter': cls._missing(filt),
                    'info': cls._missing(info),
                }
                if samples is not None and len(samples) > 0:
                    row['format'] = cls._missing(fields[8])
                    for i, name in enumerate(samples):
                        row[name] = cls._missing(fields[9 + i])
                rows.append(row)
        
        columns = list(cls._COLUMNS) + ['info']
        if samples is not None and len(samples) > 0:
            columns = columns + ['format'] + list(samples)
        if rows:
            df = pd.DataFrame(rows, columns=columns)
        else:
            df = pd.DataFrame(columns=columns)
        df.attrs['vcf_header_lines'] = header_lines
        return df


class CustomParser:
    """Parser for custom CSV/TSV files (BioMart, UCSC, etc.)"""
    
    # Known column name patterns
    CHR_PATTERNS = [
        'chr', 'chrom', 'chromosome', 'seqname', 'sequence',
        'chromosome/scaffold name', 'chromosome name'
    ]
    
    START_PATTERNS = [
        'start', 'begin', 'pos', 'position', 'txstart', 'chromstart',
        'gene start', 'transcript start'
    ]
    
    END_PATTERNS = [
        'end', 'stop', 'txend', 'chromend',
        'gene end', 'transcript end'
    ]
    
    @staticmethod
    def parse(
        filepath: str,
        delimiter: Optional[str] = None,
        has_header: bool = True,
        **kwargs
    ) -> pd.DataFrame:
        """
        Parse custom CSV/TSV file
        
        Args:
            filepath: Path to file
            delimiter: Field delimiter (auto-detected if None)
            has_header: Whether file has header row
            
        Returns:
            DataFrame
        """
        # Auto-detect delimiter
        if delimiter is None:
            delimiter = CustomParser._detect_delimiter(filepath)
        
        # Read every column as text: chromosome identifiers and other
        # metadata are lexical, never numeric (an all-numeric chr column
        # must keep "1" and "01" distinct). Numeric conversion of the
        # coordinate columns happens exactly once, in
        # normalize_intervals, at the canonical boundary.
        kwargs.setdefault("dtype", str)
        
        # A single leading '#' tabular header line (UCSC-style) names the
        # columns; it must not be consumed as a comment.
        hash_header = (
            CustomParser._find_hash_header(filepath, delimiter)
            if has_header else None
        )
        if hash_header is not None:
            header_line, names = hash_header
            return pd.read_csv(
                filepath,
                sep=delimiter,
                header=None,
                names=names,
                skiprows=header_line + 1,
                comment='#',
                **kwargs
            )
        
        # Read file
        df = pd.read_csv(
            filepath,
            sep=delimiter,
            header=0 if has_header else None,
            comment='#',
            **kwargs
        )
        
        return df
    
    #: Header-like token: starts with a letter/underscore, not a number.
    _HEADER_TOKEN = re.compile(r'^[A-Za-z_][^\t]*$')
    
    @staticmethod
    def _find_hash_header(
        filepath: str, delimiter: str
    ) -> Optional[Tuple[int, List[str]]]:
        """
        Recognize a ``#``-prefixed column-header line.
        
        Rule (tab- or comma-delimited files only; whitespace-delimited
        files are never reinterpreted, since prose cannot be told from a
        header there). Let P be the last non-blank line of the leading
        ``#`` block and F the first non-comment line. P is the header iff
        all of:
        
        - P starts with exactly one ``#`` (``##`` lines are comments);
        - P splits into the same number (>= 2) of fields as F;
        - every P field is header-like (non-empty, begins with a letter or
          underscore after removing the marker);
        - F is a data row, i.e. at least one F field is numeric (a text-only
          F is itself a header, and P stays a comment).
        
        If P matches F's width but is not header-like while F is a data
        row, the line is ambiguous and MalformedFileError is raised rather
        than guessing (a data record could otherwise be silently dropped).
        Otherwise None is returned and ``#`` lines remain comments.
        
        Returns:
            (zero-based index of the header line, column names) or None.
        """
        if delimiter not in ('\t', ','):
            return None
        import csv
        
        def split(text: str) -> List[str]:
            if delimiter == '\t':
                return text.split('\t')
            return next(csv.reader([text]), [])
        
        prev_hash: Optional[Tuple[int, str]] = None
        first_data: Optional[str] = None
        with open(filepath, 'r') as handle:
            for index, raw in enumerate(handle):
                line = raw.rstrip('\r\n')
                if not line.strip():
                    continue
                if line.startswith('#'):
                    prev_hash = (index, line)
                    continue
                first_data = line
                break
        if prev_hash is None or first_data is None:
            return None
        
        index, header_text = prev_hash
        data_fields = split(first_data)
        if len(data_fields) < 2 or header_text.startswith('##'):
            return None
        
        def is_number(token: str) -> bool:
            try:
                float(token)
            except ValueError:
                return False
            return True
        
        if not any(is_number(t.strip()) for t in data_fields):
            return None  # F is itself a text header; P is a comment
        
        header_fields = split(header_text[1:].lstrip())
        if len(header_fields) != len(data_fields):
            return None
        names = [t.strip() for t in header_fields]
        if not all(CustomParser._HEADER_TOKEN.match(t) for t in names):
            raise MalformedFileError(
                f'line {index + 1}: ambiguous "#" line directly before the '
                f'data: it has {len(names)} fields like the data rows but is '
                f'not a plausible column header. Remove it or turn it into '
                f'a plain header line.'
            )
        # Mangle duplicate names the way pandas does for header=0.
        seen: Dict[str, int] = {}
        unique: List[str] = []
        for name in names:
            if name in seen:
                seen[name] += 1
                unique.append(f'{name}.{seen[name]}')
            else:
                seen[name] = 0
                unique.append(name)
        return index, unique
    
    @staticmethod
    def _detect_delimiter(filepath: str) -> str:
        """Detect delimiter (tab, comma, space)"""
        with open(filepath, 'r') as f:
            # Skip comment lines
            for line in f:
                if line.strip() and not line.startswith('#'):
                    first_line = line
                    break
        
        # Count delimiters
        tab_count = first_line.count('\t')
        comma_count = first_line.count(',')
        
        if tab_count > comma_count:
            return '\t'
        elif comma_count > 0:
            return ','
        else:
            return r'\s+'  # Whitespace
    
    @staticmethod
    def suggest_columns(df: pd.DataFrame) -> Dict[str, Optional[str]]:
        """
        Suggest which columns correspond to chr, start, end
        
        Args:
            df: DataFrame
            
        Returns:
            Dict with suggested column names: {'chr': 'col1', 'start': 'col2', 'end': 'col3'}
        """
        columns_lower = {col: col.lower() for col in df.columns}
        
        suggestions = {
            'chr': None,
            'start': None,
            'end': None
        }
        
        # Find chromosome column
        for col, col_lower in columns_lower.items():
            for pattern in CustomParser.CHR_PATTERNS:
                if pattern in col_lower:
                    suggestions['chr'] = col
                    break
            if suggestions['chr']:
                break
        
        # Find start column
        for col, col_lower in columns_lower.items():
            for pattern in CustomParser.START_PATTERNS:
                if pattern in col_lower:
                    suggestions['start'] = col
                    break
            if suggestions['start']:
                break
        
        # Find end column
        for col, col_lower in columns_lower.items():
            for pattern in CustomParser.END_PATTERNS:
                if pattern in col_lower:
                    suggestions['end'] = col
                    break
            if suggestions['end']:
                break
        
        return suggestions
    
    @staticmethod
    def map_columns(
        df: pd.DataFrame,
        chr_col: str,
        start_col: str,
        end_col: Optional[str] = None,
        additional_cols: Optional[List[str]] = None
    ) -> pd.DataFrame:
        """
        Map custom columns to standard format
        
        Args:
            df: Input DataFrame
            chr_col: Chromosome column name
            start_col: Start column name
            end_col: End column name (optional for SNPs)
            additional_cols: Additional columns to keep
            
        Returns:
            DataFrame with standardized columns
        """
        # Create column mapping
        rename_map = {
            chr_col: 'chr',
            start_col: 'start'
        }
        
        if end_col:
            rename_map[end_col] = 'end'
        
        # Collision safety: mapping the same source column to two
        # canonical roles, or leaving an unmapped column that is
        # literally named like a canonical column, would silently
        # overwrite data — fail with a clear mapping error instead.
        mapped_sources = [chr_col, start_col] + ([end_col] if end_col else [])
        if len(set(mapped_sources)) != len(mapped_sources):
            raise ValueError(
                "The same column cannot be mapped to multiple canonical "
                "roles (chr/start/end); pick a different column."
            )
        for extra in additional_cols or []:
            if extra in rename_map.values():
                raise ValueError(
                    f"Unmapped column {extra!r} collides with a canonical "
                    "column name (chr/start/end); rename it or map it "
                    "explicitly instead of leaving it unmapped."
                )
        
        # Select columns
        cols_to_keep = [chr_col, start_col]
        if end_col:
            cols_to_keep.append(end_col)
        if additional_cols:
            cols_to_keep.extend(additional_cols)
        
        df = df[cols_to_keep].copy()
        df.rename(columns=rename_map, inplace=True)
        
        return df
