import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fastapi import Query as QueryParam
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from screener.batch.jobs import Worker
from screener.datasets import configured_collection, ensure_demo, provider
from screener.domain import Query, query_from_fields
from screener.providers.adapters import NAMES, selected
from screener.providers.screening import screen_selected
from screener.review.accounts import authorize
from screener.review.workflow import save_search
from screener.storage import APPETITES, Store, active_policy
from screener.web.batches import routes
from screener.web.forms import FIELDS, field_errors
from screener import oidc
from screener.web.operations import operations
from screener.web.review import review_routes

BASE = Path(__file__).parent
templates = Jinja2Templates(directory=str(BASE / "templates"))


def score_text(value):
    return "—" if value is None else f"{value:g}/100"


def display_time(value):
    """Render local evidence timestamps in UTC, preserving date-only precision."""
    if not value:
        return "Unknown"
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return value
    if parsed.tzinfo:
        parsed = parsed.astimezone(UTC)
    day = f"{parsed.day} {parsed:%b %Y}"
    return day if len(value) == 10 else f"{day}, {parsed:%H:%M} UTC"


templates.env.filters.update(
    source_label=lambda value: "Demo data" if value == "Local demo" else value,
    display_time=display_time,
    score_text=score_text,
    row_word=lambda n: "row" if n == 1 else "rows",
)


def create_app(p=None):
    p = p or provider()

    store = Store(p.directory)

    @asynccontextmanager
    async def lifespan(app):
        ensure_demo(p)
        store.initialize()
        worker = Worker(store, p)
        worker.thread.start()
        try:
            yield
        finally:
            worker.close()

    app = FastAPI(
        title="Folio Screening Workbench",
        version="1.0.0",
        dependencies=[Depends(authorize)],
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )
    app.state.store = store
    app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")

    @app.middleware("http")
    async def protect(request, call_next):
        origin = request.headers.get("origin")
        fetch_site = request.headers.get("sec-fetch-site")
        # Browsers can send Origin: null on same-origin forms under no-referrer.
        # Fetch Metadata distinguishes these forms from cross-site submissions.
        local_form = origin == "null" and fetch_site == "same-origin"
        if request.method == "POST" and (
            (
                os.getenv("FOLIO_SECURE_COOKIE") == "1"
                and not origin
                and fetch_site != "same-origin"
                and request.headers.get("x-folio-request") != "1"
            )
            or fetch_site == "cross-site"
            or (
                origin
                and origin
                != os.getenv("FOLIO_PUBLIC_ORIGIN", str(request.base_url).rstrip("/"))
                and not local_form
            )
        ):
            return JSONResponse(
                {"detail": "Submit the form from this workbench."}, status_code=403
            )
        response = await call_next(request)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "X-Frame-Options": "DENY",
                "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; form-action 'self'; base-uri 'none'",
            }
        )
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=()"
        )
        if os.getenv("FOLIO_SECURE_COOKIE") == "1":
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @app.get("/health")
    def health():
        try:
            with store.connect() as db:
                db.execute("SELECT 1 FROM settings").fetchone()
            return {"status": "ok", "version": p.snapshot()["version"]}
        except Exception:  # Avoid exposing dependency errors or connection details.
            return JSONResponse({"status": "unavailable"}, status_code=503)

    @app.get("/api/v1/dataset")
    def dataset():
        return p.snapshot()

    def run_search(query, appetite, actor, keys=None):
        with store.connect() as db:
            policy = active_policy(db, appetite)
        result = screen_selected(p, query, policy, keys)
        with store.connect(write=True) as db:
            result["search_id"] = save_search(db, actor, result, policy)
        return result

    @app.post("/api/v1/search")
    def api_search(
        request: Request,
        query: Query,
        appetite: Literal["strict", "standard", "relaxed"] = "standard",
        providers: list[str] | None = QueryParam(None),
    ):
        try:
            keys = selected(providers)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return run_search(query, appetite, request.state.user["username"], keys)

    def page(request, template, *, snapshot=None, status=200, **context):
        result = context.get("result", {})
        if template == "results.html" and result.get("search_id"):
            with store.connect() as db:
                context["report_versions"] = db.execute(
                    "SELECT id,fmt,created FROM report_files WHERE kind='search' AND subject=? ORDER BY id DESC",
                    (result["search_id"],),
                ).fetchall()
                context["linked_alerts"] = {
                    r["position"]: dict(r)
                    for r in db.execute(
                        "SELECT a.id,a.position,a.state,m.case_id FROM alerts a LEFT JOIN case_members m ON a.id=m.alert_id WHERE a.search_id=?",
                        (result["search_id"],),
                    )
                }
        return templates.TemplateResponse(
            request=request,
            name=template,
            context=dict(
                snap=snapshot or p.snapshot(),
                oidc_enabled=bool(oidc.issuer()),
                provider_names=NAMES,
                user=getattr(request.state, "user", None),
                **context,
            ),
            status_code=status,
        )

    @app.get("/")
    def home(request: Request):
        if request.state.user["role"] == "Auditor":
            from fastapi.responses import RedirectResponse

            return RedirectResponse("/queue", 303)
        return page(request, "search.html", values={"kind": "Person"}, errors={})

    @app.get("/coverage")
    def coverage(request: Request):
        return page(request, "coverage.html", configured=configured_collection())

    @app.post("/search")
    async def search(request: Request):
        async with request.form(max_fields=24, max_files=0) as data:
            values = dict(data)
            keys = (
                data.getlist("providers")
                if "provider_form" in data or "providers" in data
                else ["local"]
            )
            values.pop("providers", None)
            values.pop("provider_form", None)
            try:
                keys = selected(keys)
            except ValueError as exc:
                return page(
                    request,
                    "search.html",
                    values=values,
                    errors={"providers": str(exc)},
                    selected_keys=keys,
                    status=422,
                )
        try:
            appetite = values.get("appetite", "standard")
            if appetite not in APPETITES:
                raise HTTPException(422, "Choose a valid appetite")
            query = query_from_fields(
                {k: v for k, v in values.items() if k != "appetite"}
            )
        except ValidationError as exc:
            return page(
                request,
                "search.html",
                values=values,
                errors=field_errors(exc, values),
                selected_keys=keys,
                status=422,
            )
        result = await run_in_threadpool(
            run_search, query, appetite, request.state.user["username"], keys
        )
        return page(
            request,
            "results.html",
            values={
                field: values[field]
                for field in (*FIELDS, "appetite")
                if values.get(field)
            },
            result=result,
            selected_keys=keys,
            snapshot=result["snapshot"],
        )

    @app.post("/search/edit", include_in_schema=False)
    async def edit_search(request: Request):
        async with request.form(max_fields=24, max_files=0) as data:
            values = {
                field: data[field] for field in (*FIELDS, "appetite") if data.get(field)
            }
        return page(
            request,
            "search.html",
            values=values,
            errors={},
            selected_keys=data.getlist("providers") or ["local"],
        )

    app.include_router(oidc.route_set(store))
    app.include_router(operations(store, p, page))
    app.include_router(review_routes(store, page))
    app.include_router(routes(store, p, page))
    return app


app = create_app()
