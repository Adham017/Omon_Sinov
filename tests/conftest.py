import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest

# Postgres bilan sinash: TEST_DATABASE_URL=postgresql://... pytest
# Har bir test alohida 'omon_test' sxemasida, toza bazada ishlaydi.
_PG_URL = os.environ.get("TEST_DATABASE_URL", "")


@pytest.fixture(autouse=True)
def _postgres_test_db(monkeypatch):
    if not _PG_URL:
        yield
        return
    import psycopg
    import models
    with psycopg.connect(_PG_URL, autocommit=True) as c:
        c.execute("DROP SCHEMA IF EXISTS omon_test CASCADE")
        c.execute("CREATE SCHEMA omon_test")
    sep = "&" if "?" in _PG_URL else "?"
    monkeypatch.setattr(models, "DATABASE_URL", _PG_URL + sep + "options=-csearch_path%3Domon_test")
    yield


@pytest.fixture(autouse=True)
def _no_real_google_sheets(monkeypatch):
    """Testlar haqiqiy Google jadvaliga yozmasin (.env da manzil bo'lsa ham)."""
    monkeypatch.setenv("GSHEET_WEBHOOK_URL", "")
    monkeypatch.setenv("GSHEET_SECRET", "")
