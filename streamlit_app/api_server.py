"""FastAPI backend application for AnnotateR.

Integrates with the verified core engines (Polars-Bio, Bedtools), format parsers,
and coordinate normalizers, serving REST endpoints for the modern React frontend.
"""

from __future__ import annotations

import asyncio
import io
import logging
import os
import shutil
import tempfile
import threading
import weakref
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import anyio
import pandas as pd
from anyio import CapacityLimiter
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from streamlit_app import api_registry
from streamlit_app.api_sessions import (
    SECURE_SESSION_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    WRITE_ROLES,
    AmbiguousSessionCookie,
    Session,
    SessionStore,
    anonymous_session,
    new_revision,
    open_private_storage,
    record_write_committed,
    reserve_write_order,
    session_token_from_cookie_headers,
    write_order_superseded,
)

from streamlit_app.config import Settings
from streamlit_app.core import (
    CanonicalSchemaError,
    CustomParser,
    FormatDetector,
    VCFExportError,
    build_annotated_vcf,
    extension_authoritative_for,
    normalize_intervals,
    parse_and_normalize,
)
from streamlit_app.core.chrom_registry import (
    RegistryLifecycle,
    assembly_options,
    find_assembly,
    load_catalog,
)
from streamlit_app.core.engine_registry import (
    DEFAULT_ENGINE,
    ENGINE_DESCRIPTIONS,
    ENGINE_LABELS,
    ENGINE_OPTIONS,
    engine_available,
    unavailable_message,
)
from streamlit_app.core.execution import (
    AnnotationError,
    AnnotationExecutionError,
    AnnotationRequest,
    execute_annotation as execute_annotation_core,
)
from streamlit_app.core.vcf_contigs import ChromosomeContigCollisionError
from streamlit_app.utils import get_example_data_path

_logger = logging.getLogger(__name__)

#: Longest client-echoed revision accepted (server revisions are 22 chars).
_REVISION_MAX_LENGTH = 64

# ---------------------------------------------------------------------------
# Revisions (multi-tab consistency, release-gate finding F1)
#
# All tabs of one browser share the session cookie, but each tab keeps its
# own UI state. Every stored dataset and result therefore carries an opaque
# server-issued revision (``api_sessions.new_revision``). Clients echo the
# revisions they display: execution and mapping state which dataset
# revisions they act on, result reads and exports state which result
# revision they show. Contract, uniformly:
#
# * nothing stored and no revision claimed -> 400/404 (unchanged);
# * state stored but no revision claimed   -> 428 (never a silent fallback);
# * claimed revision absent or different   -> 409 ``revision_conflict``.
#
# Checks and the state transitions they guard happen under ``session.lock``.
# ---------------------------------------------------------------------------


def _revision_conflict(message: str, stale: List[str]) -> HTTPException:
    """HTTP 409 for state another tab (or an expiry) replaced."""
    return HTTPException(
        status_code=409,
        detail={"code": "revision_conflict", "message": message, "stale": stale},
    )


def _revision_required(names: str) -> HTTPException:
    return HTTPException(
        status_code=428,
        detail=(
            f"{names} required: state which revision this request is for "
            "(returned when the dataset was loaded or the annotation was run)."
        ),
    )


_RESULT_REPLACED = (
    "The results shown in this tab were replaced or discarded by another tab "
    "of this browser session (or the session expired). Nothing was "
    "exported. Re-run the annotation in this tab."
)


def _bound_result(session: Session, result_rev: Optional[str], missing: str) -> Dict[str, Any]:
    """The stored result, only if it is the revision the client displays.

    A custom-registry result is additionally checked against the session's
    *current* committed registry revision under the same session lock. That
    makes "the registry was replaced/cleared" and "its result may be served"
    mutually exclusive even before the upload/clear cleanup runs, so a stale
    result is never exported under the wrong registry provenance (review
    finding F2). Bundled-assembly and keep-original-names results are not
    bound to the custom mapping and are unaffected.
    """
    with session.lock:
        result = session.data.get("result")
        if (
            result is not None
            and result_rev
            and result.get("rev") == result_rev
        ):
            provenance = result.get("registry")
            if (
                provenance
                and provenance.get("source") == "custom"
                and provenance.get("revision")
                != registry_lifecycle.current_revision(session.token)
            ):
                raise _revision_conflict(_RESULT_REPLACED, ["result"])
    if result is None:
        if result_rev:
            raise _revision_conflict(_RESULT_REPLACED, ["result"])
        raise HTTPException(status_code=404, detail=missing)
    if not result_rev:
        raise _revision_required("result_rev is")
    if result.get("rev") != result_rev:
        raise _revision_conflict(_RESULT_REPLACED, ["result"])
    return result

app = FastAPI(
    title="AnnotateR API",
    version=Settings.VERSION,
    description="High-performance genomic coordinate annotation and interval overlap analysis API",
)


def _cors_allow_origins() -> List[str]:
    """Cross-origin origins allowed to call this API (comma-separated env).

    The SPA is served from the same origin in production and through the Vite
    proxy in development, so the default is an empty list: no cross-origin
    request is allowed and, in particular, no request Origin is ever
    reflected back (review finding F8). Set ``ANNOTATER_CORS_ORIGINS``
    (comma-separated) only for deployments that genuinely need cross-origin
    access; listed origins are the only ones that receive CORS headers.

    A bare ``*`` entry is rejected (review finding N6): with
    ``allow_credentials=True`` a wildcard allowlist makes the middleware
    reflect the request Origin of every site, which credentialed-CORSes the
    whole internet. List concrete origins instead.
    """
    raw = os.environ.get("ANNOTATER_CORS_ORIGINS", "")
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    rejected = [origin for origin in origins if origin == "*"]
    if rejected:
        _logger.warning(
            "ANNOTATER_CORS_ORIGINS contains a bare wildcard '*', which is "
            "rejected: with credentialed CORS it would reflect every "
            "request Origin. List concrete origins instead."
        )
    return [origin for origin in origins if origin != "*"]


app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_allow_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Per-session request state (replaces the previous process-global cache)
# ---------------------------------------------------------------------------
#: Server-side, bounded, thread-safe store of per-session state. Each browser
#: receives its own opaque token (HttpOnly cookie); no request can reach
#: another session's state. See streamlit_app/api_sessions for the model and
#: the single-worker deployment constraint.
store = SessionStore()
_SESSION_TTL_SECONDS = int(store.ttl_seconds)

#: Process-wide custom-registry accounting and session-scoped lifecycle
#: (M2.2a). The ``/api/registry`` endpoints (M2.2b) are its public surface.
#: Wiring the eviction callback guarantees that session expiry/LRU eviction
#: releases registry accounting as soon as a registry is attached.
registry_lifecycle = RegistryLifecycle(
    is_live=lambda token: store.contains(token))
store.set_on_evict(registry_lifecycle.release_session)


def bind_session_store(target: SessionStore) -> SessionStore:
    """Attach the registry lifecycle's cleanup to a session store.

    Session expiry and LRU eviction must release a session's custom
    registry (and its accounting) immediately. The callback is installed by
    the store *outside* its own lock, so it can take the lifecycle lock
    without a re-entrant deadlock. Tests that replace the store use this
    helper so the wiring survives the replacement.
    """
    target.set_on_evict(registry_lifecycle.release_session)
    return target


