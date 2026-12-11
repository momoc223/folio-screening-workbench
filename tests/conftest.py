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

    for key in list(os.environ):
        if key.startswith(("FOLIO_OIDC_", "FOLIO_YENTE_")) or key in {
            "FOLIO_SCHEMA_MODE",
            "FOLIO_PUBLIC_ORIGIN",
            "FOLIO_SECURE_COOKIE",
            "FOLIO_BOOTSTRAP_PASSWORD_FILE",
            "OPENSANCTIONS_API_KEY",
            "OPENSANCTIONS_API_KEY_FILE",
            "FOLIO_DB_PASSWORD_FILE",
            "FOLIO_CADDY_PROXY",
            "FOLIO_LSEG_MODE",
            "FOLIO_DJ_MODE",
            "FOLIO_BRIDGER_MODE",
        }:
            monkeypatch.delenv(key)
    if os.getenv("FOLIO_TEST_POSTGRES") != "1":
        monkeypatch.setenv("FOLIO_DATABASE_BACKEND", "sqlite")
        yield
        return
    import uuid
    import psycopg
    from psycopg import sql

    name = "test_" + uuid.uuid4().hex
    with psycopg.connect(os.getenv("FOLIO_DATABASE_DSN", ""), autocommit=True) as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(name)))
        monkeypatch.setenv("PGOPTIONS", f"-c search_path={name}")
        monkeypatch.setenv("FOLIO_DATABASE_BACKEND", "postgres")
        try:
            yield
        finally:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(name)))
