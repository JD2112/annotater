"""Regression tests for the scientific correctness patch (issue #113).

F1 — GFF/GTF attribute extraction must match complete keys, not substrings.
F2 — malformed or duplicate VCF ``INFO/END`` must fail explicitly; a lone
     valid integer END is used, ``END=.`` is absent, and non-END keys are
     ignored.

All expected values are hand-written from the literal fixtures below; no
expectation is derived from production parsing helpers.
"""

from __future__ import annotations

import contextlib
import csv
import io
from pathlib import Path

import pandas as pd
import pytest

from streamlit_app import cli
from streamlit_app.core import GFFParser, VCFParser
from streamlit_app.core.normalization import parse_and_normalize
from streamlit_app.core.schema import MalformedFileError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _run_cli(argv):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = cli.main(list(argv))
    return code, stdout.getvalue(), stderr.getvalue()


def _tsv_rows(path: Path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def _write_text(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# F1 — exact GFF/GTF attribute keys
# ---------------------------------------------------------------------------


class TestExactAttributeExtraction:
    @pytest.mark.parametrize(
        "attr_string,key,expected",
        [
            # GFF3: a suffix key before the real key must not win.
            ("previous_gene_id=OLD1;gene_id=NEW1", "gene_id", "NEW1"),
            ("protein_ID=p;ID=g", "ID", "g"),
            ("xName=bad;Name=b", "Name", "b"),
            ("prev_gene_name=OLD;gene_name=GN1", "gene_name", "GN1"),
            ("prev_transcript_id=OLD;transcript_id=TX1", "transcript_id", "TX1"),
            ("prev_gene_type=OLD;gene_type=lncRNA", "gene_type", "lncRNA"),
            (
                "prev_gene_biotype=OLD;gene_biotype=protein_coding",
                "gene_biotype",
                "protein_coding",
            ),
            ("prev_Parent=OLD;Parent=P1", "Parent", "P1"),
            # A suffix-only match must not be reported for a key that is absent.
            ("previous_gene_id=OLD1", "gene_id", None),
            ("protein_ID=p", "ID", None),
            ("GeneID=x;gene_id=y", "gene_id", "y"),
            ("gene_ID=x;gene_id=y", "gene_id", "y"),
            # Optional whitespace after ';' is tolerated.
            ("ID=a; Name=b", "Name", "b"),
            ("ID=a;  Name=b", "Name", "b"),
            # GTF: same key-boundary rule.
            (
                'previous_gene_id "OLD1"; gene_id "NEW1";',
                "gene_id",
                "NEW1",
            ),
            ('protein_ID "p"; ID "g";', "ID", "g"),
            ('xName "bad"; Name "Name1";', "Name", "Name1"),
            ('previous_gene_id "OLD1"', "gene_id", None),
            # A quoted key string inside another key's value is not the key.
            ('Note=gene_id "X";ID=y', "gene_id", None),
            ('Note=gene_id "X";ID=y', "ID", "y"),
            # Duplicate keys: the first occurrence wins.
            ("gene_id=FIRST;gene_id=SECOND", "gene_id", "FIRST"),
            (
                'gene_id "FIRST"; gene_id "SECOND";',
                "gene_id",
                "FIRST",
            ),
            # Empty values are absent.
            ('gene_id "";', "gene_id", None),
            ("Name=;", "Name", None),
            ("ID=x;Name=;Parent=P1", "Name", None),
            # Values are returned raw: no decoding, no splitting, spaces kept.
            ("Note=x;gene_id=a%20b,c ;", "gene_id", "a%20b,c "),
            ('gene_id "a,b %20";', "gene_id", "a,b %20"),
            ('gene_id "X ";', "gene_id", "X "),
            ("Name=a=b;ID=y", "Name", "a=b"),
            ('gene_id "a;b";', "gene_id", "a;b"),
            # Maintainer-approved change: malformed GTF without ';' between
            # pairs yields None for the second key.
            (
                'gene_id "G1" transcript_id "T1"',
                "gene_id",
                "G1",
            ),
            (
                'gene_id "G1" transcript_id "T1"',
                "transcript_id",
                None,
            ),
        ],
    )
    def test_extract_attribute_is_key_exact(self, attr_string, key, expected):
        assert GFFParser._extract_attribute(attr_string, key) == expected

    def test_all_extracted_keys_are_key_exact_for_gff3(self, tmp_path):
        attrs = (
            "previous_ID=bad;ID=ANN1;"
            "xName=bad;Name=Name1;"
            "previous_gene_id=OLD1;gene_id=NEW1;"
            "previous_gene_name=OLD;gene_name=GN1;"
            "previous_transcript_id=OLD;transcript_id=TX1;"
            "previous_gene_type=OLD;gene_type=lncRNA;"
            "previous_gene_biotype=OLD;gene_biotype=protein_coding;"
            "previous_Parent=OLD;Parent=P1"
        )
        path = _write_text(
            tmp_path,
            "annot.gff3",
            "##gff-version 3\n"
            f"chr1\tsrc\tgene\t1\t100\t.\t+\t.\t{attrs}\n",
        )
        df = GFFParser.parse(str(path))
        row = df.iloc[0]
        assert row["ID"] == "ANN1"
        assert row["Name"] == "Name1"
        assert row["gene_id"] == "NEW1"
        assert row["gene_name"] == "GN1"
        assert row["transcript_id"] == "TX1"
        assert row["gene_type"] == "lncRNA"
        assert row["gene_biotype"] == "protein_coding"
        assert row["Parent"] == "P1"
        assert row["attributes"] == attrs

    def test_all_extracted_keys_are_key_exact_for_gtf(self, tmp_path):
        attrs = (
            'previous_gene_id "OLD1"; gene_id "NEW1"; '
            'protein_ID "bad"; ID "ANN2"; '
            'xName "bad"; Name "Name2"; '
            'previous_gene_name "OLD"; gene_name "GN2"; '
            'previous_transcript_id "OLD"; transcript_id "TX2"; '
            'previous_gene_type "OLD"; gene_type "lncRNA"; '
            'previous_gene_biotype "OLD"; gene_biotype "protein_coding"; '
            'previous_Parent "OLD"; Parent "P2";'
        )
        path = _write_text(
            tmp_path,
            "annot.gtf",
            f'chr1\tsrc\tgene\t1\t100\t.\t+\t.\t{attrs}\n',
        )
        df = GFFParser.parse(str(path))
        row = df.iloc[0]
        assert row["ID"] == "ANN2"
        assert row["Name"] == "Name2"
        assert row["gene_id"] == "NEW1"
        assert row["gene_name"] == "GN2"
        assert row["transcript_id"] == "TX2"
        assert row["gene_type"] == "lncRNA"
        assert row["gene_biotype"] == "protein_coding"
        assert row["Parent"] == "P2"
        assert row["attributes"] == attrs

    def test_malformed_gtf_without_separator_yields_none_for_second_key(
        self, tmp_path
    ):
        attrs = 'gene_id "G1" transcript_id "T1"'
        path = _write_text(
            tmp_path,
            "annot.gtf",
            f"chr1\tsrc\tgene\t1\t100\t.\t+\t.\t{attrs}\n",
        )
        df = GFFParser.parse(str(path))
        row = df.iloc[0]
        assert row["gene_id"] == "G1"
        assert pd.isna(row["transcript_id"])

    def test_hash_comment_truncation_is_unchanged(self, tmp_path):
        path = _write_text(
            tmp_path,
            "annot.gff3",
            "##gff-version 3\n"
            "chr1\tsrc\tgene\t1\t100\t.\t+\t.\tNote=C#2;Name=X\n",
        )
        df = GFFParser.parse(str(path))
        row = df.iloc[0]
        assert row["attributes"] == "Note=C"
        assert pd.isna(row["Name"])


# ---------------------------------------------------------------------------
# F2 — strict VCF INFO/END
# ---------------------------------------------------------------------------

VCF_HEADER = (
    "##fileformat=VCFv4.2\n"
    "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
)


class TestVCFInfoEndHelper:
    @pytest.mark.parametrize(
        "info,expected",
        [
            (None, None),
            ("", None),
            (".", None),
            ("DP=5", None),
            ("END=303", 303),
            ("DP=5;END=303;SV=DEL", 303),
            ("END=303;DP=5", 303),
            ("END=0200", 200),
            # Exact key only: these are not END.
            ("XEND=5", None),
            ("ENDX=5", None),
            ("end=5", None),
            ("NOTE=a END=3", None),
            ("NOTE=END=3", None),
            ("SVLEN=100", None),
            # VCF MISSING value means absent.
            ("END=.", None),
            ("DP=5;END=.;AF=0.3", None),
        ],
    )
    def test_info_end(self, info, expected):
        assert VCFParser._info_end(info) == expected

    @pytest.mark.parametrize(
        "info,offending",
        [
            ("END=200garbage", "END=200garbage"),
            ("END=200.5", "END=200.5"),
            ("END=bad", "END=bad"),
            ("END=", "END="),
            ("END", "END"),
            ("END=-5", "END=-5"),
            ("END=+200", "END=+200"),
            ("END=200,300", "END=200,300"),
            ("END= 200", "END= 200"),
            ("END=200 ", "END=200 "),
            ("DP=5;END=bad;X=1", "END=bad"),
            ("END=200;END=300", "END=200;END=300"),
            ("END=.;END=5", "END=.;END=5"),
        ],
    )
    def test_malformed_or_duplicate_info_end_raises(self, info, offending):
        with pytest.raises(MalformedFileError) as excinfo:
            VCFParser._info_end(info)
        assert offending in str(excinfo.value)


class TestVCFInfoEndParsing:
    @staticmethod
    def _lines(records):
        return VCF_HEADER + "".join(record + "\n" for record in records)

    @pytest.mark.parametrize(
        "info,offending",
        [
            ("END=200garbage", "END=200garbage"),
            ("END=200.5", "END=200.5"),
            ("END=bad", "END=bad"),
            ("END=", "END="),
            ("END", "END"),
            ("END=-5", "END=-5"),
            ("END=+200", "END=+200"),
            ("END=200,300", "END=200,300"),
            ("END= 200", "END= 200"),
            ("DP=5;END=bad;X=1", "END=bad"),
            ("END=200;END=300", "END=200;END=300"),
        ],
    )
    def test_malformed_end_names_physical_line_and_value(
        self, tmp_path, info, offending
    ):
        # Header = lines 1-2, blank line = line 3, valid row = line 4,
        # malformed row = physical line 5 (not data-row 2).
        text = (
            VCF_HEADER
            + "\n"
            + "chr1\t100\tv1\tA\tG\t.\tPASS\tDP=5\n"
            + f"chr1\t200\tv2\tA\tG\t.\tPASS\t{info}\n"
        )
        path = _write_text(tmp_path, "bad.vcf", text)
        with pytest.raises(MalformedFileError) as excinfo:
            VCFParser.parse(str(path))
        message = str(excinfo.value)
        assert "line 5" in message
        assert offending in message

    def test_malformed_end_fails_at_parse_and_normalize_boundary(self, tmp_path):
        text = (
            VCF_HEADER
            + "chr1\t100\tv1\tA\tG\t.\tPASS\t.\n"
            + "chr1\t200\tv2\tA\tG\t.\tPASS\tEND=200.5\n"
        )
        path = _write_text(tmp_path, "bad.vcf", text)
        with pytest.raises(MalformedFileError) as excinfo:
            parse_and_normalize(str(path), fmt="vcf")
        message = str(excinfo.value)
        assert "line 4" in message
        assert "END=200.5" in message

    def test_valid_integer_end_span_and_raw_info_preserved(self, tmp_path):
        text = self._lines(
            ["chr2\t300\tsv1\tA\tT\t.\tPASS\tDP=5;END=303;SV=DEL"]
        )
        path = _write_text(tmp_path, "a.vcf", text)
        out = parse_and_normalize(str(path), fmt="vcf")
        assert out["start"].tolist() == [299]
        assert out["end"].tolist() == [303]
        # Raw INFO survives verbatim as metadata.
        assert out["info"].iloc[0] == "DP=5;END=303;SV=DEL"

    def test_integer_end_beats_ref_length(self, tmp_path):
        text = self._lines(["chr1\t100\tv1\tACGT\tA\t.\tPASS\tEND=110"])
        path = _write_text(tmp_path, "a.vcf", text)
        out = parse_and_normalize(str(path), fmt="vcf")
        # POS 100, END 110 -> 1-based [100, 110] -> 0-based [99, 110)
        assert out["start"].tolist() == [99]
        assert out["end"].tolist() == [110]
        assert out["info"].iloc[0] == "END=110"

    def test_end_dot_is_absent_and_uses_ref_span(self, tmp_path):
        text = self._lines(
            [
                "chr1\t200\tv1\tACGT\tA\t.\tPASS\tEND=.",
                "chr1\t200\tv2\tACGT\tA\t.\tPASS\t.",
                "chr1\t300\tv3\tA\tG\t.\tPASS\tEND=.",
            ]
        )
        path = _write_text(tmp_path, "a.vcf", text)
        out = parse_and_normalize(str(path), fmt="vcf")
        # "[199, 203)" twice from REF length 4, then "[299, 300)" from len 1.
        assert out["start"].tolist() == [199, 199, 299]
        assert out["end"].tolist() == [203, 203, 300]
        # Raw INFO is preserved verbatim; a whole-field "." is canonical
        # missing (existing VCF metadata contract).
        assert out["info"].iloc[0] == "END=."
        assert pd.isna(out["info"].iloc[1])
        assert out["info"].iloc[2] == "END=."

    @pytest.mark.parametrize(
        "info",
        ["XEND=5", "ENDX=5", "end=5", "NOTE=a END=3", "SVLEN=100"],
    )
    def test_non_end_keys_use_ref_span_and_preserve_info(self, tmp_path, info):
        text = self._lines([f"chr1\t100\tv1\tACGT\tA\t.\tPASS\t{info}"])
        path = _write_text(tmp_path, "a.vcf", text)
        out = parse_and_normalize(str(path), fmt="vcf")
        assert out["start"].tolist() == [99]
        assert out["end"].tolist() == [103]
        assert out["info"].iloc[0] == info

    def test_multiallelic_record_and_other_info_subfields_unchanged(
        self, tmp_path
    ):
        text = self._lines(
            ["chr1\t300\tv1\tA\tG,T\t50\tPASS\tDP=5;AF=0.3;END=303"]
        )
        path = _write_text(tmp_path, "a.vcf", text)
        out = parse_and_normalize(str(path), fmt="vcf")
        assert out["start"].tolist() == [299]
        assert out["end"].tolist() == [303]
        assert out["alt"].iloc[0] == "G,T"
        assert out["info"].iloc[0] == "DP=5;AF=0.3;END=303"

    def test_svlen_is_not_consulted(self, tmp_path):
        text = self._lines(["chr1\t500\tv1\tA\t<DEL>\t.\tPASS\tSVLEN=100;DP=5"])
        path = _write_text(tmp_path, "a.vcf", text)
        out = parse_and_normalize(str(path), fmt="vcf")
        # REF "A" is one base; SVLEN is ignored.
        assert out["start"].tolist() == [499]
        assert out["end"].tolist() == [500]
        assert out["info"].iloc[0] == "SVLEN=100;DP=5"

    def test_end_zero_still_fails_end_before_pos(self, tmp_path):
        text = self._lines(["chr1\t100\tv1\tA\tG\t.\tPASS\tEND=0"])
        path = _write_text(tmp_path, "a.vcf", text)
        with pytest.raises(MalformedFileError):
            parse_and_normalize(str(path), fmt="vcf")


# ---------------------------------------------------------------------------
# Integration: parse -> normalize -> annotate -> export (both engines)
# ---------------------------------------------------------------------------

GFF3_COLLIDING_ATTRS = (
    "previous_ID=bad;ID=ANN1;"
    "xName=bad;Name=Name1;"
    "previous_gene_id=OLD1;gene_id=NEW1;"
    "previous_gene_name=OLD;gene_name=GN1;"
    "previous_transcript_id=OLD;transcript_id=TX1;"
    "previous_gene_type=OLD;gene_type=lncRNA;"
    "previous_gene_biotype=OLD;gene_biotype=protein_coding;"
    "previous_Parent=OLD;Parent=P1"
)

GTF_COLLIDING_ATTRS = (
    'previous_gene_id "OLD1"; gene_id "NEW1"; '
    'protein_ID "bad"; ID "ANN2"; '
    'xName "bad"; Name "Name2"; '
    'previous_gene_name "OLD"; gene_name "GN2"; '
    'previous_transcript_id "OLD"; transcript_id "TX2"; '
    'previous_gene_type "OLD"; gene_type "lncRNA"; '
    'previous_gene_biotype "OLD"; gene_biotype "protein_coding"; '
    'previous_Parent "OLD"; Parent "P2";'
)

QUERY_BED = "chr1\t0\t100\tq1\t0\t+\n"


class TestCollidingAttributeIntegration:
    @pytest.mark.parametrize(
        "filename,annotation,expected_id,expected_name,expected_gene",
        [
            (
                "annot.gff3",
                "##gff-version 3\n"
                f"chr1\tsrc\tgene\t1\t100\t.\t+\t.\t{GFF3_COLLIDING_ATTRS}\n",
                "ANN1",
                "Name1",
                "NEW1",
            ),
            (
                "annot.gtf",
                f"chr1\tsrc\tgene\t1\t100\t.\t+\t.\t{GTF_COLLIDING_ATTRS}\n",
                "ANN2",
                "Name2",
                "NEW1",
            ),
        ],
        ids=["gff3", "gtf"],
    )
    def test_colliding_keys_export_correct_values_for_both_engines(
        self, tmp_path, filename, annotation, expected_id, expected_name,
        expected_gene
    ):
        query = tmp_path / "query.bed"
        query.write_text(QUERY_BED, encoding="utf-8")
        annot = tmp_path / filename
        annot.write_text(annotation, encoding="utf-8")
        raw_attrs = annotation.rstrip("\n").split("\t")[8]

        outputs = {}
        for engine in ("bedtools", "polars-bio"):
            output = tmp_path / f"out_{engine}.tsv"
            code, stdout, stderr = _run_cli(
                [
                    "annotate",
                    "--query",
                    str(query),
                    "--annotation",
                    str(annot),
                    "--engine",
                    engine,
                    "--output",
                    str(output),
                ]
            )
            assert code == 0, stderr
            assert stdout == ""
            assert stderr == ""
            assert output.is_file()
            rows = _tsv_rows(output)
            assert len(rows) == 1
            row = rows[0]
            assert row["has_overlap"] == "True"
            assert row["annot_ID"] == expected_id
            assert row["annot_Name"] == expected_name
            assert row["annot_gene_id"] == expected_gene
            assert row["annot_attributes"] == raw_attrs
            outputs[engine] = output

        # Both engines produce the identical canonical export.
        assert (
            outputs["bedtools"].read_bytes()
            == outputs["polars-bio"].read_bytes()
        )


class TestVCFEndIntegration:
    def test_valid_vcf_end_and_missing_end_export_identically(self, tmp_path):
        query = tmp_path / "query.vcf"
        query.write_text(
            VCF_HEADER
            + "chr1\t100\tv1\tA\tG\t.\tPASS\tEND=105\n"
            + "chr1\t200\tv2\tACGT\tA\t.\tPASS\tEND=.\n",
            encoding="utf-8",
        )
        annot = tmp_path / "annot.bed"
        annot.write_text(
            "chr1\t99\t150\ta1\t0\t+\n"
            "chr1\t199\t250\ta2\t0\t+\n",
            encoding="utf-8",
        )

        outputs = {}
        for engine in ("bedtools", "polars-bio"):
            output = tmp_path / f"out_{engine}.tsv"
            code, stdout, stderr = _run_cli(
                [
                    "annotate",
                    "--query",
                    str(query),
                    "--annotation",
                    str(annot),
                    "--engine",
                    engine,
                    "--output",
                    str(output),
                ]
            )
            assert code == 0, stderr
            assert stdout == ""
            assert stderr == ""
            rows = _tsv_rows(output)
            assert len(rows) == 2
            # v1: POS 100 + END 105 -> 1-based [100, 105] -> [99, 105).
            assert rows[0]["coord_id"] == "v1"
            assert rows[0]["coord_start"] == "99"
            assert rows[0]["coord_end"] == "105"
            assert rows[0]["coord_info"] == "END=105"
            # v2: END=. is absent -> REF length 4 -> [199, 203).
            assert rows[1]["coord_id"] == "v2"
            assert rows[1]["coord_start"] == "199"
            assert rows[1]["coord_end"] == "203"
            assert rows[1]["coord_info"] == "END=."
            outputs[engine] = output

        assert (
            outputs["bedtools"].read_bytes()
            == outputs["polars-bio"].read_bytes()
        )

    def test_malformed_vcf_end_fails_cli_with_physical_line(self, tmp_path):
        query = tmp_path / "query.vcf"
        query.write_text(
            VCF_HEADER
            + "chr1\t100\tv1\tA\tG\t.\tPASS\t.\n"
            + "chr1\t200\tv2\tA\tG\t.\tPASS\tEND=200.5\n",
            encoding="utf-8",
        )
        annot = tmp_path / "annot.bed"
        annot.write_text("chr1\t0\t500\ta1\t0\t+\n", encoding="utf-8")
        output = tmp_path / "out.tsv"

        code, stdout, stderr = _run_cli(
            [
                "annotate",
                "--query",
                str(query),
                "--annotation",
                str(annot),
                "--engine",
                "polars-bio",
                "--output",
                str(output),
            ]
        )
        assert code == 2
        assert stdout == ""
        assert "line 4" in stderr
        assert "END=200.5" in stderr
        assert not output.exists()