def _release_failed_session(request: Request, session: Session) -> None:
    """Discard a session created at the registry commit that then failed.

    A registry write materialises its session only at the successful
    commit (``RegistryLifecycle.register(materialize=...)``), so a refused,
    superseded or cancelled write never allocates one and never evicts a
    live session (review findings N4, F1). This is only the catastrophic
    post-materialisation escape hatch for an unexpected failure between
    creating the session and committing the registry. It can only ever drop
    the new session itself -- never a pre-existing one -- and no cookie is
    issued for it.
    """
    store.drop(session.token)
    request.state.new_session_token = None


# ---------------------------------------------------------------------------
# Dedicated parsing capacity (issue #55)
# ---------------------------------------------------------------------------
#: Upload parsing runs in a worker thread, but on a limiter *dedicated* to
#: parsing rather than AnyIO's default thread-pool limiter. Starlette runs
#: synchronous endpoints (``/health``, ``/api/meta``, load-sample, clear) on
#: that same default limiter, so sharing it would let a burst of uploads occupy
#: every default token and starve them -- the exact availability failure the
#: offload was meant to fix, just moved from the event loop to the thread pool.
#:
#: anyio's CapacityLimiter coordinates the tasks of the loop it was created on,
#: so one limiter is kept per running event loop. Production has a single loop
#: (single Uvicorn worker) and therefore a single limiter of
#: ``Settings.MAX_CONCURRENT_PARSES`` tokens; Starlette's TestClient runs each
#: request in its own short-lived loop, and a shared global limiter would
#: deadlock across them.
_PARSE_LIMITERS: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, CapacityLimiter]" = (
    weakref.WeakKeyDictionary()
)
_PARSE_LIMITERS_LOCK = threading.Lock()


def _parse_limiter() -> CapacityLimiter:
    """The parsing CapacityLimiter for the current event loop.

    Bounds concurrent parses to :data:`Settings.MAX_CONCURRENT_PARSES`; waiting
    uploads await a token on the loop (they do not block it) and do not touch
    the default thread-pool tokens used by synchronous endpoints.
    """
    loop = asyncio.get_running_loop()
    with _PARSE_LIMITERS_LOCK:
        limiter = _PARSE_LIMITERS.get(loop)
        if limiter is None:
            limiter = CapacityLimiter(Settings.MAX_CONCURRENT_PARSES)
            _PARSE_LIMITERS[loop] = limiter
        return limiter


def _cookie_is_secure(request: Request) -> bool:
    """True when the request reached us over HTTPS (directly or via proxy)."""
    forwarded = request.headers.get("x-forwarded-proto", "")
    if forwarded.split(",")[0].strip().lower() == "https":
        return True
    return request.url.scheme == "https"


def _session_cookie_name(request: Request) -> str:
    """The session cookie name honoured on this request's transport.

    Over HTTPS only the ``__Host-`` prefixed cookie is read (and issued):
    browsers scope it to the exact host, require Secure + Path=/ and no
    Domain attribute, so a token planted under a sibling subdomain cannot be
    presented to this host (review finding N1). Over plain HTTP — local
    development only — the unprefixed name is used, because browsers reject
    Secure cookies on cleartext connections.
    """
    if _cookie_is_secure(request):
        return SECURE_SESSION_COOKIE_NAME
    return SESSION_COOKIE_NAME


def get_session(request: Request) -> Session:
    """Resolve the session owned by this request's cookie.

    The session is keyed only by the server-issued token in the transport's
    cookie name; no endpoint accepts a session identifier as input, so a
    request can never address another user's state, and a cookie planted
    under the other transport's name (e.g. an unprefixed cookie presented
    over HTTPS) is ignored rather than honoured (review finding N1).

    The cookie is read byte-exactly from the raw ``Cookie`` header(s): a
    cookie name that is not byte-exact (for example one prefixed with a
    Unicode whitespace byte, which browsers do not treat as the ``__Host-``
    name) is ignored rather than honoured, so it can neither fixate nor deny
    service. Only a byte-exact session cookie presented more than once is
    rejected with 400 as genuinely ambiguous (issue #53).

    This never allocates a stored session. A request with no valid cookie is
    served by a throwaway, never-stored session; capacity is consumed only
    when an endpoint actually stores state via :func:`_materialize_session`
    (review findings F7, N4).
    """
    existing = getattr(request.state, "session", None)
    if existing is not None:
        return existing
    # Read the raw header bytes, not ``request.cookies``: Starlette strips
    # Unicode whitespace from cookie names, which turns a sibling-settable
    # ``\xa0__Host-…`` cookie into the honoured name (review finding N1-R).
    raw_cookies = [value for key, value in request.scope["headers"] if key == b"cookie"]
    try:
        token = session_token_from_cookie_headers(raw_cookies, _session_cookie_name(request))
    except AmbiguousSessionCookie as exc:
        _logger.warning("Rejected request with ambiguous session cookie: %s", exc)
        raise HTTPException(
            status_code=400,
            detail="Ambiguous session cookie; clear this site's cookies and reload.",
        ) from None
    session = store.get(token)
    if session is None:
        session = anonymous_session()
    request.state.session = session
    return session


def _materialize_session(request: Request, session: Session) -> Session:
    """Upgrade a throwaway session into a stored one, on first state write.

    Session capacity is consumed only by requests that actually store state
    (review finding N4): an anonymous request that fails validation — or
    that only reads — never allocates a slot in the bounded store, so
    anonymous traffic cannot evict a real user's state. Call this
    immediately before the first ``session.data[...]`` write and use the
    returned session for the write; the response middleware attaches the
    cookie.
    """
    if session.token:
        return session
    stored = store.create()
    request.state.session = stored
    # The middleware below attaches the cookie once the response exists.
    request.state.new_session_token = stored.token
    return stored


@app.middleware("http")
async def _issue_session_cookie(request: Request, call_next):
    """Attach the session cookie to responses that created a new session."""
    response = await call_next(request)
    token = getattr(request.state, "new_session_token", None)
    if token:
        response.set_cookie(
            key=_session_cookie_name(request),
            value=token,
            max_age=_SESSION_TTL_SECONDS,
            httponly=True,
            samesite="lax",
            secure=_cookie_is_secure(request),
            path="/",
        )
    return response


def _clean_df_for_json(df: pd.DataFrame, max_rows: int = 500) -> List[Dict[str, Any]]:
    """Convert dataframe to JSON-safe dictionary, sanitizing NaNs and infinities."""
    subset = df.head(max_rows).copy()
    subset = subset.replace({float("nan"): None, float("inf"): None, float("-inf"): None})
    return subset.to_dict(orient="records")


#: Hard ceiling for ``/api/results/data`` page size (review finding F6): a
#: client can no longer request the entire result frame in one JSON response.
MAX_PAGE_SIZE = 10_000


#: Placeholder tokens some writers emit where no name exists (for example the
#: ``-1`` a BED interval without a name receives). They are never reported as
#: genes by the gene-list endpoint.
_GENE_PLACEHOLDERS = {"-1", ".", "nan", ""}


