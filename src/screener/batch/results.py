import json


BANDS = {"90-100": (90, 101), "75-89": (75, 90), "0-74": (0, 75)}
PAGE_SIZE = 50


def counts(db, job):
    r = db.execute(
        """SELECT count(*) AS total,count(query) AS valid,count(error) AS invalid,
                       count(result) AS done,
                       count(CASE WHEN json_extract(result,'$.completed')<json_extract(result,'$.requested') THEN 1 END) AS incomplete FROM rows WHERE job=?""",
        (job,),
    ).fetchone()
    return dict(r)


def filters(params):
    values = {k: params.get(k, "") for k in ("band", "kind", "topic", "decision")}
    if (
        values["band"] not in ("", *BANDS)
        or values["kind"] not in ("", "Person", "Organization", "Vessel")
        or values["decision"] not in ("", "yes", "no", "incomplete")
        or len(values["topic"]) > 150
    ):
        raise ValueError("Choose a supported results filter.")
    return values


def result_rows(db, job, options, page=None):
    terms = ["o.job=?"]
    args = [job]
    if options["band"]:
        low, high = BANDS[options["band"]]
        terms.append("o.score>=? AND o.score<?")
        args.extend((low, high))
    if options["kind"]:
        terms.append("o.kind=?")
        args.append(options["kind"])
    if options["topic"]:
        terms.append("EXISTS(SELECT 1 FROM json_each(o.topics) WHERE value=?)")
        args.append(options["topic"])
    if options["decision"]:
        complete = "coalesce(cast(json_extract(s.result,'$.completed') as integer),1)=coalesce(cast(json_extract(s.result,'$.requested') as integer),1)"
        if options["decision"] == "incomplete":
            terms.append("NOT (" + complete + ")")
        else:
            terms.append("referred=?")
            args.append(int(options["decision"] == "yes"))
            if options["decision"] == "no":
                terms.append(complete)
    where = " AND ".join(terms)
    statement = f"""SELECT o.*,s.created AS captured,a.id AS alert_id,a.state AS review_state,a.source AS provider,
        json_extract(s.result,'$.matches['||o.pos||'].data_version') AS data_version,
        json_extract(s.result,'$.matches['||o.pos||'].data_as_of') AS data_as_of,
        json_extract(s.result,'$.providers') AS provider_outcomes,
        json_extract(s.result,'$.completed') AS completed,json_extract(s.result,'$.requested') AS requested FROM outcomes o
        LEFT JOIN searches s ON s.job=o.job AND s.row_number=o.n
        LEFT JOIN alerts a ON a.search_id=s.id AND a.position=o.pos AND o.referred=1
        WHERE {where} ORDER BY o.n,o.pos"""
    if page is not None:
        statement += " LIMIT ? OFFSET ?"
        args.extend((PAGE_SIZE + 1, (page - 1) * PAGE_SIZE))
    for row in db.execute(statement, args):
        yield {**dict(row), "topics": json.loads(row["topics"])}


def export_rows(db, item, options):
    policy = json.loads(item["policy"])
    snap = json.loads(item["snapshot"])
    yield (
        "source_row",
        "entity_type",
        "submitted_name",
        "listed_name",
        "provider_record_id",
        "score",
        "referred",
        "topics",
        "policy_version",
        "threshold",
        "provider",
        "data_version",
        "data_as_of",
        "alert_id",
        "review_state",
        "provider_outcomes",
        "captured_utc",
    )
    for r in result_rows(db, item["id"], options):
        yield (
            r["n"],
            r["kind"],
            r["name"],
            r["listed"],
            r["record_id"],
            r["score"],
            "Yes"
            if r["referred"]
            else ("Incomplete" if r["completed"] != r["requested"] else "No"),
            ", ".join(r["topics"]),
            policy["version"],
            policy["thresholds"][r["kind"]],
            r["provider"] or (snap["provider"] if not r["requested"] else None),
            r["data_version"] or (snap["version"] if not r["requested"] else None),
            r["data_as_of"] or (snap["source_date"] if not r["requested"] else None),
            r["alert_id"],
            r["review_state"],
            r["provider_outcomes"],
            r["captured"],
        )
