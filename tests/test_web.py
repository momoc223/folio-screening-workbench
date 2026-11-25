from fastapi.testclient import TestClient

from screener.web.app import create_app


def test_analyst_and_api_share_evidence(provider):
    with TestClient(create_app(provider)) as client:
        q = {"name": "محمد ولد النوري", "kind": "Person"}
        hit = client.post("/api/v1/search", json=q).json()["matches"][0]
        page = client.post("/search", data=q)
        assert (
            page.status_code == 200
            and hit["alias"] in page.text
            and "Show match explanation" in page.text
        )
        assert page.headers["Cache-Control"] == "no-store"
        assert client.get("/api/v1/dataset").json()["demo"]
        assert client.get("/coverage").status_code == 200
        assert client.get("/health").json()["status"] == "ok"
        assert "/api/v1/search" in client.get("/openapi.json").json()["paths"]


def test_invalid_forms_and_empty_result(provider):
    with TestClient(create_app(provider)) as client:
        assert (
            client.post(
                "/search", data={"name": "Example", "dob": "2025-13"}
            ).status_code
            == 422
        )
        assert client.post("/api/v1/search", json={"name": " "}).status_code == 422
        assert (
            "0 potential matches"
            in client.post("/search", data={"name": "Unrelated Example"}).text
        )
        assert (
            "<script>alert(1)</script>"
            not in client.post(
                "/search", data={"name": "<script>alert(1)</script>"}
            ).text
        )
