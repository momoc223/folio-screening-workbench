import pytest

from screener.datasets import ensure_demo
from screener.providers.local import LocalProvider


@pytest.fixture
def provider(tmp_path):
    p = LocalProvider(tmp_path)
    ensure_demo(p)
    return p
