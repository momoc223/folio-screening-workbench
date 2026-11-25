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


def test_field_errors_have_summary_links_and_preserve_input(provider):
    with TestClient(create_app(provider)) as client:
        response = client.post(
            "/search",
            data={"name": "Test name", "dob": "2023-02-30", "country": "Invalidland"},
        )
        assert response.status_code == 422
        for field in ("dob", "country"):
            assert f'href="#{field}"' in response.text
            assert f'aria-describedby="{field}-hint {field}-error"' in response.text
            assert f'id="{field}-error"' in response.text
        assert "There is a problem" in response.text
        assert 'value="Test name"' in response.text


def test_inferred_imo_and_model_level_error_links(provider):
    with TestClient(create_app(provider)) as client:
        payload = {"name": "Another vessel", "kind": "Vessel", "id_value": "9876543"}
        response = client.post("/search", data=payload)
        assert response.status_code == 200 and "Cobalt Meridian" in response.text
        response = client.post("/search", data={**payload, "id_value": "123"})
        assert response.status_code == 422 and 'href="#id_value"' in response.text
        assert 'id="id_value-error"' in response.text


def test_correct_issuer_error_and_refine_without_query_string(provider):
    with TestClient(create_app(provider)) as client:
        response = client.post("/search", data={"name": "Example", "issuer": "MR"})
        assert response.status_code == 422 and 'href="#id_value"' in response.text
        response = client.post(
            "/search/edit", data={"name": "Northglass Dawn", "kind": "Vessel"}
        )
        assert (
            response.status_code == 200 and 'value="Northglass Dawn"' in response.text
        )
        assert not response.url.query
