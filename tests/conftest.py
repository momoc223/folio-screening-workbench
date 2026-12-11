import pytest

from screener.datasets import ensure_demo
from screener.providers.local import LocalProvider


@pytest.fixture
def provider(tmp_path):
    p = LocalProvider(tmp_path)
    ensure_demo(p)
    return p


from contextlib import contextmanager

from fastapi.testclient import TestClient

from screener.review.accounts import add_user
from screener.storage import Store
from screener.web.app import create_app


@contextmanager
def signed_client(provider, role="Analyst", username="tester"):
    with TestClient(create_app(provider)) as client:
        with Store(provider.directory).connect(write=True) as db:
            add_user(db, "Test fixture", username, role, "test-password-long")
        assert (
            client.post(
                "/login",
                data={"username": username, "password": "test-password-long"},
                follow_redirects=False,
            ).status_code
            == 303
        )
        yield client


@pytest.fixture(autouse=True)
def isolated_postgres_schema(monkeypatch):
    import os
    if os.getenv("FOLIO_TEST_POSTGRES") != "1":
        yield
        return
    import uuid
    import psycopg
    from psycopg import sql
    name="test_"+uuid.uuid4().hex
    with psycopg.connect(os.getenv("FOLIO_DATABASE_DSN",""),autocommit=True) as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(name)))
        monkeypatch.setenv("PGOPTIONS",f"-c search_path={name}")
        monkeypatch.setenv("FOLIO_DATABASE_BACKEND","postgres")
        try:
            yield
        finally:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(name)))
