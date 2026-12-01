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
