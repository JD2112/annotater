"""Core and API adapters for the interface-parity harness.

The API adapter drives the real FastAPI application through ``TestClient``
(``tests.revision_client.RevisionClient``, the same tab helper the existing
API suite uses).  The core adapter runs the same scientific pipeline
in-process through the framework-free core building blocks only
(``FormatDetector`` / ``CustomParser`` / ``parse_and_normalize`` /
``normalize_intervals`` / ``execute_annotation`` / ``build_annotated_vcf``).
The core path (``run_core_case``) intentionally does not call or route
through ``api_server`` or the shared internal module introduced by M3.3c,
so the API-vs-core comparison stays independent of the module both
interface layers will share.  (The module-level ``api_server`` import is
used only by the API adapter's provenance read; the core path never
touches it.)

Neither adapter applies any presentation transformation: the baseline
comparison uses raw response JSON modulo the documented volatile fields,
raw export bytes (semantic for XLSX), and stored canonical-table provenance.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

import pandas as pd

from streamlit_app import api_server
from streamlit_app.api_sessions import SESSION_COOKIE_NAME
from streamlit_app.core import (
    CustomParser,
    FormatDetector,
    normalize_intervals,
    parse_and_normalize,
)
from streamlit_app.core.chrom_registry import load_custom_registry
from streamlit_app.core.execution import (
    AnnotationOutcome,
    AnnotationRequest,
    execute_annotation,
)
from streamlit_app.core.vcf_export import build_annotated_vcf

from .cases import (
    ASSEMBLY_ID,
    ASSEMBLY_NAMING,
    CUSTOM_MAPPING_BYTES,
    CUSTOM_NAMING,
    MatrixCase,
)
from .golden import (
    normalize_export,
    normalize_response,
    xlsx_semantics,
)


# ---------------------------------------------------------------------------
# API adapter
# ---------------------------------------------------------------------------


class ApiAdapter:
    """Drives one API tab through the fixture action vocabulary."""

    def __init__(self, client):
        self.client = client

    def _upload(self, action: Dict[str, Any]):
        data = {"role": action["role"]}
        if action.get("coord_system") is not None:
            data["coord_system"] = action["coord_system"]
        files = {
            "file": (
                action["name"],
                action["content"],
                action.get("media_type", "text/plain"),
            )
        }
        return self.client.post("/api/upload", files=files, data=data)

    def _apply_mapping(self, action: Dict[str, Any]):
        return self.client.post("/api/apply-mapping", json=action["payload"])

    def _registry(self, action: Dict[str, Any]):
        return self.client.post(
            "/api/registry",
            files={
                "file": (
                    "mapping.tsv",
                    action["content"],
                    "text/tab-separated-values",
                )
            },
        )

    def _execute(self, action: Dict[str, Any]):
        payload = dict(action["payload"])
        registry_rev = self.client.revisions.get("registry")
        for key, value in list(payload.items()):
            if value == "__registry_rev__":
                payload[key] = registry_rev
        return self.client.post("/api/execute", json=payload)

    def _export(self, action: Dict[str, Any]):
        return self.client.get(
            f"/api/export/{action['fmt']}",
            params={"filter_type": action["filter_type"]},
        )

    def provenance(self, role: str) -> Dict[str, Any]:
        token = self.client.cookies.get(SESSION_COOKIE_NAME)
        session = api_server.store.get(token)
        assert session is not None, "API session missing after a successful write"
        assert role in session.data, f"{role} dataset was not stored"
        df = session.data[role]["df"]
        return {
            "present": "source_coordinate_system" in df.attrs,
            "value": df.attrs.get("source_coordinate_system"),
        }

    def run_actions(
        self,
        actions: Sequence[Dict[str, Any]],
        *,
        provenance_roles: Sequence[str] = (),
    ) -> Dict[str, Any]:
        steps: Dict[str, Any] = {}
        for action in actions:
            op = action["op"]
            if op == "upload":
                obs = normalize_response(self._upload(action))
            elif op == "apply_mapping":
                obs = normalize_response(self._apply_mapping(action))
            elif op == "registry":
                obs = normalize_response(self._registry(action))
            elif op == "execute":
                obs = normalize_response(self._execute(action))
            elif op == "export":
                obs = normalize_export(self._export(action), action["fmt"])
            else:  # pragma: no cover - test-authoring guard
                raise ValueError(f"Unknown action op {op!r}")
            steps[action["label"]] = obs
        observation: Dict[str, Any] = {"steps": steps}
        if provenance_roles:
            observation["provenance"] = {
                f"{role}_source_coordinate_system": self.provenance(role)
                for role in provenance_roles
            }
        return observation


# ---------------------------------------------------------------------------
# Core adapter
# ---------------------------------------------------------------------------


@dataclass
class CoreRun:
    query_format: str
    annot_format: str
    query_df: pd.DataFrame
    annot_df: pd.DataFrame
    outcome: AnnotationOutcome
    provenance: Dict[str, Dict[str, Any]]
    exports: Dict[str, Dict[str, Any]]


def _source_provenance(df: pd.DataFrame) -> Dict[str, Any]:
    return {
        "present": "source_coordinate_system" in df.attrs,
        "value": df.attrs.get("source_coordinate_system"),
    }


def _load_core_side(
    path,
    role: str,
    declared_system: Optional[str],
    mapping=None,
):
    """Load one matrix fixture through core building blocks only.

    This mirrors the interface-level load contract (detect -> parse ->
    custom/needs-mapping branch -> mapping application -> normalization)
    using the core primitives directly, independent of ``api_server`` and of
    the new shared internal module.
    """
    fmt = FormatDetector.detect(str(path))
    if fmt == "custom":
        raw_df = CustomParser.parse(str(path))
        if mapping is not None:
            end_col = mapping.end_col or None
            strand_col = mapping.strand_col or None
            unmapped_cols = [
                c
                for c in raw_df.columns
                if c not in (mapping.chr_col, mapping.start_col, end_col, strand_col)
            ]
            mapped_df = CustomParser.map_columns(
                raw_df, mapping.chr_col, mapping.start_col, end_col, unmapped_cols
            )
            if strand_col is not None:
                mapped_df["strand"] = raw_df[strand_col]
            if end_col is None:
                start_numeric = pd.to_numeric(mapped_df["start"], errors="coerce")
                mapped_df["end"] = (
                    start_numeric
                    if mapping.effective_system == "1-based"
                    else start_numeric + 1
                )
            df = normalize_intervals(
                mapped_df, coordinate_system=mapping.effective_system
            )
            return fmt, df
        needs_mapping = role == "query" or not all(
            c in raw_df.columns for c in ("chr", "start", "end")
        )
        if needs_mapping:
            raise AssertionError(f"custom {role} fixture unexpectedly needs mapping")
        if role == "annot":
            df = normalize_intervals(
                raw_df, coordinate_system=declared_system or "0-based"
            )
            return fmt, df
        return fmt, raw_df
    return fmt, parse_and_normalize(
        str(path), fmt=fmt, declared_system=declared_system
    )


def _core_filter_rows(df: pd.DataFrame, filter_type: str) -> pd.DataFrame:
    if filter_type == "matched" and "has_overlap" in df.columns:
        return df[df["has_overlap"] == True]
    if filter_type == "unmatched" and "has_overlap" in df.columns:
        return df[df["has_overlap"] == False]
    return df


def _core_xlsx(df: pd.DataFrame) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Annotated")
    return buffer.getvalue()


def run_core_case(case: MatrixCase, tmp_path) -> CoreRun:
    fixture = case.fixture
    query_path = tmp_path / fixture.query_name
    query_path.write_bytes(fixture.query_bytes)
    annot_path = tmp_path / fixture.annot_name
    annot_path.write_bytes(fixture.annot_bytes)

    query_format, query_df = _load_core_side(
        query_path,
        "query",
        fixture.query_declared_system,
        fixture.mapping,
    )
    annot_format, annot_df = _load_core_side(
        annot_path,
        "annot",
        fixture.annot_declared_system,
        None,
    )
    assert query_format == fixture.query_format
    assert annot_format == fixture.annot_format

    if case.chrom_source == "assembly":
        assembly = ASSEMBLY_ID
        chr_naming = ASSEMBLY_NAMING
        registry = None
    elif case.chrom_source == "custom-mapping":
        assembly = None
        chr_naming = CUSTOM_NAMING
        registry = load_custom_registry(CUSTOM_MAPPING_BYTES)
    else:
        assembly = None
        chr_naming = None
        registry = None

    request = AnnotationRequest(
        query=query_df,
        annotation=annot_df,
        annotation_format=annot_format,
        engine=case.engine,
        mode=case.mode,
        join=case.join,
        use_strand=case.use_strand,
        min_overlap=case.min_overlap,
        feature_types=case.feature_types,
        chr_naming=chr_naming,
        assembly=assembly,
        registry=registry,
        coord_vcf_header_lines=query_df.attrs.get("vcf_header_lines"),
    )
    outcome = execute_annotation(request)

    export_df = _core_filter_rows(outcome.result_df, case.export_filter)
    exports: Dict[str, Dict[str, Any]] = {
        "csv": {
            "status": 200,
            "text": export_df.to_csv(index=False),
        },
        "tsv": {
            "status": 200,
            "text": export_df.to_csv(index=False, sep="\t"),
        },
        "xlsx": {
            "status": 200,
            "xlsx": xlsx_semantics(_core_xlsx(export_df)),
        },
    }
    if query_format == "vcf":
        vcf_text = build_annotated_vcf(
            export_df,
            original_header_lines=query_df.attrs.get("vcf_header_lines"),
            contig_renames=outcome.vcf_contig_renames,
        )
        exports["vcf"] = {"status": 200, "text": vcf_text}
    else:
        exports["vcf"] = {"status": 400}

    return CoreRun(
        query_format=query_format,
        annot_format=annot_format,
        query_df=query_df,
        annot_df=annot_df,
        outcome=outcome,
        provenance={
            "query_source_coordinate_system": _source_provenance(query_df),
            "annot_source_coordinate_system": _source_provenance(annot_df),
        },
        exports=exports,
    )


def assert_api_core_parity(
    case: MatrixCase,
    api_obs: Dict[str, Any],
    core: CoreRun,
) -> None:
    """Assert the API observation matches the framework-free core path."""
    steps = api_obs["steps"]
    fixture = case.fixture

    assert steps["upload_query"]["status"] == 200, steps["upload_query"]
    assert steps["upload_annot"]["status"] == 200, steps["upload_annot"]
    if fixture.mapping is not None:
        assert steps["apply_mapping"]["status"] == 200, steps["apply_mapping"]
        mapping_body = steps["apply_mapping"]["body"]
        assert mapping_body["columns"] == list(core.query_df.columns)
        assert mapping_body["total_rows"] == len(core.query_df)
    else:
        upload_query_body = steps["upload_query"]["body"]
        assert upload_query_body["format"] == core.query_format
        assert upload_query_body["columns"] == list(core.query_df.columns)
        assert upload_query_body["total_rows"] == len(core.query_df)
    upload_annot_body = steps["upload_annot"]["body"]
    assert upload_annot_body["format"] == core.annot_format
    assert upload_annot_body["columns"] == list(core.annot_df.columns)
    assert upload_annot_body["total_rows"] == len(core.annot_df)
    if case.chrom_source == "custom-mapping":
        assert steps["upload_registry"]["status"] == 200, steps["upload_registry"]

    assert steps["execute"]["status"] == 200, steps["execute"]
    body = steps["execute"]["body"]
    result_df = core.outcome.result_df
    assert body["columns"] == list(result_df.columns)
    assert body["total_rows"] == len(result_df)

    stats = body["stats"]
    query_count = len(core.outcome.coord_df)
    matched_rows = (
        int(result_df["has_overlap"].sum())
        if "has_overlap" in result_df.columns
        else len(result_df)
    )
    matched_queries = int(core.outcome.matched_query_count)
    assert stats["query_count"] == query_count
    assert stats["result_count"] == len(result_df)
    assert stats["matched_count"] == matched_rows
    assert stats["unmatched_count"] == len(result_df) - matched_rows
    assert stats["matched_query_count"] == matched_queries
    assert stats["unmatched_query_count"] == max(0, query_count - matched_queries)
    assert stats["match_rate"] == round(
        (matched_queries / max(1, query_count)) * 100, 2
    )
    assert stats["engine"] == core.outcome.engine == case.engine
    assert stats["mode"] == core.outcome.mode == case.mode
    assert stats["join"] == core.outcome.join == case.join

    assert body["warnings"] == [w.as_dict() for w in core.outcome.warnings]
    assert body["chromosome_normalization"] == (
        core.outcome.chromosome_normalization.as_dict()
        if core.outcome.chromosome_normalization is not None
        else None
    )
    assert body["feature_filter"] == (
        core.outcome.feature_filter.as_dict()
        if core.outcome.feature_filter is not None
        else None
    )
    assert api_obs["provenance"] == core.provenance

    for fmt in ("csv", "tsv", "xlsx", "vcf"):
        api_export = steps[f"export_{fmt}"]
        if fmt == "vcf" and core.query_format != "vcf":
            # The VCF-query restriction is an interface-layer guarantee:
            # the API must refuse (400) before the core writer is reached.
            assert api_export["status"] == 400, api_export
            continue
        expected = core.exports[fmt]
        if fmt == "xlsx":
            assert api_export == expected, f"XLSX semantic mismatch for {case.id}"
        else:
            assert api_export == expected, (
                f"{fmt.upper()} byte mismatch for {case.id}: "
                f"expected {expected!r}, got {api_export!r}"
            )
