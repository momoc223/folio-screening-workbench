from __future__ import annotations

import re
from datetime import date
from typing import Literal, Protocol

import pycountry
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Kind = Literal["Person", "Organization", "Vessel"]
IdKind = Literal["imo", "registration", "passport"]
ENGINE = "1.2"
POLICY = "standard-1"
THRESHOLDS = {"Person": 82, "Organization": 85, "Vessel": 85}


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(default="", max_length=180)
    kind: Kind = "Person"
    customer_ref: str = Field(default="", max_length=80)
    dob: str = Field(default="", max_length=10)
    country: str = Field(default="", max_length=64)
    gender: Literal["", "male", "female", "other"] = ""
    id_kind: IdKind | None = None
    id_value: str = Field(default="", max_length=64)
    issuer: str = Field(default="", max_length=64)

    @field_validator("name")
    @classmethod
    def meaningful_name(cls, value):
        if value and not any(c.isalnum() for c in value):
            raise ValueError("Enter a name containing letters or numbers")
        return value

    @field_validator("dob")
    @classmethod
    def valid_dob(cls, value):
        if not value:
            return value
        if not re.fullmatch(r"\d{4}(-\d{2})?(-\d{2})?", value):
            raise ValueError("Use YYYY, YYYY-MM, or YYYY-MM-DD")
        date.fromisoformat((value + "-01-01")[:10])
        return value

    @field_validator("country", "issuer")
    @classmethod
    def iso_country(cls, value):
        if not value:
            return value
        try:
            return pycountry.countries.lookup(value).alpha_2.lower()
        except LookupError as exc:
            raise ValueError("Use an ISO country code or country name") from exc

    @model_validator(mode="after")
    def compatible_fields(self):
        if not self.name and not (
            self.kind == "Vessel" and self.id_kind == "imo" and self.id_value
        ):
            raise ValueError("Enter a name or screen a vessel by IMO number")
        if bool(self.id_kind) != bool(self.id_value):
            raise ValueError("Supply both identifier type and number")
        if (
            self.id_kind
            and self.id_kind
            != {"Person": "passport", "Organization": "registration", "Vessel": "imo"}[
                self.kind
            ]
        ):
            raise ValueError("Identifier type is incompatible with the entity")
        if self.kind != "Person" and (self.dob or self.gender):
            raise ValueError("DOB and gender apply to individuals")
        if self.issuer and self.id_kind not in {"passport", "registration"}:
            raise ValueError("Issuer applies to passports and registrations")
        if self.id_value and not any(c.isalnum() for c in self.id_value):
            raise ValueError("Enter an identifier containing letters or digits")
        if self.id_kind == "imo":
            digits = re.sub(r"^IMO\s*", "", self.id_value.upper())
            if not re.fullmatch(r"[0-9]{7}", digits) or sum(
                int(d) * w for d, w in zip(digits, range(7, 1, -1))
            ) % 10 != int(digits[-1]):
                raise ValueError(
                    "Enter a seven-digit IMO number with a valid check digit"
                )
        return self


IDENTIFIERS = {"Person": "passport", "Organization": "registration", "Vessel": "imo"}


def query_from_fields(values):
    """Infer the typed identifier used by both spreadsheet and interactive forms."""
    submitted = values.copy()
    if submitted.get("id_value", "").strip():
        submitted.setdefault(
            "id_kind", IDENTIFIERS.get(submitted.get("kind", "Person"))
        )
    else:
        submitted["id_kind"] = None
    return Query.model_validate(submitted)


class Identifier(BaseModel):
    kind: IdKind
    value: str
    issuer: str = ""


class Listing(BaseModel):
    sources: list[str] = Field(default_factory=list)
    programmes: list[str] = Field(default_factory=list)
    dates: list[str] = Field(default_factory=list)


class Record(BaseModel):
    id: str
    kind: Literal["Person", "Organization", "Vessel", "LegalEntity"]
    name: str
    aliases: list[str] = Field(default_factory=list)
    weak_aliases: list[str] = Field(default_factory=list)
    dob: list[str] = Field(default_factory=list)
    countries: list[str] = Field(default_factory=list)
    country_role: str = ""
    genders: list[str] = Field(default_factory=list)
    identifiers: list[Identifier] = Field(default_factory=list)
    listings: list[Listing] = Field(default_factory=list)
    topics: list[str] = Field(default_factory=list)
    pep_level: str | None = None
    adverse_media: bool | None = None
    url: str | None = None


class CandidatePage(BaseModel):
    records: list[Record]
    snapshot: dict
    limited: bool
    token_counts: dict[str, int] = Field(default_factory=dict)


class ScreeningProvider(Protocol):
    def candidates(self, query: Query) -> CandidatePage: ...
