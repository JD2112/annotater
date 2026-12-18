"""Shared fixtures for the interface-parity harness (M3.3c).

Each test gets a fresh session store and a pinned VCF date.  In record mode
(``ANNOTATER_INTERFACE_PARITY_RECORD=1``) observations are written to
``tests/interface_parity/baseline/<section>.json`` at session end; normal
runs compare against those committed golden files.
"""

from __future__ import annotations

import os

import pytest
from tests.revision_client import RevisionClient

from streamlit_app import api_server
from streamlit_app.api_server import app
from streamlit_app.api_sessions import SessionStore

from .cases import SOURCE_DATE_EPOCH
from .golden import RECORD_ENV_VAR, BaselineRecorder


@pytest.fixture(autouse=True)
def fresh_store(monkeypatch):
    monkeypatch.setattr(api_server, "store", SessionStore())


@pytest.fixture(autouse=True)
def pinned_vcf_date(monkeypatch):
    # deterministic_date_stamp() reads SOURCE_DATE_EPOCH at call time; this
    # pins VCF ##date to 20200101 (see golden.py).
    monkeypatch.setenv("SOURCE_DATE_EPOCH", SOURCE_DATE_EPOCH)


@pytest.fixture()
def api_client():
    client = RevisionClient(app)
    try:
        yield client
    finally:
        client.close()


@pytest.fixture(scope="session")
def baseline_recorder(request):
    recording = os.environ.get(RECORD_ENV_VAR) == "1"
    recorder = BaselineRecorder(recording=recording)
    yield recorder
    if recording and request.session.testsfailed == 0:
        recorder.write()