def _find_gene_column(df: pd.DataFrame) -> Optional[str]:
    """Best-effort gene/feature name column in a canonical result frame.

    Ported from the original Streamlit app: annotation-derived columns are
    only returned when they actually contain non-placeholder values, so a
    BED result without names does not surface a column full of ``-1``.
    """
    possible_gene_cols = [
        "annot_Name", "annot_gene_name", "annot_name",
        "gene_name", "Name",
        "annot_gene_id", "annot_ID", "gene_id", "ID",
        "gene", "Gene", "GENE", "symbol", "Symbol",
    ]
    for col in possible_gene_cols:
        if col not in df.columns:
            continue
        if col.startswith("annot_"):
            valid = df[col].dropna()
            valid = valid[~valid.astype(str).isin(_GENE_PLACEHOLDERS)]
            if len(valid) > 0:
                return col
        else:
            return col
    return None


# ---------------------------------------------------------------------------
# API Routes
#
# VCF export is the shared, framework-independent writer in
# streamlit_app.core.vcf_export (``build_annotated_vcf``); this module keeps
# no second implementation.
# ---------------------------------------------------------------------------

@app.get("/health")
def health() -> Dict[str, str]:
    """Lightweight liveness probe for the container and any orchestrator.

    Deliberately does no filesystem or engine work (unlike ``/api/meta``,
    which loads the assembly catalog and probes the engines): it reports only
    that the process is up and serving. The image HEALTHCHECK, the compose
    healthcheck and the deployment readiness probe use this endpoint.
    """
    return {"status": "ok", "version": Settings.VERSION}


@app.get("/api/meta")
def get_metadata():
    """Returns application metadata, available engines, and operation presets."""
    engines = []
    active_default = None
    for key, label in ENGINE_OPTIONS:
        avail = engine_available(key)
        if avail and active_default is None:
            active_default = key
        engines.append({
            "key": key,
            "label": label,
            "available": avail,
            "description": ENGINE_DESCRIPTIONS.get(key, ""),
            "unavailable_message": unavailable_message(key) if not avail else None,
        })

    catalog = load_catalog()
    assemblies = []
    for info in catalog:
        assemblies.append({
            "id": info.canonical_id,
            "display_label": info.display_label,
            "ucsc_db": info.ucsc_db,
            "organism": info.organism,
            "scientific_name": info.scientific_name,
        })

    return {
        "app_name": Settings.APP_NAME,
        "version": Settings.VERSION,
        "default_engine": active_default or DEFAULT_ENGINE,
        # The authoritative per-file upload limit this server enforces on
        # POST /api/upload. The client renders it instead of repeating a
        # number, so the UI can never drift from the enforced limit
        # (audit finding F1/F5).
        "max_file_size_mb": Settings.get_max_file_size_bytes() // (1024 * 1024),
        "engines": engines,
        "modes": [
            {"key": k, "label": k.title(), "description": v["description"]}
            for k, v in Settings.ANNOTATION_MODES.items()
        ],
        "feature_types": ["gene", "transcript", "exon", "CDS", "5' UTR", "3' UTR", "start_codon", "stop_codon"],
        "coord_systems": ["Auto-detect", "0-based (BED)", "1-based (GFF/GTF/VCF)"],
        "naming_options": [
            {"key": None, "label": "Keep original names"},
            {"key": "ensembl", "label": "Ensembl names"},
            {"key": "ucsc", "label": "UCSC names"},
            {"key": "refseq", "label": "NCBI RefSeq accessions"},
            {"key": "genbank", "label": "GenBank accessions"},
            {"key": "assembly", "label": "Assembly names"},
        ],
        "assemblies": assemblies,
    }


#: Bundled sample datasets, keyed by id.
#:
#: Each sample declares the expected, authoritative source coordinate system
#: for its query and annotation file (issue #54), matching each format's
#: specification. The *applied* system now travels from the parser itself
#: (``parse_and_normalize`` records it in ``df.attrs`` under
#: ``source_coordinate_system``), so the provenance reported to the client is
#: the parser's actual decision instead of a separately recomputed value
#: (issue #68). The frontend uses it to make the coordinate selectors
#: describe the loaded data instead of a stale user selection.
SAMPLE_DATASETS = {
    "gene_overlap": {
        "id": "gene_overlap",
        "name": "Gene Overlap Analysis",
        "query_file": "example_coordinates.bed",
        "annot_file": "example_annotations.gff3",
        "query_coord_system": "0-based",
        "annot_coord_system": "1-based",
        "description": "Exemplary BED query intervals matched against Ensembl GFF3 gene models.",
        "mode": "overlap",
    },
    "closest_variants": {
        "id": "closest_variants",
        "name": "Closest Variants Proximity",
        "query_file": "example_closest_variants.vcf",
        "annot_file": "example_closest_annotations.gff3",
        "query_coord_system": "1-based",
        "annot_coord_system": "1-based",
        "description": "High-throughput VCF variation dataset paired with nearest gene proximity search.",
        "mode": "closest",
    },
    "stranded_features": {
        "id": "stranded_features",
        "name": "Strand-Specific Features",
        "query_file": "example_strand_coordinates.bed",
        "annot_file": "example_strand_annotations.gff3",
        "query_coord_system": "0-based",
        "annot_coord_system": "1-based",
        "description": "Strand-aware genomic intervals filtering for antisense/sense overlaps.",
        "mode": "overlap",
    },
}


@app.get("/api/sample-datasets")
def list_sample_datasets():
    """Lists available pre-bundled sample datasets."""
    return [
        {
            "id": sample["id"],
            "name": sample["name"],
            "query_file": sample["query_file"],
            "annot_file": sample["annot_file"],
            "query_coord_system": sample["query_coord_system"],
            "annot_coord_system": sample["annot_coord_system"],
            "description": sample["description"],
            "mode": sample["mode"],
        }
        for sample in SAMPLE_DATASETS.values()
    ]


