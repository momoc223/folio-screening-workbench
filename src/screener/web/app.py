import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from screener.datasets import configured_collection, ensure_demo, provider
from screener.domain import Query
from screener.matching.score import screen
from screener.web.forms import FIELDS, field_errors, parse_form

BASE = Path(__file__).parent
templates = Jinja2Templates(directory=str(BASE / "templates"))


def create_app(p=None):
    p = p or provider()

    @asynccontextmanager
    async def lifespan(app):
        ensure_demo(p)
        yield

    app = FastAPI(
        title="Folio Screening Workbench",
        version="0.1.1",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )
    app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")

    @app.middleware("http")
    async def protect(request, call_next):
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
        return response

    @app.get("/health")
    def health():
        try:
            return {"status": "ok", "version": p.snapshot()["version"]}
        except (OSError, ValueError, sqlite3.Error):
            return JSONResponse({"status": "unavailable"}, status_code=503)

    @app.get("/api/v1/dataset")
    def dataset():
        return p.snapshot()

    @app.post("/api/v1/search")
    def api_search(query: Query):
        return screen(p, query)

    def page(request, template, *, snapshot=None, status=200, **context):
        return templates.TemplateResponse(
            request=request,
            name=template,
            context=dict(snap=snapshot or p.snapshot(), **context),
            status_code=status,
        )

    @app.get("/")
    def home(request: Request):
        return page(request, "search.html", values={"kind": "Person"}, errors={})

    @app.get("/coverage")
    def coverage(request: Request):
        return page(request, "coverage.html", configured=configured_collection())

    @app.post("/search")
    async def search(request: Request):
        async with request.form(max_fields=10, max_files=0) as data:
            values = dict(data)
        try:
            query = parse_form(values)
        except ValidationError as exc:
            return page(
                request,
                "search.html",
                values=values,
                errors=field_errors(exc, values),
                status=422,
            )
        result = await run_in_threadpool(screen, p, query)
        return page(
            request,
            "results.html",
            values={field: values[field] for field in FIELDS if values.get(field)},
            result=result,
            snapshot=result["snapshot"],
        )

    @app.post("/search/edit", include_in_schema=False)
    async def edit_search(request: Request):
        async with request.form(max_fields=10, max_files=0) as data:
            values = {field: data[field] for field in FIELDS if data.get(field)}
        return page(request, "search.html", values=values, errors={})

    return app


app = create_app()
