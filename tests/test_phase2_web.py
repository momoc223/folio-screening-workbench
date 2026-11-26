import csv
import io
import time
from html import unescape
from re import search

from fastapi.testclient import TestClient

from screener.web.app import create_app


def test_batch_ui_to_filtered_export(provider):
    with TestClient(create_app(provider)) as client:
        assert client.get("/batches/template/xlsx").content[:2] == b"PK"
        bad = client.post("/batches", files={"file": ("test.xlsx", b"oops")})
        assert bad.status_code == 422
        csv_data = (
            b"Subject,Class\nNorthglass Dawn,Vessel\n=1+1,Person\nInvalid,MissingType"
        )
        response = client.post("/batches", files={"file": ("demo.csv", csv_data)})
        assert "Map columns" in response.text
        path = response.url.path.removesuffix("/mapping")
        preview = client.post(path + "/mapping", data={"name": "0", "kind": "1"})
        assert "2 valid" in preview.text and "1 invalid" in preview.text
        token = unescape(search('name="preview" value="([^"]+)"', preview.text)[1])
        assert (
            client.post(
                path + "/start", data={"appetite": "standard", "preview": token}
            ).status_code
            == 200
        )
        for _ in range(100):
            state = client.get("/api/v1" + path).json()
            if state["status"] == "completed":
                break
            time.sleep(0.04)
        assert state["done"] == 2
        result = client.get(path + "/export/csv?decision=no")
        rows = list(csv.DictReader(io.StringIO(result.content.decode("utf-8-sig"))))
        assert len(rows) == 1 and rows[0]["submitted_name"] == "[text] =1+1"
        assert rows[0]["policy_version"] == "standard-1"
        assert client.get(path + "/rows/2").status_code == 200
        assert client.get(path + "?band=invalid").status_code == 422
        assert client.get("/batches/missing").status_code == 404


def test_admin_writes_and_single_search_policy(provider, monkeypatch):
    monkeypatch.delenv("FOLIO_ADMIN_TOKEN", raising=False)
    with TestClient(create_app(provider)) as client:
        values = {
            "appetite": "standard",
            "Person": "84",
            "Organization": "88",
            "Vessel": "87",
            "reason": "Review thresholds",
        }
        assert client.post("/policies", data=values).status_code == 403
        monkeypatch.setenv("FOLIO_ADMIN_TOKEN", "testing-only")
        monkeypatch.setenv("FOLIO_ADMIN_AUTHOR", "Fictional administrator")
        assert (
            client.post("/policies", data={**values, "token": "incorrect"}).status_code
            == 403
        )
        response = client.post("/policies", data={**values, "token": "testing-only"})
        assert (
            "standard-2 (active)" in response.text
            and "Fictional administrator" in response.text
        )
        assert "testing-only" not in response.text
        query = {"name": "Northglass Dawn", "kind": "Vessel"}
        result = client.post("/api/v1/search", json=query).json()
        assert result["policy"] == "standard-2" and result["threshold"] == 87
        assert (
            client.post("/api/v1/search?appetite=strict", json=query).json()["policy"]
            == "strict-1"
        )
        assert (
            client.post(
                "/policies", headers={"origin": "https://example.invalid"}, data=values
            ).status_code
            == 403
        )


def test_browser_form_with_referrer_suppression(provider):
    with TestClient(create_app(provider)) as client:
        route = "/search"
        assert (
            client.post(
                route,
                data={"name": "Sample"},
                headers={"Origin": "null", "Sec-Fetch-Site": "same-origin"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                route,
                data={"name": "Sample"},
                headers={"Origin": "null", "Sec-Fetch-Site": "cross-site"},
            ).status_code
            == 403
        )


def test_progress_page_reports_committed_rows_while_worker_is_busy(provider, monkeypatch):
    from threading import Event
    from screener.batch import jobs

    second_row = Event()
    finish = Event()
    actual_screen = jobs.screen

    def pause_second(provider, query, policy, **kwargs):
        if query.name == "Second customer":
            second_row.set()
            assert finish.wait(10)
        return actual_screen(provider, query, policy, **kwargs)

    monkeypatch.setattr(jobs, "screen", pause_second)
    with TestClient(create_app(provider)) as client:
        upload = client.post("/batches", files={"file": ("two.csv", b"name\nFirst customer\nSecond customer")})
        path = upload.url.path.removesuffix("/mapping")
        preview = client.post(path+"/mapping", data={"name":"0"})
        mapping = unescape(search('name="preview" value="([^"]+)"', preview.text)[1])
        try:
            client.post(path+"/start", data={"preview":mapping}, follow_redirects=False)
            assert second_row.wait(5)
            state = client.get("/api/v1"+path).json()
            assert (state["status"], state["done"], state["valid"]) == ("running",1,2)
            assert 'id="batch-progress" value="1" max="2"' in client.get(path).text
            assert client.get(path+"/export/csv").status_code == 409
        finally:
            finish.set()