@app.post("/api/load-sample")
def load_sample(
    request: Request,
    sample_id: str = Form(...),
    session: Session = Depends(get_session),
):
    """Loads a pre-bundled sample dataset into the active working state."""
    sample = SAMPLE_DATASETS.get(sample_id)
    if sample is None:
        raise HTTPException(status_code=404, detail="Sample dataset not found")

    # Stamp both sides at arrival (issue #55), so a sample load cannot be
    # overwritten by an upload that started earlier but finishes parsing later,
    # and does not itself clobber a newer upload or clear.
    query_stamp = reserve_write_order(session, "query")
    annot_stamp = reserve_write_order(session, "annot")

    q_name, a_name = sample["query_file"], sample["annot_file"]
    q_path = get_example_data_path(q_name)
    a_path = get_example_data_path(a_name)

    # Parse query. The sample's declared system is passed through so the
    # explicit metadata, not a bare extension guess, is authoritative for
    # extension-neutral content; for these authoritative extensions the
    # format specification wins and the declaration agrees with it.
    q_fmt = FormatDetector.detect(str(q_path))
    q_df = parse_and_normalize(
        str(q_path), fmt=q_fmt, declared_system=sample["query_coord_system"]
    )
    # Strictly read the applied source system from the parser's own
    # provenance (issue #68): never recompute it from the catalog, which
    # could drift from the normalization that actually ran.
    q_system = q_df.attrs["source_coordinate_system"]

    # Parse annotation
    a_fmt = FormatDetector.detect(str(a_path))
    a_df = parse_and_normalize(
        str(a_path), fmt=a_fmt, declared_system=sample["annot_coord_system"]
    )
    a_system = a_df.attrs["source_coordinate_system"]

    # First state write: consume a session slot (anonymous requests that
    # never stored state did not, review finding N4).
    session = _materialize_session(request, session)
    q_rev, a_rev = new_revision(), new_revision()
    # Store in this session only. As with upload, a later-started write to
    # either side that already committed while this sample was parsing makes
    # this load stale: it is refused rather than replacing the newer dataset.
    with session.lock:
        superseded = write_order_superseded(session, "query", query_stamp) or (
            write_order_superseded(session, "annot", annot_stamp)
        )
        if not superseded:
            session.data["query"] = {
                "rev": q_rev,
                "filename": q_name,
                "format": q_fmt,
                "df": q_df,
                "rows": len(q_df),
                "columns": list(q_df.columns),
                "vcf_header_lines": q_df.attrs.get("vcf_header_lines"),
            }
            session.data["annot"] = {
                "rev": a_rev,
                "filename": a_name,
                "format": a_fmt,
                "df": a_df,
                "rows": len(a_df),
                "columns": list(a_df.columns),
            }
            record_write_committed(session, "query", query_stamp)
            record_write_committed(session, "annot", annot_stamp)
    if superseded:
        raise _revision_conflict(
            "This sample load was superseded by a newer upload or clear from "
            "another tab of this browser session; nothing was stored.",
            ["query", "annot"],
        )

    return {
        "status": "success",
        "query": {
            "revision": q_rev,
            "filename": q_name,
            "format": q_fmt,
            "coordinate_system": q_system,
            "total_rows": len(q_df),
            "columns": list(q_df.columns),
            "preview": _clean_df_for_json(q_df, 50),
        },
        "annot": {
            "revision": a_rev,
            "filename": a_name,
            "format": a_fmt,
            "coordinate_system": a_system,
            "total_rows": len(a_df),
            "columns": list(a_df.columns),
            "preview": _clean_df_for_json(a_df, 50),
        },
    }


def _detect_parse_and_normalize(
    temp_path: str, role: str, declared: Optional[str]
) -> Tuple[str, pd.DataFrame, bool]:
    """Detect, parse and normalize an uploaded file, synchronously.

    This is the CPU-bound half of :func:`upload_file`: format detection and
    parsing are pure-Python/pandas work that can take seconds on a large
    file. It is deliberately kept out of the endpoint coroutine and executed
    through :func:`anyio.to_thread.run_sync` so the event loop can keep
    answering ``/health`` probes and other sessions' requests while this
    upload is parsed (a blocked loop would stall every co-tenant session and
    the container healthcheck).

    It touches only the on-disk temp file and returns a freshly built
    DataFrame, so it shares no mutable state with the loop or any other
    session and is safe to run concurrently on several worker threads.
    Returns ``(fmt, df, needs_mapping)``.
    """
    fmt = FormatDetector.detect(temp_path)
    if fmt == "custom":
        df = CustomParser.parse(temp_path)
        # A custom coordinate file always requires an explicit column
        # mapping: the declared coordinate system cannot be inferred from
        # the file (Streamlit behaves the same way). A custom annotation
        # is normalized in place when it already exposes the canonical
        # columns.
        needs_mapping = role == "query" or not all(
            c in df.columns for c in ("chr", "start", "end")
        )
        if not needs_mapping and role == "annot":
            df = normalize_intervals(df, coordinate_system=declared or "0-based")
    else:
        df = parse_and_normalize(temp_path, fmt=fmt, declared_system=declared)
        needs_mapping = False
    return fmt, df, needs_mapping


@app.post("/api/upload")
async def upload_file(
    request: Request,
    file: UploadFile = File(...),
    role: str = Form(...),  # 'query' or 'annot'
    coord_system: Optional[str] = Form(None),
    session: Session = Depends(get_session),
):
    """Uploads and parses a genomic interval file."""
    if role not in WRITE_ROLES:
        raise HTTPException(status_code=400, detail="Role must be 'query' or 'annot'")

    # Stamp this upload with its arrival order for the role before the
    # (possibly slow) parse, so a later upload or clear that commits first
    # cannot be silently overwritten by this older request once it finishes
    # parsing (issue #55). Reserving does not allocate a session (finding N4).
    write_stamp = reserve_write_order(session, role)

    # The client filename is never used as a path component: the file is
    # stored under a server-generated name inside a private temp directory,
    # preserving only a validated extension (see api_sessions.safe_extension).
    temp_dir = Path(tempfile.mkdtemp(prefix="annotater-upload-"))
    fd, temp_path = open_private_storage(temp_dir, file.filename)
    try:
        max_bytes = Settings.get_max_file_size_bytes()
        total = 0
        with os.fdopen(fd, "wb") as handle:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Uploaded file exceeds the {Settings.MAX_FILE_SIZE_MB} MB limit",
                    )
                handle.write(chunk)

        declared = None
        if coord_system and "0-based" in coord_system:
            declared = "0-based"
        elif coord_system and "1-based" in coord_system:
            declared = "1-based"

        # Detection, parsing and normalization are CPU-bound and, for large
        # files, slow: run them on a worker thread so this coroutine does not
        # block the event loop while it parses (see
        # _detect_parse_and_normalize). The worker borrows a token from the
        # parsing-specific limiter, NOT from AnyIO's default thread pool, so a
        # burst of uploads cannot starve the synchronous endpoints (/health)
        # that share the default pool. Waiting uploads await a limiter token on
        # the event loop and do not block it.
        #
        # ``run_sync`` defaults to ``abandon_on_cancel=False``: if this task is
        # cancelled while the parse runs (server shutdown; a client disconnect
        # is not guaranteed to cancel the handler at all), the call waits for
        # the worker to finish before the cancellation propagates, so the
        # ``finally`` below never removes the temp file out from under it.
        fmt, df, needs_mapping = await anyio.to_thread.run_sync(
            _detect_parse_and_normalize,
            str(temp_path),
            role,
            declared,
            limiter=_parse_limiter(),
        )

        # First state write: consume a session slot (a failed upload did
        # not, review finding N4). The commit is a single locked critical
        # section: the supersession check, the dataset and its revision are
        # applied together, so a dataset is never published with a revision
        # that does not match it. If a later-started write for this role has
        # already committed while this upload was parsing, this older upload is
        # refused instead of overwriting the newer dataset (issue #55).
        session = _materialize_session(request, session)
        revision = new_revision()
        with session.lock:
            superseded = write_order_superseded(session, role, write_stamp)
            if not superseded:
                session.data[role] = {
                    "rev": revision,
                    "filename": file.filename,
                    "format": fmt,
                    "df": df,
                    "rows": len(df),
                    "columns": list(df.columns),
                    "needs_mapping": needs_mapping,
                    "vcf_header_lines": df.attrs.get("vcf_header_lines"),
                }
                record_write_committed(session, role, write_stamp)
        if superseded:
            raise _revision_conflict(
                f"This {role} upload was superseded by a newer upload or clear "
                "from another tab of this browser session; nothing was stored.",
                [role],
            )

        return {
            "status": "success",
            "role": role,
            "revision": revision,
            "filename": file.filename,
            "format": fmt,
            "total_rows": len(df),
            "columns": list(df.columns),
            "needs_mapping": needs_mapping,
            "preview": _clean_df_for_json(df, 50),
        }
    except HTTPException:
        raise
    except Exception as exc:
        # User-input failures produce a clear, bounded error; server-side
        # paths are scrubbed so they are never echoed to the client.
        detail = str(exc).replace(str(temp_path), "the uploaded file")
        detail = detail.replace(str(temp_dir), "the uploaded file")
        raise HTTPException(status_code=400, detail=detail)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


