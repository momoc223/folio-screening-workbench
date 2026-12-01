"""Run Folio's matcher independently against each selected candidate pool."""

import sqlite3

import pycountry

from screener.domain import CandidatePage, Query
from screener.matching.names import identifier_key
from screener.matching.score import screen
from screener.providers.adapters import NAMES, ProviderError, registry, selected


def strong_ids(record):
    for ident in record["identifiers"]:
        kind, issuer = ident["kind"], ident.get("issuer", "").lower()
        value = identifier_key(kind, ident["value"])
        if kind == "imo":
            try:
                Query(kind="Vessel", id_kind="imo", id_value=value)
            except ValueError:
                continue
        elif not value or not pycountry.countries.get(alpha_2=issuer.upper()):
            continue
        yield record["kind"], kind, issuer, value


def link_records(hits):
    # A shared group must have one identifier present on every member.
    by_key = {}
    for pos, hit in enumerate(hits):
        for ident in set(strong_ids(hit["record"])):
            by_key.setdefault(ident, []).append(pos)
    groups = []
    for ident, positions in sorted(by_key.items()):
        if len({hits[i]["provider_key"] for i in positions}) < 2:
            continue
        groups.append(
            {
                "kind": ident[1],
                "issuer": ident[2],
                "value": ident[3],
                "members": [
                    {
                        "provider": hits[i]["provider"],
                        "record_id": hits[i]["record"]["id"],
                    }
                    for i in positions
                ],
            }
        )
    return groups


class EmptyPage:
    def candidates(self, query):
        return CandidatePage(records=[], limited=False, snapshot={})


def screen_selected(local, query, policy, keys=None, *, observe=None, adapters=None):
    keys = selected(keys)
    adapters = registry(local) if adapters is None else adapters
    runs, outcomes = [], []
    for key in keys:
        try:
            run = screen(adapters[key], query, policy, observe=observe)
        except (ProviderError, sqlite3.Error, OSError) as exc:
            message = (
                str(exc) if isinstance(exc, ProviderError) else "Index unavailable."
            )
            outcomes.append(
                {
                    "key": key,
                    "provider": NAMES[key],
                    "completed": False,
                    "message": message,
                }
            )
            continue
        snap = run["snapshot"]
        outcomes.append(
            {
                "key": key,
                "provider": NAMES[key],
                "completed": True,
                "limited": run["limited"],
                "snapshot": snap,
            }
        )
        for hit in run["matches"]:
            hit.update(
                provider=snap.get("provider", "Local index"),
                provider_key=key,
                data_version=snap["version"],
                data_as_of=snap.get("source_date"),
            )
        runs.append(run)
    result = dict(runs[0]) if runs else screen(EmptyPage(), query, policy)
    if len(keys) > 1 or not runs:
        result["snapshot"] = {
            "provider": ", ".join(NAMES[k] for k in keys),
            "version": "See individual provider outcomes",
            "demo": False,
            "collection": "Selected providers",
            "source_date": None,
        }
    hits = sorted(
        (h for run in runs for h in run["matches"]),
        key=lambda h: (-h["score"], h["provider_key"], h["record"]["id"]),
    )
    result.update(
        matches=hits,
        providers=outcomes,
        completed=len(runs),
        requested=len(keys),
        groups=link_records(hits),
        candidate_count=sum(r["candidate_count"] for r in runs),
        limited=any(r["limited"] for r in runs),
        highest_score=max(
            (r["highest_score"] for r in runs if r["highest_score"] is not None),
            default=None,
        ),
    )
    return result
