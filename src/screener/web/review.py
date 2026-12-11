"""Review queue, case lifecycle, report downloads, accounts and audit views."""

import json
import os
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from screener.review import accounts, reports, workflow, groups
from screener.review.audit import event


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    decision: str = Field(default="", max_length=30)
    comment: str = Field(default="", max_length=2000)
    assignee: str = Field(default="", max_length=48)
    reason: str = Field(default="", max_length=1000)
    expires: str = Field(default="", max_length=50)


Operation = Literal[
    "open", "assign", "decision", "approve", "return", "suppress", "followup"
]
STATES = ("Open", "In review", "Pending approval", "Escalated", "Final", "Suppressed")


def queue_data(db, params):
    clauses = []
    args = []
    state = params.get("state", "active")
    if state == "active":
        clauses.append("state IN ('Open','In review','Pending approval','Escalated')")
    elif state == "reviewer":
        clauses.append("state IN ('Pending approval','Escalated')")
    elif state in STATES:
        clauses.append("state=?")
        args.append(state)
    elif state != "all":
        raise HTTPException(422, "Choose a valid queue status.")
    for key in ("kind", "source", "assignee"):
        value = params.get(key)
        if key == "source" and value:
            clauses.append(
                "(source=? OR EXISTS(SELECT 1 FROM alert_sources ls WHERE ls.alert_id=alerts.id AND ls.source=?))"
            )
            args.extend([value, value])
        elif value == "(unassigned)" and key == "assignee":
            clauses.append("assignee IS NULL")
        elif value:
            clauses.append(key + "=?")
            args.append(value)
    try:
        if params.get("score"):
            minimum = float(params["score"])
            if not 0 <= minimum <= 100:
                raise ValueError()
            clauses.append("score>=?")
            args.append(minimum)
        if params.get("age"):
            days = int(params["age"])
            if not 0 <= days <= 36500:
                raise ValueError()
            clauses.append("created<=?")
            args.append((datetime.now(UTC) - timedelta(days=days)).isoformat())
        page = int(params.get("p", 1))
        if not 1 <= page <= 1000000:
            raise ValueError()
    except ValueError:
        raise HTTPException(
            422, "Enter a valid age, minimum score and page number."
        ) from None
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    total = db.execute("SELECT count(*) FROM alerts" + where, args).fetchone()[0]
    rows = db.execute(
        """SELECT alerts.*, (SELECT coalesce(nullif(json_extract(result,'$.query.name'),''),json_extract(result,'$.query.id_value'))
        FROM searches WHERE id=alerts.search_id) AS submitted, (SELECT json_extract(result,'$.trade.party') FROM searches WHERE id=alerts.search_id) AS party FROM alerts"""
        + where
        + " ORDER BY created,id LIMIT 50 OFFSET ?",
        (*args, (page - 1) * 50),
    )
    return dict(
        rows=[dict(r) for r in rows],
        total=total,
        p=page,
        counts={
            r[0]: r[1]
            for r in db.execute("SELECT state,count(*) FROM alerts GROUP BY state")
        },
    )