class DatasetClearRequest(BaseModel):
    role: str
    # The revision the client means to discard. When the stored dataset is a
    # different revision (another tab replaced it), nothing is cleared and 409
    # is returned, so one tab cannot wipe another's upload. When a dataset is
    # stored but no revision is named, 428 is returned: a removal must name
    # the revision it owns (issue #51), so it can never silently fall back to
    # discarding whatever is currently stored.
    revision: Optional[str] = Field(None, max_length=_REVISION_MAX_LENGTH)


@app.post("/api/dataset/clear")
def clear_dataset(req: DatasetClearRequest, session: Session = Depends(get_session)):
    """Discards one role's stored dataset and any result derived from it.

    The declared coordinate system is baked into the parsed table at upload
    time (for known formats) or at mapping time (for custom tables); changing
    the declaration afterwards must invalidate the stored table, not be
    silently ignored (review finding N2). The React frontend calls this when
    the user changes the coordinate-system selector of an already-loaded
    side, which forces a re-upload under the new declaration.

    Revision contract (release-gate finding F1; issue #51), checked under the
    session lock together with the removal:

    * nothing stored and no revision named -> 200 no-op (a state removal is
      not a write, so it allocates no session, finding N4);
    * a dataset stored and no revision named -> 428: the client must state
      which revision it owns, so a clear can never silently discard a newer
      dataset another tab stored (the unknown-outcome network path);
    * a dataset stored and a matching revision named -> cleared;
    * a dataset stored and a stale/incorrect revision named -> 409, leaving
      the stored dataset untouched.

    A rejected clear (409/428) commits nothing and does not advance the
    write-order high-water mark, so it cannot make an in-flight upload look
    superseded. A no-op clear (nothing stored for the side, even with a named
    revision) removes nothing and likewise records nothing, so it cannot
    supersede an in-flight upload either (issue #64). A successful clear binds
    only the named revision, so a newer upload from any tab survives it.
    """
    if req.role not in WRITE_ROLES:
        raise HTTPException(status_code=400, detail="Role must be 'query' or 'annot'")

    # Arrival-order stamp (issue #55): a clear that started before a newer
    # upload/clear committed must not delete that newer dataset, even when it
    # names no revision to compare.
    write_stamp = reserve_write_order(session, req.role)
    with session.lock:
        if write_order_superseded(session, req.role, write_stamp):
            raise _revision_conflict(
                f"Not cleared: a newer {req.role} dataset was stored while this "
                "clear was in flight (another tab of this browser session).",
                [req.role],
            )
        entry = session.data.get(req.role)
        if entry is not None and req.revision is None:
            # State exists but the request does not say which revision it owns:
            # never fall back to discarding whatever is stored (issue #51).
            raise _revision_required(f"revision for the stored {req.role} dataset is")
        if entry is not None and req.revision != entry.get("rev"):
            raise _revision_conflict(
                f"Not cleared: the stored {req.role} dataset is a newer revision "
                "(replaced in another tab of this browser session).",
                [req.role],
            )
        was_loaded = entry is not None
        if was_loaded:
            session.data.pop(req.role, None)
            # The removal is itself a committed write for ordering purposes, so
            # an older in-flight upload cannot resurrect a just-cleared side.
            # A no-op clear removed nothing and must not advance the mark, or
            # it would strand an in-flight upload that arrived earlier (#64).
            record_write_committed(session, req.role, write_stamp)
        # A result derived from the discarded dataset is stale the moment it
        # is discarded (finding F5). A result derived from any other revision
        # (or side) is left alone.
        result = session.data.get("result")
        if result is not None and entry is not None and result.get(f"{req.role}_rev") == entry.get("rev"):
            session.data.pop("result", None)
    return {"status": "success", "cleared": req.role, "was_loaded": was_loaded}


# ---------------------------------------------------------------------------
# Custom chromosome registries (M2.2b)
#
# A custom chromosome mapping is a source of chromosome identity, not a
# genome assembly (SPEC 5.1.1). It is session-scoped: it is never
# persisted, never shared between sessions and never written to the bundled
# registry data. The registry lifecycle (resource accounting, admission,
# write ordering, leases, expiry cleanup) is the M2.2a foundation, reused
# unchanged; this layer only maps it onto HTTP.
# ---------------------------------------------------------------------------


@app.post("/api/registry")
async def upload_registry(
    request: Request,
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
):
    """Uploads and validates a custom chromosome mapping for this session.

    The mapping must be a UTF-8 TSV with the header
    ``assembly<TAB>ucsc<TAB>ensembl<TAB>genbank<TAB>refseq``. It is
    validated structurally (never repaired) and admitted against the
    custom-mapping resource budget.

    The response carries the mapping's metadata -- its revision, content
    digest, display name and sequence count -- and never its content. An
    identical upload reuses the committed revision without parsing again
    (``reused`` is then true); a different mapping replaces the session's
    registry, which invalidates every result derived from the previous
    content.
    """
    return await api_registry.upload_custom_registry(
        request,
        file,
        session,
        lifecycle=registry_lifecycle,
        materialize=_materialize_session,
        parse_limiter=_parse_limiter,
        release_session=_release_failed_session,
    )


@app.get("/api/registry")
def get_registry(session: Session = Depends(get_session)):
    """Returns the current session's custom chromosome mapping metadata.

    ``registry`` is null when the session has no custom mapping. The
    mapping's content is never returned. A read allocates no session.
    """
    return api_registry.current_registry(
        session, lifecycle=registry_lifecycle)


@app.delete("/api/registry")
def delete_registry(
    registry_rev: Optional[str] = Query(None, max_length=_REVISION_MAX_LENGTH),
    session: Session = Depends(get_session),
):
    """Discards the session's custom chromosome mapping.

    The revision the client owns must be named, exactly like a dataset
    clear: a stored mapping without a named revision is refused with 428
    and a stale revision with 409, and neither removes anything. Clearing
    invalidates every result derived from the discarded mapping.
    """
    return api_registry.clear_custom_registry(
        session, lifecycle=registry_lifecycle, registry_rev=registry_rev)


