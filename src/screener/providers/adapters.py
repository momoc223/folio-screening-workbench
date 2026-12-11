"""Candidate adapters. Only the explicitly selected yente adapter makes HTTP requests."""

import json
import os
from urllib.parse import urlsplit

import httpx

from screener.domain import CandidatePage, Identifier, Listing, Query, Record
from screener.providers.opensanctions import nested

NAMES = {
    "local": "OpenSanctions local",
    "yente": "OpenSanctions / yente",
    "lseg": "LSEG World-Check One",
    "dj": "Dow Jones Risk & Compliance",
    "bridger": "LexisNexis Bridger Insight XG",
}


class ProviderError(Exception):
    """Safe analyst-facing error; never include the upstream body or input."""


def selected(keys):
    keys = list(dict.fromkeys(["local"] if keys is None else keys))
    if not keys or any(k not in NAMES for k in keys):
        raise ValueError("Choose at least one supported provider.")
    return keys


class Yente:
    def __init__(self, transport=None):
        self.transport = transport

    def candidates(self, query):
        base = os.getenv("FOLIO_YENTE_URL", "").rstrip("/")
        try:
            parsed = urlsplit(base)
            _ = (
                parsed.port
            )  # Validate the configured port before constructing a request.
        except ValueError:
            raise ProviderError("Configure a valid yente service URL.") from None
        loopback = parsed.hostname in ("localhost", "127.0.0.1", "::1")
        if (
            (parsed.scheme != "https" and not (loopback and parsed.scheme == "http"))
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise ProviderError("Configure a yente service URL.")
        dataset = os.getenv("FOLIO_YENTE_COLLECTION", "sanctions")
        if dataset not in ("sanctions", "default"):
            raise ProviderError("Configure the sanctions or default collection.")
        country_field = {
            "Person": "nationality",
            "Organization": "jurisdiction",
            "Vessel": "flag",
        }[query.kind]
        props = {
            k: [v]
            for k, v in [
                ("name", query.name),
                ("birthDate", query.dob),
                ("gender", query.gender),
                (country_field, query.country),
            ]
            if v
        }
        if query.id_kind:
            props[
                {
                    "passport": "passportNumber",
                    "registration": "registrationNumber",
                    "imo": "imoNumber",
                }[query.id_kind]
            ] = [query.id_value]
        key = os.getenv("OPENSANCTIONS_API_KEY")
        if filename := os.getenv("OPENSANCTIONS_API_KEY_FILE"):
            from pathlib import Path

            try:
                key = Path(filename).read_text(encoding="ascii").strip()
            except (OSError, UnicodeError):
                raise ProviderError("Check the mounted API key.") from None
            if not key or not key.isprintable():
                raise ProviderError("Check the mounted API key.")
        headers = {"Authorization": f"ApiKey {key}"} if key else {}
        try:
            with httpx.Client(
                transport=self.transport,
                timeout=8,
                trust_env=False,
                follow_redirects=False,
            ) as client:
                with client.stream(
                    "POST",
                    f"{base}/match/{dataset}",
                    headers=headers,
                    params={"limit": 50, "threshold": 0.0, "cutoff": 0.0},
                    json={
                        "queries": {"q": {"schema": query.kind, "properties": props}}
                    },
                ) as response:
                    response.raise_for_status()
                    data = bytearray()
                    for chunk in response.iter_bytes():
                        if len(data) + len(chunk) > 8 * 1024 * 1024:
                            raise ProviderError("Service returned too much data.")
                        data.extend(chunk)
                part = json.loads(data)["responses"]["q"]
                if part["status"] != 200 or not isinstance(part["results"], list):
                    raise ProviderError("Service did not complete this query.")
                rows = part["results"]
                total = part.get("total", {})
                limited = (
                    len(rows) >= 50
                    or total.get("value", len(rows)) > len(rows)
                    or total.get("relation", "eq") != "eq"
                )
                if len(rows) > 50:
                    raise ProviderError(
                        "Service exceeded the requested candidate limit."
                    )
                records = [
                    record
                    for row in rows
                    if (record := nested(row))
                    and record.kind
                    in (
                        query.kind,
                        "LegalEntity" if query.kind != "Vessel" else "Vessel",
                    )
                ]
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            raise ProviderError(
                "Service unavailable or returned an invalid response."
            ) from None
        if parsed.hostname != "api.opensanctions.org":
            for record in records:
                record.url = None
        return CandidatePage(
            records=records,
            limited=limited,
            snapshot={
                "provider": NAMES["yente"],
                "collection": dataset,
                "demo": False,
                "version": "Not supplied by match service",
                "source_date": None,
            },
        )


class CommercialAdapter:
    key: str

    def candidates(self, query):
        if os.getenv(f"FOLIO_{self.key.upper()}_MODE", "mock").lower() != "mock":
            raise ProviderError("Licensed integration is not configured.")
        source = f"{NAMES[self.key]} (Mock)"
        listing = Listing(
            sources=[source],
            programmes=["Fictional training programme"],
            dates=["2025-03-10"],
        )
        records = [
            Record(
                id=f"{self.key}-V01",
                name="Cobalt Meridian",
                aliases=["Northglass Dawn"],
                kind="Vessel",
                identifiers=[Identifier(kind="imo", value="9876543")],
                countries=["pa"],
                country_role="flag",
            ),
            Record(
                id=f"{self.key}-O01",
                name="Sable Quay Logistics SARL",
                kind="Organization",
                countries=["sn"],
                country_role="jurisdiction",
                identifiers=[
                    Identifier(kind="registration", issuer="sn", value="DEMO-SQ-014")
                ],
            ),
            Record(
                id=f"{self.key}-P01",
                name="Nadia Kelvar",
                kind="Person",
                dob=["1971-08-15"],
                countries=["ca"],
                country_role="nationality",
                pep_level="Fictional national office",
                adverse_media=True if self.key == "dj" else None,
            ),
        ]
        for rec in records:
            rec.listings = [listing]
            rec.topics = ["role.pep"] if rec.kind == "Person" else ["sanction"]
        return CandidatePage(
            records=[r for r in records if r.kind == query.kind],
            limited=False,
            snapshot={
                "provider": source,
                "version": "mock-1",
                "collection": "Fictional training records",
                "source_date": "2025-03-10",
                "demo": True,
            },
        )


class WorldCheckOne(CommercialAdapter):
    # TODO(vendor-docs): obtain licensed case screening, tenancy, signing and record schemas.
    key = "lseg"


class DowJones(CommercialAdapter):
    # TODO(vendor-docs): obtain licensed screening product, access model and profile mapping.
    key = "dj"


class BridgerXG(CommercialAdapter):
    # TODO(vendor-docs): obtain the tenant deployment guide, authentication and screening specifications.
    key = "bridger"


def registry(local):
    return {
        "local": local,
        "yente": Yente(),
        "lseg": WorldCheckOne(),
        "dj": DowJones(),
        "bridger": BridgerXG(),
    }


def check(adapter):
    page = adapter.candidates(Query(name="Folio fictional connectivity probe"))
    return "Mock" if page.snapshot.get("demo") else "Connected"
