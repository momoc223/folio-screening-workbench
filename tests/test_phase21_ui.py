import pytest
from fastapi.testclient import TestClient

from screener.web.app import create_app, templates


def test_imo_only_single_and_api(provider):
    with TestClient(create_app(provider)) as client:
        values = {"kind": "Vessel", "id_value": "9876543"}
        response = client.post("/search", data=values)
        assert response.status_code == 200
        assert "Cobalt Meridian" in response.text and "97/100" in response.text
        assert "IMO 9876543" in response.text
        result = client.post("/api/v1/search", json={**values, "id_kind": "imo"}).json()
        assert result["matches"][0]["name_score"] == 0
        invalid = client.post("/search", data={**values, "id_value": "1234560"})
        assert invalid.status_code == 422 and 'href="#id_value"' in invalid.text
        blank = client.post("/search", data={"kind": "Person", "name": ""})
        assert blank.status_code == 422 and 'href="#name"' in blank.text


@pytest.mark.parametrize(
    "number,score,word",
    [(0, "0/100", "rows"), (1, "1/100", "row"), (98.5, "98.5/100", "rows")],
)
def test_result_format(number, score, word):
    assert templates.env.filters["score_text"](number) == score
    assert templates.env.filters["row_word"](number) == word


def test_imo_only_batch(tmp_path, provider):
    from screener.batch.jobs import draft, enqueue, map_rows, process_chunk
    from screener.storage import Store

    store = Store(tmp_path)
    store.initialize()
    job = draft(
        store,
        "test.csv",
        ["Type", "IMO"],
        [(2, ["vessel", "9876543"]), (3, ["person", "123"])],
    )
    map_rows(store, job, {"kind": 0, "id_value": 1})
    enqueue(store, provider, job, "standard")
    process_chunk(store)
    with store.connect() as db:
        assert (
            db.execute("select score from outcomes where job=?", (job,)).fetchone()[0]
            == 97
        )
        assert db.execute(
            "select error from rows where job=? and n=3", (job,)
        ).fetchone()[0]