class ColumnMappingRequest(BaseModel):
    chr_col: str
    start_col: str
    # ``None`` marks a single-position file: each row becomes a one-base
    # interval in the declared coordinate system (mirrors the Streamlit
    # "None (single positions)" choice).
    end_col: Optional[str] = None
    strand_col: Optional[str] = None
    coord_system: str = "0-based"
    # Revision of the uploaded (unmapped) query this mapping is for.
    query_rev: Optional[str] = Field(None, max_length=_REVISION_MAX_LENGTH)


def _declared_coordinate_system(option: Optional[str]) -> str:
    """UI coordinate-system selector -> explicit system.

    Only an explicit ``1-based`` declaration selects 1-based; everything else
    (including ``Auto-detect``) defaults to ``0-based``, exactly as the
    Streamlit app resolves it for custom files.
    """
    if option and option.startswith("1-based"):
        return "1-based"
    return "0-based"


@app.post("/api/apply-mapping")
def apply_mapping(req: ColumnMappingRequest, session: Session = Depends(get_session)):
    """Applies custom column mappings to a delimited coordinate file.

    Uses the same core building blocks as the Streamlit app
    (``CustomParser.map_columns`` + ``normalize_intervals``): chromosome,
    start, end (or single position) and optional strand are selected from the
    user's columns; every other column is preserved as metadata.

    A successful mapping is a write to the ``query`` side, so it takes part in
    the same arrival-order contract as upload, sample load and clear (issue
    #60): a stamp is reserved before the (possibly slow) column mapping, and
    the mapped table commits only if no later-started write to ``query`` has
    already committed. An upload that arrived earlier but finishes parsing
    later is then refused (409) instead of silently overwriting the mapped
    table. A failed or superseded mapping records nothing, so it does not
    advance the committed high-water mark.
    """
    # Arrival-order stamp (issue #60): reserve before the mapping work so this
    # mapping outranks any write that arrives afterwards, and any write that
    # arrived earlier must see this stamp once it commits.
    write_stamp = reserve_write_order(session, "query")
    with session.lock:
        entry = session.data.get("query")
    if entry is None:
        if req.query_rev:
            raise _revision_conflict(
                "The query file this mapping is for is no longer loaded (cleared "
                "or replaced in another tab of this browser session, or the "
                "session expired). Re-upload it.",
                ["query"],
            )
        raise HTTPException(status_code=400, detail="No query dataset loaded")
    if not req.query_rev:
        raise _revision_required("query_rev is")
    if entry.get("rev") != req.query_rev:
        raise _revision_conflict(
            "The query dataset was replaced in another tab of this browser "
            "session; this mapping was not applied. Re-upload the query file.",
            ["query"],
        )
    raw_df = entry["df"]
    columns = list(raw_df.columns)
    end_col = req.end_col or None
    strand_col = req.strand_col or None

    requested = [("chr_col", req.chr_col), ("start_col", req.start_col)]
    if end_col is not None:
        requested.append(("end_col", end_col))
    if strand_col is not None:
        requested.append(("strand_col", strand_col))
    for field_name, column in requested:
        if column not in columns:
            raise HTTPException(
                status_code=400,
                detail=f"{field_name} {column!r} is not a column of the query file",
            )

    system = _declared_coordinate_system(req.coord_system)
    unmapped_cols = [
        c for c in columns
        if c not in (req.chr_col, req.start_col, end_col, strand_col)
    ]

    try:
        mapped_df = CustomParser.map_columns(
            raw_df, req.chr_col, req.start_col, end_col, unmapped_cols
        )
        if strand_col is not None:
            mapped_df["strand"] = raw_df[strand_col]
        if end_col is None:
            # A single position is exactly one base in the declared source
            # system (see the Streamlit mapping UI for the rationale).
            start_numeric = pd.to_numeric(mapped_df["start"], errors="coerce")
            mapped_df["end"] = (
                start_numeric if system == "1-based" else start_numeric + 1
            )
        mapped_df = normalize_intervals(mapped_df, coordinate_system=system)
    except (CanonicalSchemaError, ValueError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=f"Column mapping failed: {exc}")

    revision = new_revision()
    with session.lock:
        if session.data.get("query") is not entry:
            # Cleared or re-uploaded while this mapping ran (e.g. the
            # coordinate declaration changed, here or in another tab): never
            # write the superseded table back (finding N2-R).
            raise _revision_conflict(
                "The query dataset changed while the mapping was applied; "
                "re-upload it and map again.",
                ["query"],
            )
        if write_order_superseded(session, "query", write_stamp):
            # A later-started write to this side (upload, sample load, clear or
            # another mapping) committed while this mapping ran: it outranks
            # this older mapping by arrival order (issue #60), so the mapped
            # table is refused rather than resurrected.
            raise _revision_conflict(
                "The query dataset changed while the mapping was applied; "
                "re-upload it and map again.",
                ["query"],
            )
        session.data["query"] = {
            **entry,
            "rev": revision,
            "df": mapped_df,
            "needs_mapping": False,
            "columns": list(mapped_df.columns),
            "rows": len(mapped_df),
        }
        # Record only after the mapped table is stored, so a failed mapping or
        # one rejected above never advances the committed high-water mark.
        record_write_committed(session, "query", write_stamp)
    return {
        "status": "success",
        "revision": revision,
        "total_rows": len(mapped_df),
        "columns": list(mapped_df.columns),
        "preview": _clean_df_for_json(mapped_df, 50),
    }


class ExecutionRequest(BaseModel):
    engine: str = "bedtools"
    mode: str = "overlap"
    join: str = "left"
    feature_types: List[str] = ["gene"]
    use_strand: bool = False
    min_overlap: float = 0.0
    assembly: Optional[str] = None
    chr_naming: Optional[str] = None
    # Revisions of the datasets the client displays and means to run on.
    query_rev: Optional[str] = Field(None, max_length=_REVISION_MAX_LENGTH)
    annot_rev: Optional[str] = Field(None, max_length=_REVISION_MAX_LENGTH)
    # Revision of the session's custom chromosome mapping, when the run
    # normalizes chromosome names with a custom mapping instead of a bundled
    # genome assembly. Naming it binds the run to exactly that mapping (and
    # only that mapping).
    registry_rev: Optional[str] = Field(None, max_length=_REVISION_MAX_LENGTH)


