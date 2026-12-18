"""Golden-baseline recording/comparison helpers for the parity harness.

Volatile fields (explicitly pinned/normalized)
----------------------------------------------
The baseline stores the pre-refactor server's observable behavior and the
refactored server must match it exactly.  Only the following fields are
volatile and are normalized by :func:`normalize_volatile`:

* server-issued opaque revisions: the JSON keys ``revision``,
  ``query_revision``, ``annot_revision`` and ``result_revision`` (also when
  nested, e.g. inside ``registry`` or ``query``/``annot`` payloads) are
  replaced with ``"<revision>"``;
* execution wall time: the JSON key ``elapsed_seconds`` is replaced with
  ``"<elapsed_seconds>"``.

Everything else in response bodies and status codes is compared exactly.
Export bytes: CSV/TSV/VCF are compared byte-for-byte through their exact
UTF-8 text; VCF ``##date`` is pinned via ``SOURCE_DATE_EPOCH`` (2020-01-01
UTC -> ``20200101``) because :func:`core.vcf_export.deterministic_date_stamp`
honors that variable.  XLSX embeds zip/openpyxl timestamps and is compared
semantically as (sheet names, header row, data values) using openpyxl.
HTTP headers (including ``Content-Disposition`` and media types) are
presentation-only per ADR 0003 and are not part of the baseline.
"""

from __future__ import annotations

import difflib
import io
import json
import math
from pathlib import Path
from typing import Any, Dict, Optional

from openpyxl import load_workbook

BASELINE_DIR = Path(__file__).resolve().parent / "baseline"
BASELINE_SCHEMA_VERSION = 1
RECORD_ENV_VAR = "ANNOTATER_INTERFACE_PARITY_RECORD"

VOLATILE_KEYS = (
    "revision",
    "query_revision",
    "annot_revision",
    "result_revision",
    "elapsed_seconds",
)


def normalize_volatile(value: Any) -> Any:
    """Return a deep copy with only the documented volatile fields pinned."""
    if isinstance(value, dict):
        normalized = {}
        for key, item in value.items():
            if key in ("revision", "query_revision", "annot_revision", "result_revision"):
                # Preserve None (e.g. bundled/no registry provenance) so a
                # refactor cannot hide a null-vs-revision change.
                normalized[key] = "<revision>" if isinstance(item, str) else item
            elif key == "elapsed_seconds":
                normalized[key] = (
                    "<elapsed_seconds>"
                    if isinstance(item, (int, float)) and not isinstance(item, bool)
                    else item
                )
            else:
                normalized[key] = normalize_volatile(item)
        return normalized
    if isinstance(value, list):
        return [normalize_volatile(item) for item in value]
    if isinstance(value, tuple):
        return [normalize_volatile(item) for item in value]
    return value


def normalize_response(response) -> Dict[str, Any]:
    """Status + parity-normalized body of a JSON API response."""
    try:
        body = response.json()
    except ValueError:
        return {
            "status": response.status_code,
            "text": response.text,
        }
    return {
        "status": response.status_code,
        "body": normalize_volatile(body),
    }


def _xlsx_cell(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        if value.is_integer():
            return int(value)
        return value
    if isinstance(value, str):
        return value
    return str(value)


def xlsx_semantics(content: bytes) -> Dict[str, Any]:
    """Semantic content of an XLSX workbook (sheet names + header + rows)."""
    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        sheet_names = list(workbook.sheetnames)
        sheet = workbook[sheet_names[0]]
        rows = [
            [_xlsx_cell(cell) for cell in row]
            for row in sheet.iter_rows(values_only=True)
        ]
    finally:
        workbook.close()
    header = rows[0] if rows else []
    data = rows[1:] if len(rows) > 1 else []
    return {
        "sheet_names": sheet_names,
        "header": header,
        "rows": data,
    }


def normalize_export(response, fmt: str) -> Dict[str, Any]:
    """Normalized export observation for one format."""
    if response.status_code == 200:
        if fmt == "xlsx":
            return {
                "status": 200,
                "xlsx": xlsx_semantics(response.content),
            }
        return {
            "status": 200,
            "text": response.content.decode("utf-8"),
        }
    try:
        body = response.json()
    except ValueError:
        body = response.text
    return {
        "status": response.status_code,
        "body": normalize_volatile(body),
    }


def baseline_path(section: str) -> Path:
    return BASELINE_DIR / f"{section}.json"


class BaselineRecorder:
    """Records (in record mode) or compares (normal mode) golden observations."""

    def __init__(self, *, recording: bool, directory: Optional[Path] = None):
        self.recording = recording
        self.directory = directory or BASELINE_DIR
        self._recorded: Dict[str, Dict[str, Any]] = {}
        self._loaded: Dict[str, Dict[str, Any]] = {}

    def _path(self, section: str) -> Path:
        if self.directory == BASELINE_DIR:
            return baseline_path(section)
        return self.directory / f"{section}.json"

    def _load(self, section: str) -> Dict[str, Any]:
        if section not in self._loaded:
            path = self._path(section)
            if not path.exists():
                raise AssertionError(
                    f"Missing golden baseline {path}. Re-record with "
                    f"{RECORD_ENV_VAR}=1."
                )
            self._loaded[section] = json.loads(path.read_text("utf-8"))
        return self._loaded[section]

    def check(self, section: str, case_id: str, observation: Dict[str, Any]) -> None:
        """Record or assert one case observation against its golden baseline."""
        if self.recording:
            self._recorded.setdefault(section, {})[case_id] = observation
            return
        cases = self._load(section).get("cases", {})
        if case_id not in cases:
            raise AssertionError(
                f"Missing golden baseline case {section}/{case_id}. Re-record "
                f"with {RECORD_ENV_VAR}=1."
            )
        expected = cases[case_id]
        if observation != expected:
            expected_text = json.dumps(expected, indent=2, sort_keys=True)
            actual_text = json.dumps(observation, indent=2, sort_keys=True)
            diff = "\n".join(
                difflib.unified_diff(
                    expected_text.splitlines(),
                    actual_text.splitlines(),
                    fromfile=f"baseline/{section}/{case_id}",
                    tofile=f"actual/{section}/{case_id}",
                    lineterm="",
                )
            )
            raise AssertionError(
                f"Golden baseline mismatch for {section}/{case_id}:\n{diff}"
            )

    def write(self) -> None:
        if not self.recording:
            return
        self.directory.mkdir(parents=True, exist_ok=True)
        for section, cases in sorted(self._recorded.items()):
            payload = {
                "schema": BASELINE_SCHEMA_VERSION,
                "volatile_fields": list(VOLATILE_KEYS),
                "cases": {case_id: cases[case_id] for case_id in sorted(cases)},
            }
            text = json.dumps(
                payload,
                indent=2,
                sort_keys=True,
                ensure_ascii=False,
                allow_nan=False,
            )
            self._path(section).write_text(text + "\n", encoding="utf-8")
