"""Local batch routes. Uploaded subjects stay in POST bodies and the workflow database."""
import json
import os
import secrets
from pathlib import Path
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse, Response

from screener.batch.files import FIELDS, MAX_BYTES, TEMPLATE, parse_upload, spreadsheet
from screener.batch.jobs import draft, enqueue, get_job, map_rows
from screener.batch.results import BANDS, PAGE_SIZE, counts, export_rows, filters, result_rows
from screener.storage import APPETITES, active_policy, create_policy, policy_dict

MIMES={"csv":"text/csv; charset=utf-8","xlsx":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


def attachment(fmt,name,rows):
    if fmt not in MIMES:
        raise HTTPException(404)
    return Response(spreadsheet(fmt,rows),media_type=MIMES[fmt],headers={"Content-Disposition":f'attachment; filename="{name}.{fmt}"'})


def routes(store,provider,page):
    router=APIRouter()

    def known(db,job):
        try:
            return get_job(db,job)
        except KeyError as exc:
            raise HTTPException(404,"Batch not found") from exc

    def upload_page(request, error=None):
        with store.connect() as db:
            jobs=db.execute("SELECT id,filename,status,created FROM jobs ORDER BY created DESC").fetchall()
        return page(request,"batches.html",jobs=jobs,error=error,status=422 if error else 200)

    @router.get("/batches")
    def batches(request:Request):
        return upload_page(request)

    @router.get("/batches/template/{fmt}")
    def template(fmt:str):
        return attachment(fmt,"screening-template",TEMPLATE)

    @router.post("/batches")
    async def upload(request:Request):
        # Bound multipart transport before parsing or spooling. This also covers
        # requests with no Content-Length. The file's own limit is checked below.
        limit=MAX_BYTES+64*1024
        body=bytearray()
        async for chunk in request.stream():
            if len(body)+len(chunk)>limit:
                return upload_page(request,"Choose a file up to 12 MiB.")
            body.extend(chunk)
        async def receive():
            return {"type":"http.request","body":bytes(body),"more_body":False}
        bounded=Request(request.scope,receive)
        async with bounded.form(max_files=1,max_fields=1) as form:
            file=form.get("file")
            if not getattr(file,"filename",None):
                return upload_page(request,"Choose a CSV or XLSX file.")
            name=Path(file.filename.replace("\\","/")).name[:150]
            data=await file.read(MAX_BYTES+1)
        try:
            headers,rows=await run_in_threadpool(parse_upload,name,data)
            job=await run_in_threadpool(draft,store,name,headers,rows)
        except ValueError as exc:
            return upload_page(request,str(exc))
        return RedirectResponse(f"/batches/{job}/mapping",303)

    def mapping_page(request,job,error=None,selection=None):
        with store.connect() as db:
            item=known(db,job)
            if item["status"] not in ("draft","preview"):
                return RedirectResponse(f"/batches/{job}",303)
            sample=[json.loads(r[0]) for r in db.execute("SELECT raw FROM rows WHERE job=? ORDER BY n LIMIT 3",(job,))]
        headers=json.loads(item["headers"])
        if selection is None:
            selection=json.loads(item["mapping"]) if item["mapping"] else {
                k:i for i,h in enumerate(headers) for k in FIELDS if h.casefold()==k}
        return page(request,"mapping.html",item=item,headers=headers,sample=sample,fields=FIELDS,
                    selection=selection,error=error,status=422 if error else 200)

    @router.get("/batches/{job}/mapping")
    def mapping(request:Request,job:str):
        return mapping_page(request,job)

    @router.post("/batches/{job}/mapping")
    async def map_post(request:Request,job:str):
        with store.connect() as db:
            known(db,job)
        async with request.form() as form:
            try:
                selection={k:int(form[k]) for k in FIELDS if form.get(k)}
                await run_in_threadpool(map_rows,store,job,selection)
            except ValueError as exc:
                return mapping_page(request,job,str(exc))
        return RedirectResponse(f"/batches/{job}",303)

    @router.post("/batches/{job}/start")
    async def start(request:Request,job:str):
        with store.connect() as db:
            known(db,job)
        async with request.form() as form:
            try:
                await run_in_threadpool(enqueue,store,provider,job,form.get("appetite","standard"),form.get("preview",""))
            except ValueError as exc:
                raise HTTPException(422,str(exc)) from exc
        return RedirectResponse(f"/batches/{job}",303)

    @router.post("/batches/{job}/retry")
    def retry(job:str):
        with store.connect(write=True) as db:
            known(db,job)
            db.execute("UPDATE jobs SET status='queued',message='' WHERE id=? AND status='failed'",(job,))
        return RedirectResponse(f"/batches/{job}",303)

    @router.get("/api/v1/batches/{job}")
    def progress(job:str):
        with store.connect() as db:
            item=known(db,job)
            return {"status":item["status"],**counts(db,job)}

    @router.get("/batches/{job}/rows/{n}")
    def evidence(request:Request,job:str,n:int):
        with store.connect() as db:
            item=known(db,job)
            row=db.execute("SELECT result FROM rows WHERE job=? AND n=?",(job,n)).fetchone()
            if row is None or not row[0]:
                raise HTTPException(404,"Completed row not found")
            result=json.loads(row[0])
            snap=json.loads(item["snapshot"])
        return page(request,"results.html",result=result,snapshot=snap,values={},batch=item,row_number=n)

    @router.get("/batches/{job}/export/{fmt}")
    def export(request:Request,job:str,fmt:str):
        with store.connect() as db:
            item=known(db,job)
            if item["status"]!="completed":
                raise HTTPException(409,"Wait for the batch to complete.")
            try:
                return attachment(fmt,"screening-results",export_rows(db,item,filters(request.query_params)))
            except ValueError as exc:
                raise HTTPException(422,str(exc)) from exc

    @router.get("/batches/{job}")
    def detail(request:Request,job:str,p:int=1):
        if not 1<=p<=1000000:
            raise HTTPException(422,"Invalid page number")
        with store.connect() as db:
            item=known(db,job)
            if item["status"]=="draft":
                return RedirectResponse(f"/batches/{job}/mapping",303)
            count=counts(db,job)
            preview=db.execute("SELECT n,error FROM rows WHERE job=? AND error IS NOT NULL ORDER BY n LIMIT ? OFFSET ?",
                               (job,PAGE_SIZE,(p-1)*PAGE_SIZE)).fetchall()
            examples=db.execute("SELECT n,query FROM rows WHERE job=? AND query IS NOT NULL ORDER BY n LIMIT 3",(job,)).fetchall()
            try:
                options=filters(request.query_params)
            except ValueError as exc:
                raise HTTPException(422,str(exc)) from exc
            rows=list(result_rows(db,job,options,p)) if item["status"]=="completed" else []
            topics=[r[0] for r in db.execute("""SELECT DISTINCT j.value FROM outcomes o,json_each(o.topics) j WHERE job=? ORDER BY 1""",(job,))]
        return page(request,"batch.html",item=item,count=count,invalid=preview,
                    examples=[(r[0],json.loads(r[1])) for r in examples],options=options,bands=BANDS,topics=topics,
                    policy=json.loads(item["policy"]) if item["policy"] else None,
                    rows=rows[:PAGE_SIZE],more=len(rows)>PAGE_SIZE,p=p,querystring=urlencode(options),
                    more_invalid=count["invalid"]>p*PAGE_SIZE,appetites=APPETITES)

    def policies_page(request,error=None,status=200):
        with store.connect() as db:
            versions=[policy_dict(r) for r in db.execute("SELECT * FROM policies ORDER BY created DESC,appetite")]
            active=[active_policy(db,a)["version"] for a in APPETITES]
        return page(request,"policies.html",versions=versions,active=active,
                    configured=bool(os.getenv("FOLIO_ADMIN_TOKEN")),author=os.getenv("FOLIO_ADMIN_AUTHOR","Local administrator"),
                    error=error,status=status,appetites=APPETITES)

    @router.get("/policies")
    def policies(request:Request):
        return policies_page(request)

    @router.post("/policies")
    async def new_policy(request:Request):
        secret=os.getenv("FOLIO_ADMIN_TOKEN")
        async with request.form() as form:
            if not secret or not secrets.compare_digest(secret.encode(),str(form.get("token","")).encode()):
                return policies_page(request,"Administrator credential required.",403)
            try:
                cutoffs={k:int(form.get(k,"")) for k in ("Person","Organization","Vessel")}
                create_policy(store,form.get("appetite",""),cutoffs,os.getenv("FOLIO_ADMIN_AUTHOR","Local administrator"),
                              form.get("reason",""),form.get("effective",""))
            except ValueError as exc:
                return policies_page(request,str(exc),422)
        return RedirectResponse("/policies",303)
    return router