@app.post("/api/execute")
def execute_annotation(req: ExecutionRequest, session: Session = Depends(get_session)):
    """Executes the genomic interval annotation pipeline.

    HTTP translation only: the single scientific workflow lives in the shared
    ``streamlit_app.core.execution`` service (the same one the Streamlit GUI
    uses). This endpoint maps the request onto that service and serializes the
    outcome; it contains no scientific logic of its own.

    Chromosome source (SPEC 5.1.1): a run normalizes chromosome names with
    exactly one source -- the session's custom mapping (``registry_rev``) or
    a bundled genome assembly (``assembly``) -- or with none at all, when
    the names are kept as provided. Naming both is refused, and a run never
    mixes the two sources. A custom mapping is bound by revision: the run
    needs the named revision to be the session's current one, and the
    registry's identity is checked again before the result is stored, so a
    mapping that was replaced or cleared during the run discards the result
    instead of storing a stale one.
    """
    claimed = {"query": req.query_rev, "annot": req.annot_rev}
    with session.lock:
        stored = {"query": session.data.get("query"), "annot": session.data.get("annot")}
    stale = [role for role in ("query", "annot")
             if claimed[role] and (stored[role] is None or stored[role].get("rev") != claimed[role])]
    if not stale and any(stored[r] is None and not claimed[r] for r in ("query", "annot")):
        raise HTTPException(status_code=400, detail="Both query and annotation datasets must be loaded")
    if not stale and not all(claimed.values()):
        raise _revision_required("query_rev and annot_rev are")
    if stale:
        names = " and ".join("annotation" if r == "annot" else r for r in stale)
        plural = len(stale) > 1
        raise _revision_conflict(
            f"The {names} {'datasets' if plural else 'dataset'} shown in this tab "
            f"{'are' if plural else 'is'} no longer loaded in this browser session "
            "(replaced or cleared in another tab, or the session expired). "
            f"Nothing was run. Re-upload {'them' if plural else 'it'} in this tab.",
            stale,
        )
    # A run normalizes chromosome names with exactly one source. Naming
    # both a custom mapping and a bundled assembly is refused; a run that
    # keeps the names as provided normalizes nothing and therefore has no
    # source to mix.
    normalizing = req.chr_naming is not None
    if normalizing and req.registry_rev is not None and req.assembly is not None:
        # One run, one chromosome source: a custom mapping and a bundled
        # assembly are never combined.
        raise HTTPException(
            status_code=400,
            detail={
                "code": "registry_source_conflict",
                "message": (
                    "Choose one chromosome source for this run: a custom "
                    "chromosome mapping (registry_rev) or a bundled genome "
                    "assembly (assembly), not both."
                ),
                "stale": [],
            },
        )
    query, annot = stored["query"], stored["annot"]

    # A custom mapping is bound by revision and leased for the duration of
    # the run, so its accounting survives a concurrent replacement. The run
    # itself happens outside the session lock.
    binding = None
    registry = None
    if normalizing and req.registry_rev is not None:
        binding = api_registry.bind_custom_registry(
            registry_lifecycle, session.token, req.registry_rev)
        registry = binding.registry

    request = AnnotationRequest(
        query=query["df"],
        annotation=annot["df"],
        annotation_format=annot.get("format"),
        engine=req.engine,
        mode=req.mode,
        join=req.join,
        use_strand=req.use_strand,
        min_overlap=req.min_overlap,
        feature_types=tuple(req.feature_types or ()),
        chr_naming=req.chr_naming,
        assembly=req.assembly,
        registry=registry,
        coord_vcf_header_lines=query.get("vcf_header_lines"),
    )

    try:
        outcome = execute_annotation_core(request)
    except AnnotationExecutionError as exc:
        # Backend/canonicalization failure is propagated explicitly, never
        # reported as an empty result.
        raise HTTPException(status_code=500, detail=exc.message)
    except AnnotationError as exc:
        raise HTTPException(status_code=400, detail=exc.message)
    finally:
        # Every failure path releases the lease, so a failed run never keeps
        # a registry's accounting alive.
        if binding is not None:
            binding.release()

    result_df = outcome.result_df

    query_count = len(outcome.coord_df)
    matched_rows = int(result_df["has_overlap"].sum()) if "has_overlap" in result_df.columns else len(result_df)
    unmatched_rows = len(result_df) - matched_rows
    # Coverage is query-row based (distinct original query rows with at least
    # one match), never a ratio of result rows to query rows: a single query
    # matching many annotations is one matched query, so the invariant 0..100
    # always holds regardless of join direction.
    matched_queries = int(outcome.matched_query_count)
    unmatched_queries = max(0, query_count - matched_queries)
    match_rate = (matched_queries / max(1, query_count)) * 100

    # Store result in this session only. The scientific report fields below
    # are ones the previous response contract could not carry; they are kept
    # for the results/export endpoints and surfaced to the client.
    result_rev = new_revision()
    # Provenance of the chromosome source this run used: the custom mapping
    # it was bound to, the bundled assembly it normalized with, or nothing at
    # all (names kept as provided). A custom mapping has no assembly
    # identity (SPEC 5.1.1 §7).
    if binding is not None:
        registry_provenance = binding.provenance()
    elif outcome.chromosome_normalization is not None:
        registry_provenance = api_registry.bundled_registry_payload(
            outcome.chromosome_normalization.assembly_id,
            outcome.chromosome_normalization.registry_name,
        )
    else:
        registry_provenance = api_registry.no_registry_payload()
    result_entry = {
        "rev": result_rev,
        "query_rev": query["rev"],
        "annot_rev": annot["rev"],
        "registry": registry_provenance,
        "df": result_df,
        "coord_format": query.get("format"),
        "vcf_header_lines": outcome.vcf_header_lines,
        "vcf_contig_renames": dict(outcome.vcf_contig_renames),
        "chromosome_normalization": (
            outcome.chromosome_normalization.as_dict()
            if outcome.chromosome_normalization is not None
            else None
        ),
        "warnings": [warning.as_dict() for warning in outcome.warnings],
        "feature_filter": (
            outcome.feature_filter.as_dict()
            if outcome.feature_filter is not None
            else None
        ),
        "elapsed": outcome.elapsed_seconds,
        "join": outcome.join,
        "mode": outcome.mode,
    }
    with session.lock:
        # The engine ran outside the lock; commit only if neither dataset was
        # replaced meanwhile (e.g. another tab re-uploaded during the run).
        moved = [role for role, entry in (("query", query), ("annot", annot))
                 if session.data.get(role) is not entry]
        if moved:
            raise _revision_conflict(
                "The datasets changed in another tab of this browser session "
                "while this run was executing; its result was discarded. "
                "Re-upload and run again.",
                moved,
            )
        if binding is not None and not api_registry.binding_is_current(
            registry_lifecycle, binding
        ):
            # The custom mapping was replaced or cleared in another tab
            # while this run was executing: the result belongs to a mapping
            # this session no longer uses, so it is discarded, not stored.
            raise _revision_conflict(
                "The custom chromosome mapping was replaced or cleared in "
                "another tab of this browser session while this run was "
                "executing; its result was discarded. Upload the mapping "
                "again and run again.",
                ["registry"],
            )
        session.data["result"] = result_entry

    # Generate Chart Data
    chr_dist = []
    if "coord_chr" in result_df.columns:
        counts = result_df["coord_chr"].value_counts().head(25)
        chr_dist = [{"chromosome": str(k), "intervals": int(v)} for k, v in counts.items()]

    feature_dist = []
    if "annot_feature" in result_df.columns and result_df["annot_feature"].notna().any():
        f_counts = result_df["annot_feature"].dropna().value_counts().head(10)
        feature_dist = [{"feature": str(k), "count": int(v)} for k, v in f_counts.items()]

    distance_dist = []
    if req.mode == "closest" and "distance" in result_df.columns:
        valid_d = result_df["distance"].dropna()
        if not valid_d.empty:
            hist, bin_edges = pd.cut(valid_d, bins=15, retbins=True)
            dist_counts = hist.value_counts().sort_index()
            distance_dist = [
                {"range": f"{int(iv.left):,} - {int(iv.right):,}", "count": int(c)}
                for iv, c in dist_counts.items()
            ]

    return {
        "status": "success",
        "result_revision": result_rev,
        "query_revision": query["rev"],
        "annot_revision": annot["rev"],
        # Which chromosome source this run used: the custom mapping it was
        # bound to (revision, digest, name, sequence count), the bundled
        # assembly it normalized with, or nothing (names kept as provided).
        "registry": registry_provenance,
        "stats": {
            "query_count": query_count,
            "result_count": len(result_df),
            "matched_count": matched_rows,
            "unmatched_count": unmatched_rows,
            "matched_query_count": matched_queries,
            "unmatched_query_count": unmatched_queries,
            "match_rate": round(match_rate, 2),
            "elapsed_seconds": round(outcome.elapsed_seconds, 4),
            "engine": outcome.engine,
            "mode": outcome.mode,
            "join": outcome.join,
        },
        "charts": {
            "chromosome_distribution": chr_dist,
            "feature_distribution": feature_dist,
            "distance_distribution": distance_dist,
            "match_ratio": [
                {"name": "Matched", "value": matched_queries},
                {"name": "Unmatched", "value": unmatched_queries},
            ],
        },
        # Scientific report fields the previous response contract could not
        # carry (previously discarded); exposed additively so no run
        # information is lost. ``chromosome_normalization`` is null when
        # names were kept as provided.
        "warnings": [warning.as_dict() for warning in outcome.warnings],
        "chromosome_normalization": (
            outcome.chromosome_normalization.as_dict()
            if outcome.chromosome_normalization is not None
            else None
        ),
        "feature_filter": (
            outcome.feature_filter.as_dict()
            if outcome.feature_filter is not None
            else None
        ),
        # Gene/feature frequency table for the results gene-list panel
        # (restored from the original Streamlit app; review finding F4).
        "gene_list": _gene_list_payload(result_df),
        "columns": list(result_df.columns),
        "total_rows": len(result_df),
        "preview": _clean_df_for_json(result_df, 100),
    }


