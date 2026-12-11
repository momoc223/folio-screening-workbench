"""Analyst workspaces for provider checks, transactions and monitoring."""

import json
import time
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from screener.domain import Query, query_from_fields
from screener.monitoring import enrol
from screener.providers.adapters import NAMES, ProviderError, check, registry, selected
from screener.review.audit import event
from screener.storage import now
from screener.trade import CATEGORIES, PARTIES, Trade, add_rule, run_trade


class MonitoredCustomer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    list_name: str = Field(min_length=1, max_length=80)
    query: Query
    providers: list[str] = Field(default_factory=lambda: ["local"])


def form_keys(form):
    return selected(
        form.getlist("providers")
        if "provider_form" in form or "providers" in form
        else None
    )


def error_text(exc):
    if isinstance(exc, ValidationError):
        return " ".join(e["msg"].removeprefix("Value error, ") for e in exc.errors())
    return str(exc)


def operations(store, local, page):
    router = APIRouter()
    last_yente = {}

    def provider_status(key):
        if key == "yente":
            if last_yente.get("expires", 0) > time.monotonic():
                return last_yente["status"]
            return "Not configured"
        try:
            status = check(registry(local)[key])
            return "Demo data" if key=="local" and status=="Mock" else status
        except (ProviderError, OSError):
            return "Not configured"

    @router.get("/admin/providers")
    def providers(request: Request):
        return page(
            request,
            "providers.html",
            statuses={k: provider_status(k) for k in NAMES},
            last=last_yente,
        )

    @router.post("/admin/providers/check")
    def probe(request: Request):
        try:
            status = check(registry(local)["yente"])
        except ProviderError:
            status = "Not configured"
        last_yente.update(status=status, at=now(), expires=time.monotonic() + 300)
        with store.connect(write=True) as db:
            event(
                db,
                request.state.user["username"],
                "provider.checked",
                "yente",
                status=status,
            )
        return RedirectResponse("/admin/providers", 303)

    def rules_page(request, error=None):
        with store.connect() as db:
            rules = db.execute("SELECT * FROM trade_rules ORDER BY id DESC").fetchall()
        return page(
            request,
            "rules.html",
            rules=rules,
            categories=CATEGORIES,
            error=error,
            status=422 if error else 200,
        )

    @router.get("/admin/rules")
    def rules(request: Request):
        return rules_page(request)

    @router.post("/admin/rules")
    def create_rule(
        request: Request,
        category: Annotated[str, Form()],
        selector: Annotated[str, Form()],
        label: Annotated[str, Form()],
        source: Annotated[str, Form()],
    ):
        try:
            with store.connect(write=True) as db:
                add_rule(
                    db,
                    request.state.user["username"],
                    category,
                    selector,
                    label,
                    source,
                )
        except ValueError as exc:
            return rules_page(request, str(exc))
        return RedirectResponse("/admin/rules", 303)

    @router.post("/admin/rules/{rid}/retire")
    def retire(request: Request, rid: int):
        with store.connect(write=True) as db:
            if db.execute(
                "UPDATE trade_rules SET active=0 WHERE id=? AND active=1", (rid,)
            ).rowcount:
                event(db, request.state.user["username"], "trade.rule.retired", rid)
        return RedirectResponse("/admin/rules", 303)

    def trade_page(request, values=None, errors=None, keys=None):
        with store.connect() as db:
            history = db.execute(
                "SELECT id,reference,created FROM trades ORDER BY id DESC LIMIT 30"
            ).fetchall()
        return page(
            request,
            "trade.html",
            values=values or {},
            errors=errors or {},
            selected_keys=keys if keys is not None else ["local"],
            roles=PARTIES,
            history=history,
            status=422 if errors else 200,
        )

    @router.get("/trade")
    def trade_form(request: Request):
        return trade_page(request)

    @router.post("/trade")
    async def submit_trade(request: Request):
        async with request.form(max_files=0, max_fields=50) as form:
            values = dict(form)
            errors = {}
            try:
                keys = form_keys(form)
            except ValueError as exc:
                keys = []
                errors["providers"] = str(exc)
        parties = {}
        for role in PARTIES:
            name = values.get(role, "").strip()
            country = values.get(role + "_country", "").strip()
            imo = values.get("imo", "").strip() if role == "vessel" else ""
            if not (name or country or imo):
                continue
            try:
                parties[role] = query_from_fields(
                    {
                        "name": name,
                        "kind": values.get(
                            role + "_kind",
                            "Vessel" if role == "vessel" else "Organization",
                        ),
                        "country": country,
                        "id_value": imo,
                    }
                )
            except ValueError as exc:
                errors[role] = error_text(exc)
        try:
            trade = Trade(
                reference=values.get("reference", ""),
                goods=values.get("goods", ""),
                parties=parties,
                providers=keys,
            )
        except ValidationError as exc:
            for e in exc.errors():
                errors[{"parties": "buyer"}.get(e["loc"][0], e["loc"][0])] = e["msg"]
        if errors:
            return trade_page(request, values, errors, keys)
        try:
            tid = await run_in_threadpool(
                run_trade, store, local, trade, request.state.user["username"]
            )
        except ValueError as exc:
            return trade_page(request, values, {"buyer": str(exc)}, keys)
        return RedirectResponse(f"/trade/{tid}", 303)

    @router.post("/api/v1/trades", status_code=201)
    def api_trade(request: Request, trade: Trade):
        try:
            return {
                "id": run_trade(store, local, trade, request.state.user["username"])
            }
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    def trade_evidence(tid):
        with store.connect() as db:
            saved = db.execute("SELECT * FROM trades WHERE id=?", (tid,)).fetchone()
            if not saved:
                raise HTTPException(404, "Unknown transaction.")
            rows = [
                (PARTIES[row["party"]], row["search_id"], json.loads(row["result"]))
                for row in db.execute(
                    """SELECT p.*,s.result FROM trade_parties p JOIN searches s ON p.search_id=s.id
                   WHERE trade_id=? ORDER BY s.id""",
                    (tid,),
                )
            ]
            alerts = {}
            for a in db.execute(
                """SELECT a.id,a.search_id,a.listed FROM alerts a JOIN trade_parties p ON p.search_id=a.search_id
                                   WHERE p.trade_id=? ORDER BY a.id""",
                (tid,),
            ):
                alerts.setdefault(a["search_id"], []).append(dict(a))
        return {
            "trade": {
                key: saved[key] for key in ("id", "reference", "actor", "created")
            },
            "inputs": json.loads(saved["inputs"]),
            "flags": json.loads(saved["flags"]),
            "rows": rows,
            "alerts": alerts,
        }

    @router.get("/trade/{tid}")
    def transaction(request: Request, tid: int):
        return page(request, "transaction.html", **trade_evidence(tid))

    @router.get("/api/v1/trades/{tid}")
    def read_trade(tid: int):
        saved = trade_evidence(tid)
        return {
            **saved["trade"],
            "inputs": saved["inputs"],
            "flags": saved["flags"],
            "parties": [
                {
                    "party": name,
                    "search_id": sid,
                    "result": result,
                    "alerts": saved["alerts"].get(sid, []),
                }
                for name, sid, result in saved["rows"]
            ],
        }

    @router.post("/api/v1/monitoring")
    def save_monitor(request: Request, customer: MonitoredCustomer):
        try:
            with store.connect(write=True) as db:
                enrol(
                    db,
                    request.state.user["username"],
                    customer.list_name,
                    customer.query,
                    customer.providers,
                )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"customer_ref": customer.query.customer_ref, "status": "Pending"}

    def monitoring_page(request, values=None, error=None, keys=None):
        with store.connect() as db:
            rows = db.execute("""SELECT m.*,json_extract(s.result,'$.completed') AS completed,
                json_extract(s.result,'$.requested') AS requested FROM monitored m LEFT JOIN searches s ON s.id=m.latest_search
                ORDER BY list_name,customer""").fetchall()
        return page(
            request,
            "monitoring.html",
            rows=rows,
            values=values or {},
            error=error,
            selected_keys=keys if keys is not None else ["local"],
            status=422 if error else 200,
        )

    @router.get("/monitoring")
    def monitoring(request: Request):
        return monitoring_page(request)

    @router.post("/monitoring")
    async def save_customer(request: Request):
        async with request.form(max_fields=25, max_files=0) as f:
            keys = (
                f.getlist("providers")
                if "provider_form" in f or "providers" in f
                else ["local"]
            )
            values = dict(f)
        try:
            q = query_from_fields(
                {
                    k: values[k]
                    for k in (
                        "name",
                        "customer_ref",
                        "kind",
                        "dob",
                        "country",
                        "id_value",
                        "issuer",
                    )
                    if values.get(k)
                }
            )
            with store.connect(write=True) as db:
                enrol(
                    db,
                    request.state.user["username"],
                    values.get("list_name", ""),
                    q,
                    keys,
                )
        except ValueError as exc:
            return monitoring_page(request, values, error_text(exc), keys)
        return RedirectResponse("/monitoring", 303)

    @router.post("/monitoring/{mid}/remove")
    def remove(request: Request, mid: int):
        with store.connect(write=True) as db:
            if db.execute("DELETE FROM monitored WHERE id=?", (mid,)).rowcount:
                event(db, request.state.user["username"], "monitoring.removed", mid)
        return RedirectResponse("/monitoring", 303)

    return router
