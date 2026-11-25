"""Mapping for OpenSanctions targets.nested.json and targets.simple.csv."""

import csv
import json
from urllib.parse import quote

from screener.domain import Identifier, Listing, Record

KINDS = {
    "Person": "Person",
    "Organization": "Organization",
    "Company": "Organization",
    "LegalEntity": "LegalEntity",
    "Vessel": "Vessel",
}


def strings(values):
    return list(
        dict.fromkeys(v.strip() for v in values if isinstance(v, str) and v.strip())
    )


def nested(row):
    kind = KINDS.get(row["schema"])
    if not kind:
        return None
    p = row["properties"]
    names = strings(p.get("name", []) + [row.get("caption")])
    if not names:
        return None
    aliases = strings(names[1:] + p.get("alias", []) + p.get("previousName", []))
    id_fields = {
        "passportNumber": "passport",
        "imoNumber": "imo",
        "registrationNumber": "registration",
    }
    ids = [
        Identifier(kind=k, value=v)
        for field, k in id_fields.items()
        for v in strings(p.get(field, []))
    ]
    for doc in p.get("identification", []):
        if isinstance(doc, dict) and doc.get("schema") == "Passport":
            props = doc.get("properties", {})
            for n in strings(props.get("number", [])):
                for issuer in strings(props.get("country", [])) or [""]:
                    ids.append(
                        Identifier(kind="passport", value=n, issuer=issuer.lower())
                    )
    sources = row.get("datasets", [])
    listings = [
        Listing(
            sources=child.get("datasets", sources),
            programmes=strings(
                child["properties"].get("programId", [])
                + child["properties"].get("program", [])
            ),
            dates=strings(child["properties"].get("listingDate", [])),
        )
        for child in p.get("sanctions", [])
        if isinstance(child, dict)
    ]
    listings.append(
        Listing(sources=sources, programmes=strings(p.get("programId", [])))
    )
    role, countries = {
        "Person": ("nationality", p.get("nationality", []) + p.get("citizenship", [])),
        "Vessel": ("flag", p.get("flag", [])),
        "LegalEntity": ("association", p.get("country", [])),
        "Organization": ("jurisdiction", p.get("jurisdiction", [])),
    }[kind]
    if not countries:
        role, countries = "association", p.get("country", [])
    return Record(
        id=row["id"],
        name=names[0],
        aliases=aliases,
        kind=kind,
        weak_aliases=strings(p.get("weakAlias", [])),
        identifiers=ids,
        countries=[v.lower() for v in strings(countries)],
        country_role=role,
        dob=strings(p.get("birthDate", [])),
        genders=strings(p.get("gender", [])),
        listings=listings,
        topics=strings(p.get("topics", [])),
        url="https://www.opensanctions.org/entities/" + quote(row["id"], safe="") + "/",
    )


def simple(row):
    kind = KINDS.get(row["schema"])
    if not kind or not row["name"].strip():
        return None

    def values(field):
        return strings((row.get(field) or "").split(";"))

    ids = [
        Identifier(kind="imo", value=v)
        for v in values("identifiers")
        if kind == "Vessel" and v.upper().startswith("IMO")
    ]
    return Record(
        id=row["id"],
        kind=kind,
        name=row["name"],
        aliases=values("aliases"),
        dob=values("birth_date"),
        countries=[v.lower() for v in values("countries")],
        country_role="association",
        identifiers=ids,
        listings=[Listing(sources=values("dataset"), programmes=values("program_ids"))],
        url="https://www.opensanctions.org/entities/" + quote(row["id"], safe="") + "/",
    )


def read_records(path, fmt):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        if fmt == "csv":
            csv.field_size_limit(16 * 1024 * 1024)
            rows = csv.DictReader(stream)
            if not {"id", "name", "schema"} <= set(rows.fieldnames or []):
                raise ValueError("Missing id, name, or schema CSV column")
            for row in rows:
                yield row["schema"], simple(row)
        else:
            for line in stream:
                if line.strip():
                    row = json.loads(line)
                    yield row["schema"], nested(row)