@app.get("/api/results/data")
def get_results_data(
    filter_type: str = "all",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=MAX_PAGE_SIZE),
    result_rev: Optional[str] = Query(None, max_length=_REVISION_MAX_LENGTH),
    session: Session = Depends(get_session),
):
    """Fetches paginated results with filter support (all, matched, unmatched)."""
    df = _bound_result(session, result_rev, "No execution results available")["df"]
    if filter_type == "matched" and "has_overlap" in df.columns:
        filtered = df[df["has_overlap"] == True]
    elif filter_type == "unmatched" and "has_overlap" in df.columns:
        filtered = df[df["has_overlap"] == False]
    else:
        filtered = df

    start_idx = (page - 1) * page_size
    end_idx = start_idx + page_size
    sliced = filtered.iloc[start_idx:end_idx]

    return {
        "total_rows": len(filtered),
        "page": page,
        "page_size": page_size,
        "total_pages": (len(filtered) + page_size - 1) // page_size,
        "rows": _clean_df_for_json(sliced, page_size),
    }


def _gene_list_payload(df: pd.DataFrame) -> Dict[str, Any]:
    """Gene/feature frequency payload for the results gene-list panel.

    ``genes`` is the sorted, placeholder-free list of distinct names (the
    input for external enrichment tools); ``top10`` feeds the bar chart and
    keeps the original result's row counts.
    """
    gene_col = _find_gene_column(df)
    if gene_col is None:
        return {"gene_column": None, "genes": [], "top10": []}

    values = df[gene_col].dropna().astype(str)
    genes = sorted({value for value in values if value not in _GENE_PLACEHOLDERS})
    counts = df[gene_col].dropna().value_counts().head(10)
    return {
        "gene_column": gene_col,
        "genes": genes,
        "top10": [{"gene": str(name), "count": int(count)} for name, count in counts.items()],
    }


@app.get("/api/results/gene-list")
def get_gene_list(
    result_rev: Optional[str] = Query(None, max_length=_REVISION_MAX_LENGTH),
    session: Session = Depends(get_session),
):
    """Frequency table of the matched annotation gene/feature names.

    Restores the "Charts and gene list" panel of the original Streamlit app
    (top-10 gene chart and gene-list export for external enrichment tools
    such as g:Profiler/Enrichr/DAVID/STRING). This is a frequency table over
    the existing result; no enrichment is computed here.
    """
    result = _bound_result(session, result_rev, "No execution results available")
    return _gene_list_payload(result["df"])


@app.get("/api/export/{fmt}")
def export_results(
    fmt: str,
    filter_type: str = "all",
    result_rev: Optional[str] = Query(None, max_length=_REVISION_MAX_LENGTH),
    session: Session = Depends(get_session),
):
    """Downloads results in CSV, TSV, Excel, or VCF format."""
    res = _bound_result(session, result_rev, "No results found to export")
    df = res["df"]
    if filter_type == "matched" and "has_overlap" in df.columns:
        export_df = df[df["has_overlap"] == True]
    elif filter_type == "unmatched" and "has_overlap" in df.columns:
        export_df = df[df["has_overlap"] == False]
    else:
        export_df = df

    if fmt == "csv":
        csv_data = export_df.to_csv(index=False)
        return Response(
            content=csv_data,
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=annotated_intervals.csv"},
        )
    elif fmt == "tsv":
        tsv_data = export_df.to_csv(index=False, sep="\t")
        return Response(
            content=tsv_data,
            media_type="text/tab-separated-values",
            headers={"Content-Disposition": "attachment; filename=annotated_intervals.tsv"},
        )
    elif fmt == "xlsx":
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            export_df.to_excel(writer, index=False, sheet_name="Annotated")
        return Response(
            content=buf.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=annotated_intervals.xlsx"},
        )
    elif fmt == "vcf":
        # VCF export is only meaningful for VCF query input: the exporter
        # fabricates records from canonical intervals, so REF/ALT would be
        # synthetic placeholders for BED/GFF/CSV input. The released
        # Streamlit app gated this on ``coord_format == "vcf"``; enforce the
        # same rule at the HTTP boundary, independently of the frontend.
        if res.get("coord_format") != "vcf":
            raise HTTPException(
                status_code=400,
                detail=(
                    "VCF export is only available when the query input is a "
                    "VCF file; this result was produced from "
                    f"{res.get('coord_format') or 'an unknown'} input. Export "
                    "as CSV, TSV or Excel instead."
                ),
            )
        try:
            vcf_str = build_annotated_vcf(
                export_df,
                original_header_lines=res.get("vcf_header_lines"),
                contig_renames=res.get("vcf_contig_renames"),
            )
        except ChromosomeContigCollisionError:
            raise HTTPException(
                status_code=409,
                detail=(
                    "VCF export unavailable: some normalized chromosome "
                    "names share contig metadata that conflicts. Choose a "
                    "different source assembly for this input."
                ),
            )
        except VCFExportError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        return Response(
            content=vcf_str,
            media_type="text/plain",
            headers={"Content-Disposition": "attachment; filename=annotated_variants.vcf"},
        )
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported format {fmt}")


# ---------------------------------------------------------------------------
# Mount Built Frontend Static Files (if dist exists)
# ---------------------------------------------------------------------------
frontend_dist = Path(__file__).parent.parent / "frontend" / "dist"
if frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")
