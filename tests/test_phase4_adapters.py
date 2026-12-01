import json
from html import unescape

import httpx
import pytest
from conftest import signed_client

from screener.domain import CandidatePage, Query, Record
from screener.providers.adapters import NAMES, ProviderError, Yente, check, registry
from screener.providers.screening import link_records, screen_selected


def response(request):
    assert request.url.path == "/match/sanctions"
    assert request.headers["Authorization"] == "ApiKey ephemeral-test"
    body = json.loads(request.content)
    assert body["queries"]["q"] == {
        "schema": "Vessel",
        "properties": {"name": ["Cobalt Meridian"], "imoNumber": ["9876543"]},
    }
    return httpx.Response(
        200,
        json={
            "responses": {
                "q": {
                    "status": 200,
                    "results": [
                        {
                            "id": "API-V1",
                            "schema": "Vessel",
                            "properties": {
                                "name": ["Cobalt Meridian"],
                                "imoNumber": ["9876543"],
                                "topics": ["sanction"],
                            },
                            "datasets": ["test"],
                        }
                    ],
                }
            }
        },
    )


@pytest.mark.parametrize("key", list(NAMES))
def test_all_provider_contracts(key, provider, monkeypatch):
    monkeypatch.setenv("FOLIO_YENTE_URL", "https://yente.invalid")
    monkeypatch.setenv("OPENSANCTIONS_API_KEY", "ephemeral-test")
    adapters = registry(provider)
    adapters["yente"] = Yente(httpx.MockTransport(response))
    query = Query(
        kind="Vessel",
        name="Cobalt Meridian",
        id_kind="imo",
        id_value="9876543",
        customer_ref="never send",
    )
    page = adapters[key].candidates(query)
    assert (
        isinstance(page, CandidatePage)
        and page.snapshot["provider"]
        and page.snapshot["version"]
    )
    assert page.records and all(
        isinstance(r, Record) and r.kind == "Vessel" for r in page.records
    )
    result = screen_selected(provider, query, None, [key], adapters=adapters)
    assert result["completed"] == 1
    assert result["matches"][0]["provider_key"] == key
    assert result["matches"][0]["score"] >= 97
    assert result["matches"][0]["adjustments"]


@pytest.mark.parametrize(
    "status,body",
    [
        (401, {}),
        (200, {"responses": {"q": {"status": 503, "results": []}}}),
        (200, {"broken": True}),
        (307, {}),
    ],
)
def test_remote_errors_sanitised(monkeypatch, status, body):
    monkeypatch.setenv("FOLIO_YENTE_URL", "https://test.invalid")
    with pytest.raises(ProviderError) as exc:
        check(
            Yente(
                httpx.MockTransport(
                    lambda req: httpx.Response(
                        status, json=body, headers={"Location": "https://other.invalid"}
                    )
                )
            )
        )
    assert "test.invalid" not in str(exc.value)


def test_partial_failure_and_identifier_grouping(provider, monkeypatch):
    monkeypatch.delenv("FOLIO_YENTE_URL", raising=False)
    with signed_client(provider) as client:
        url = "/api/v1/search?providers=local&providers=dj&providers=yente"
        result = client.post(
            url, json={"name": "Northglass Dawn", "kind": "Vessel"}
        ).json()
        assert (result["completed"], result["requested"]) == (2, 3)
        assert len(result["groups"]) == 1 and result["groups"][0]["value"] == "9876543"
        detail = client.get(f"/searches/{result['search_id']}").text
        assert (
            "2 of 3 providers completed" in detail
            and "Configure a yente service URL." in detail
        )
        for hit in result["matches"]:
            assert hit["provider"] in unescape(
                client.get(f"/alerts/{hit['alert_id']}").text
            )
        assert (
            client.post(
                "/api/v1/search?providers=oops", json={"name": "Test"}
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/search", data={"provider_form": "1", "name": "Test"}
            ).status_code
            == 422
        )


def test_status_is_checked_and_no_network_for_unselected(provider, monkeypatch):
    from screener.web import operations

    calls = []

    def handle(req):
        calls.append(req)
        assert "authorization" not in req.headers
        return httpx.Response(
            200, json={"responses": {"q": {"status": 200, "results": []}}}
        )

    monkeypatch.setenv("FOLIO_YENTE_URL", "http://localhost:9876")
    monkeypatch.delenv("OPENSANCTIONS_API_KEY", raising=False)
    monkeypatch.setenv("FOLIO_DJ_MODE", "off")
    monkeypatch.setattr(
        operations,
        "registry",
        lambda p: {**registry(p), "yente": Yente(httpx.MockTransport(handle))},
    )
    with signed_client(provider, "Admin") as client:
        assert "Connected" not in client.get("/admin/providers").text
        client.post("/api/v1/search", json={"name": "Unknown"})
        assert not calls
        assert "Connected" in client.post("/admin/providers/check").text
        assert len(calls) == 1
        assert registry(provider)["dj"].key == "dj"
        with pytest.raises(ProviderError):
            check(registry(provider)["dj"])


def test_name_alone_and_issuerless_identifiers_do_not_link(provider):
    policy = None
    runs = screen_selected(provider, Query(name="Nadia Kelvar"), policy, ["lseg", "dj"])
    assert len(runs["matches"]) == 2 and not runs["groups"]
    hits = runs["matches"]
    for hit in hits:
        hit["record"]["identifiers"] = [
            {"kind": "passport", "value": "DEMO-27", "issuer": ""}
        ]
    assert not link_records(hits)
    hits[0]["record"]["identifiers"][0]["issuer"] = "sn"
    hits[1]["record"]["identifiers"][0]["issuer"] = "ca"
    assert not link_records(hits)
    hits[1]["record"]["identifiers"][0]["issuer"] = "sn"
    assert len(link_records(hits)) == 1
