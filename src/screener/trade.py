"""Trade context and version-independent snapshots of operator-maintained rules."""

import json
import re

import pycountry
from pydantic import BaseModel, ConfigDict, Field

from screener.domain import Query
from screener.providers.adapters import selected
from screener.providers.screening import screen_selected
from screener.review.audit import event
from screener.review.workflow import save_search
from screener.storage import active_policy, now

PARTIES = {
    "buyer": "Applicant / buyer",
    "seller": "Beneficiary / seller",
    "issuing_bank": "Issuing bank",
    "advising_bank": "Advising bank",
    "vessel": "Vessel",
    "loading": "Port of loading",
    "discharge": "Port of discharge",
}
CATEGORIES = (
    "Sanctions programme",
    "FATF call for action",
    "FATF increased monitoring",
    "Goods rule",
)


class Trade(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reference: str = Field(min_length=1, max_length=80)
    goods: str = Field(default="", max_length=2000)
    parties: dict[str, Query] = Field(min_length=1, max_length=len(PARTIES))
    providers: list[str] = Field(default_factory=lambda: ["local"])


def add_rule(db, actor, category, selector, label, source):
    selector, label, source = (s.strip() for s in (selector, label, source))
    if (
        category not in CATEGORIES
        or not 1 <= len(label) <= 160
        or not 1 <= len(selector) <= 120
    ):
        raise ValueError("Choose a category and enter the match value and rule label.")
    if not source or len(source) > 400:
        raise ValueError("Enter a source citation or document reference.")
    if category != "Goods rule":
        country = pycountry.countries.get(alpha_2=selector.upper())
        if not country:
            raise ValueError(
                "Enter a two-letter ISO country code for a jurisdiction rule."
            )
        selector = country.alpha_2.lower()
    rid = db.execute(
        "INSERT INTO trade_rules(category,selector,label,source) VALUES(?,?,?,?)",
        (category, selector, label, source),
    ).lastrowid
    event(
        db,
        actor,
        "trade.rule.created",
        rid,
        category=category,
        selector=selector,
        label=label,
        source=source,
    )
    return rid


def run_trade(store, local, trade, actor):
    keys = selected(trade.providers)
    for role, q in trade.parties.items():
        allowed = (
            ("Person", "Organization")
            if role in ("buyer", "seller")
            else ("Vessel",)
            if role == "vessel"
            else ("Organization",)
        )
        if role not in PARTIES or q.kind not in allowed:
            raise ValueError("Choose a supported party and entity type.")
    with store.connect() as db:
        policy = active_policy(db, "standard")
        rules = [
            dict(r)
            for r in db.execute("SELECT * FROM trade_rules WHERE active=1 ORDER BY id")
        ]
    flags = []
    for rule in rules:
        if rule["category"] == "Goods rule":
            if re.search(
                r"(?<!\w)" + re.escape(rule["selector"]) + r"(?!\w)",
                trade.goods,
                re.IGNORECASE,
            ):
                flags.append({**rule, "party": "Goods description"})
        else:
            flags.extend(
                {**rule, "party": PARTIES[k]}
                for k, q in trade.parties.items()
                if q.country == rule["selector"]
            )
    results = [
        (role, screen_selected(local, q, policy, keys))
        for role, q in trade.parties.items()
    ]
    with store.connect(write=True) as db:
        tid = db.execute(
            "INSERT INTO trades(created,actor,reference,inputs,flags) VALUES(?,?,?,?,?)",
            (now(), actor, trade.reference, trade.model_dump_json(), json.dumps(flags)),
        ).lastrowid
        for role, result in results:
            result["trade"] = {
                "id": tid,
                "reference": trade.reference,
                "party": PARTIES[role],
                "goods": trade.goods,
                "flags": [
                    f
                    for f in flags
                    if f["party"] in (PARTIES[role], "Goods description")
                ],
            }
            sid = save_search(db, actor, result, policy)
            db.execute("INSERT INTO trade_parties VALUES(?,?,?)", (tid, role, sid))
        event(
            db,
            actor,
            "trade.screened",
            tid,
            reference=trade.reference,
            parties=len(results),
            flags=len(flags),
        )
        return tid