def review_routes(store, page):
    router = APIRouter()

    def redirect(path):
        return RedirectResponse(path, 303)

    def team(db):
        return [
            r[0]
            for r in db.execute(
                "SELECT username FROM users WHERE active=1 AND role!='Auditor' ORDER BY username"
            )
        ]

    def person(request):
        return request.state.user["username"]

    @router.get("/login")
    def login_form(request: Request):
        return page(request, "login.html")

    @router.post("/login")
    async def login(request: Request):
        peer = request.client.host if request.client else "local"
        # Only enable on a private app port where Caddy replaces this header.
        if os.getenv("FOLIO_CADDY_PROXY") == "1":
            peer = request.headers.get("x-folio-client", peer)
        if not await run_in_threadpool(accounts.rate_limit, store, peer):
            raise HTTPException(
                429,
                "Too many sign-in attempts. Try again in five minutes.",
                headers={"Retry-After": "300"},
            )
        async with request.form(max_fields=2, max_files=0) as f:
            name = str(f.get("username", ""))
            pw = str(f.get("password", ""))
        token = await run_in_threadpool(accounts.login, store, name, pw)
        if not token:
            return page(
                request,
                "login.html",
                error="Sign-in failed. Check your details or try again in five minutes.",
                status=401,
            )
        with store.connect() as db:
            role = db.execute(
                "SELECT role FROM users WHERE username=?", (name.strip().lower(),)
            ).fetchone()[0]
        response = redirect(
            {
                "Reviewer": "/queue?state=reviewer",
                "Auditor": "/audit",
                "Admin": "/admin",
            }.get(role, "/")
        )
        accounts.set_cookie(response, token)
        return response

    @router.post("/logout")
    def logout(request: Request):
        with store.connect(write=True) as db:
            db.execute(
                "DELETE FROM sessions WHERE token_hash=?",
                (accounts.digest(request.cookies.get(accounts.COOKIE, "")),),
            )
            event(db, person(request), "logout", "account")
        response = redirect("/login")
        response.delete_cookie(accounts.COOKIE)
        return response

    @router.get("/admin/retention")
    def retention_settings(request: Request):
        with store.connect() as db:
            config = dict(db.execute("SELECT * FROM retention").fetchone())
        return page(request, "retention.html", config=config)

    @router.post("/admin/retention")
    async def set_retention(request: Request):
        async with request.form(max_fields=2, max_files=0) as f:
            try:
                days = [int(f[k]) for k in ("draft_days", "raw_days")]
                if not all(1 <= n <= 3650 for n in days):
                    raise ValueError()
            except (KeyError, ValueError):
                raise HTTPException(
                    422, "Use 1 to 3,650 whole days for each period."
                ) from None
        with store.connect(write=True) as db:
            db.execute("UPDATE retention SET draft_days=?,raw_days=?", days)
            event(
                db,
                person(request),
                "retention.changed",
                "workflow",
                draft_days=days[0],
                raw_days=days[1],
            )
        return redirect("/admin/retention")

    @router.get("/settings")
    def admin_index(request: Request):
        if request.state.user["role"] not in ("Admin", "Auditor"):
            raise HTTPException(403, "Administration access required.")
        return page(request, "administration.html")

    @router.get("/admin")
    def admin(request: Request, error=None):
        with store.connect() as db:
            users = [
                dict(r)
                for r in db.execute(
                    "SELECT username,role,active FROM users ORDER BY username"
                )
            ]
            four = db.execute("SELECT four_eyes FROM settings").fetchone()[0]
        return page(
            request,
            "admin.html",
            users=users,
            four=four,
            roles=accounts.ROLES,
            error=error,
            status=422 if error else 200,
        )

    @router.post("/admin/users")
    async def user_create(request: Request):
        async with request.form(max_fields=3, max_files=0) as f:
            try:
                with store.connect(write=True) as db:
                    accounts.add_user(
                        db,
                        person(request),
                        str(f.get("username", "")),
                        str(f.get("role", "")),
                        str(f.get("password", "")),
                    )
            except ValueError as exc:
                return admin(request, str(exc))
        return redirect("/admin")

    @router.post("/admin/access")
    async def access(request: Request):
        async with request.form(max_fields=3, max_files=0) as f:
            try:
                with store.connect(write=True) as db:
                    accounts.change_access(
                        db,
                        person(request),
                        str(f.get("username", "")),
                        str(f.get("role", "")),
                        f.get("active") == "yes",
                    )
            except ValueError as exc:
                return admin(request, str(exc))
        return redirect("/admin")

    @router.post("/admin/four-eyes")
    async def configure(request: Request):
        async with request.form() as f:
            setting = f.get("four_eyes")
            if setting not in ("on", "off"):
                return admin(request, "Choose an approval setting.")
        with store.connect(write=True) as db:
            db.execute("UPDATE settings SET four_eyes=?", (int(setting == "on"),))
            event(db, person(request), "settings.approval", "four-eyes", value=setting)
        return redirect("/admin")

    @router.get("/api/v1/queue")
    def queue_api(request: Request):
        with store.connect() as db:
            return queue_data(db, request.query_params)

    @router.get("/queue")
    def queue(request: Request):
        with store.connect() as db:
            data = queue_data(db, request.query_params)
            sources = [
                r[0]
                for r in db.execute(
                    "SELECT source FROM alerts UNION SELECT source FROM alert_sources ORDER BY source"
                )
            ]
            users = team(db)
        return page(
            request,
            "queue.html",
            **data,
            states=STATES,
            params=request.query_params,
            sources=sources,
            team=users,
        )

    @router.get("/searches")
    def history(request: Request, p: int = 1):
        if not 1 <= p <= 1000000:
            raise HTTPException(422, "Invalid page")
        with store.connect() as db:
            rows = db.execute(
                """SELECT id,created,actor,job,row_number,json_extract(result,'$.query.name') AS name,
                            json_array_length(result,'$.matches') AS hits,
                            json_extract(result,'$.completed') AS completed,json_extract(result,'$.requested') AS requested FROM searches ORDER BY id DESC LIMIT 51 OFFSET ?""",
                ((p - 1) * 50,),
            ).fetchall()
        return page(request, "history.html", rows=rows[:50], more=len(rows) > 50, p=p)

    @router.get("/searches/{sid}")
    def historical(request: Request, sid: int):
        with store.connect() as db:
            row = db.execute(
                "SELECT result FROM searches WHERE id=?", (sid,)
            ).fetchone()
            if not row:
                raise HTTPException(404, "Search not found.")
            result = json.loads(row[0])
            result["search_id"] = sid
        return page(
            request,
            "results.html",
            result=result,
            snapshot=result["snapshot"],
            values=result["query"],
            historical=True,
        )

    def details(db, aid):
        root = groups.case_id(db, aid)
        a = workflow.alert(db, aid)
        s = db.execute(
            "SELECT * FROM searches WHERE id=?", (a["search_id"],)
        ).fetchone()
        result = json.loads(s["result"])
        c = db.execute("SELECT * FROM cases WHERE id=?", (root,)).fetchone()
        rules = [
            dict(r)
            for r in db.execute(
                """SELECT id,reason,expires,ended,source,record_id FROM suppressions WHERE (case_id=? AND source=? AND record_id=?) OR id=? ORDER BY id""",
                (root, a["source"], a["record_id"], a["suppression_id"]),
            )
        ]
        returns = [
            dict(r)
            for r in db.execute(
                "SELECT actor,at,json_extract(detail,'$.reason') AS reason FROM audit WHERE action='decision.returned' AND subject=? ORDER BY id",
                (str(root),),
            )
        ]
        versions = [
            dict(r)
            for r in db.execute(
                "SELECT id,fmt,created FROM report_files WHERE kind='case' AND subject=? ORDER BY id DESC",
                (root,),
            )
        ]
        return dict(
            root=root,
            members=[
                dict(r)
                for r in db.execute(
                    "SELECT a.* FROM case_members m JOIN alerts a ON a.id=m.alert_id WHERE m.case_id=? ORDER BY a.id",
                    (root,),
                )
            ],
            report_versions=versions,
            returns=returns,
            a=a,
            c=dict(c) if c else None,
            hit=result["matches"][a["position"]],
            result=result,
            analyst=s["actor"],
            created=s["created"],
            team=team(db),
            rules=rules,
            decisions=workflow.DECISIONS,
        )

    @router.get("/api/v1/alerts/{aid}")
    def api_alert(aid: int):
        with store.connect() as db:
            return details(db, aid)

    def case_page(request, aid, error=None, status=200, entered=None):
        with store.connect() as db:
            data = details(db, aid)
        return page(
            request,
            "case.html",
            snapshot=data["result"]["snapshot"],
            **data,
            error=error,
            status=status,
            entered=entered or {},
        )

    @router.get("/alerts/{aid}")
    def show(request: Request, aid: int):
        return case_page(request, aid)

    def apply(request, aid, op, change):
        actor = person(request)
        if (
            op in {"approve", "return", "followup"}
            and request.state.user["role"] not in accounts.APPROVERS
        ):
            raise HTTPException(403, "An authorised reviewer must approve.")
        with store.connect(write=True) as db:
            requested = aid
            if op != "suppress":
                aid = groups.case_id(db, aid)
            if op == "open":
                workflow.open_case(db, aid, actor)
            elif op == "assign":
                workflow.assign(db, aid, actor, change.assignee)
            elif op == "decision":
                workflow.decide(db, aid, actor, change.decision, change.comment)
            elif op == "approve":
                workflow.approve(db, aid, actor)
            elif op == "return":
                workflow.return_for_review(db, aid, actor, change.comment)
            elif op == "followup":
                workflow.complete_followup(db, aid, actor, change.comment)
            elif op == "suppress":
                workflow.suppress(db, aid, actor, change.reason, change.expires)
            if op not in ("open", "suppress"):
                groups.propagate(db, aid, actor, op)
            return workflow.alert(db, requested)

    @router.post("/api/v1/alerts/{aid}/{op}")
    def api_change(request: Request, aid: int, op: Operation, change: Change):
        return apply(request, aid, op, change)

    @router.post("/alerts/{aid}/{op}")
    async def change(request: Request, aid: int, op: Operation):
        async with request.form(max_fields=5, max_files=0) as f:
            values = dict(f)
        if op == "suppress" and len(str(values.get("expires", ""))) == 10:
            values["expires"] += "T00:00:00+00:00"
        try:
            apply(request, aid, op, Change.model_validate(values))
        except HTTPException as exc:
            return case_page(request, aid, exc.detail, exc.status_code, values)
        except ValidationError:
            return case_page(
                request, aid, "Check the values and field lengths.", 422, values
            )
        return redirect(f"/alerts/{aid}")

    def audit_data(db, params):
        clauses = []
        args = []
        for key in ("actor", "action", "subject"):
            if params.get(key):
                clauses.append(key + "=?")
                args.append(params[key])
        try:
            before = int(params.get("before", 0))
            if before < 0:
                raise ValueError()
        except ValueError:
            raise HTTPException(422, "Invalid audit cursor.") from None
        if before:
            clauses.append("id<?")
            args.append(before)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        return [
            dict(r)
            for r in db.execute(
                "SELECT * FROM audit" + where + " ORDER BY id DESC LIMIT 51", args
            )
        ]

    @router.get("/api/v1/audit")
    def audit_api(request: Request):
        with store.connect() as db:
            rows = audit_data(db, request.query_params)
        return {
            "rows": rows[:50],
            "next_before": rows[49]["id"] if len(rows) > 50 else None,
        }

    @router.get("/audit")
    def audit_page(request: Request):
        with store.connect() as db:
            rows = audit_data(db, request.query_params)
            actions = [
                r[0]
                for r in db.execute("SELECT DISTINCT action FROM audit ORDER BY action")
            ]
        return page(
            request,
            "audit.html",
            rows=rows[:50],
            more=len(rows) > 50,
            actions=actions,
            params=request.query_params,
        )

    @router.get("/reports/archive/{rid}")
    def archived(request: Request, rid: int):
        with store.connect(write=True) as db:
            row = db.execute("SELECT * FROM report_files WHERE id=?", (rid,)).fetchone()
            if not row:
                raise HTTPException(404, "Report not found.")
            event(db, person(request), "report.download", rid, format=row["fmt"])
        return Response(
            row["bytes"],
            media_type=reports.MIME[row["fmt"]],
            headers={
                "Content-Disposition": f'attachment; filename="folio-report-{rid}.{row["fmt"]}"'
            },
        )

    @router.get("/reports/{kind}/{ident}/{fmt}")
    def report(request: Request, kind: str, ident: int, fmt: str):
        rid, blob = reports.export(store, kind, ident, fmt, person(request))
        return Response(
            blob,
            media_type=reports.MIME[fmt],
            headers={
                "Content-Disposition": f'attachment; filename="folio-{kind}-{ident}.{fmt}"',
                "Content-Location": f"/reports/archive/{rid}",
            },
        )

    return router
