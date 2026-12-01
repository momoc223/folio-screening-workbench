"""Render saved evidence and persist each exported revision for exact retrieval."""
import hashlib
import json
from pathlib import Path
from fastapi import HTTPException
from fpdf import FPDF
from fpdf.enums import XPos,YPos
from screener.batch.files import spreadsheet
from screener.review.audit import event
from screener.review.workflow import case,alert
from screener.storage import now

MIME={"pdf":"application/pdf","xlsx":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}

def evidence(db,kind,ident):
    if kind=="case":
        case(db,ident)
        sid=alert(db,ident)["search_id"]
    elif kind=="search": sid=ident
    else: raise HTTPException(404,"Unknown report type.")
    s=db.execute("SELECT * FROM searches WHERE id=?",(sid,)).fetchone()
    if not s: raise HTTPException(404,"Search not found.")
    saved=json.loads(s["result"])
    body={"Report":f"{kind.capitalize()} {ident}","Search":sid,"Captured (UTC)":s["created"],
          "Screened by":s["actor"],"Submitted details":saved["query"],"Data release":saved["snapshot"],
          "Policy":json.loads(s["policy"]),"Threshold":saved["threshold"],"Engine":saved["engine"],
          "Candidate count":saved["candidate_count"],"Candidate limit reached":saved["limited"],
          "Highest score":saved["highest_score"],"Matches":[]}
    if s["job"]: body.update({"Batch":s["job"],"File row":s["row_number"]})
    for a in db.execute("SELECT * FROM alerts WHERE search_id=? ORDER BY position",(sid,)):
        if kind=="case" and a["id"]!=ident: continue
        item={"Alert":a["id"],"Review status":a["state"],"Evidence":saved["matches"][a["position"]]}
        c=db.execute("SELECT * FROM cases WHERE id=?",(a["id"],)).fetchone()
        if c:
            item["Case"]=dict(c)
            item["Decision history"]=[{"At":r["at"],"Actor":r["actor"],"Event":r["action"],**json.loads(r["detail"])}
                for r in db.execute("SELECT * FROM audit WHERE subject=? AND action LIKE 'decision.%' ORDER BY id",(str(a["id"]),))]
        if a["suppression_id"]:
            rule=db.execute("SELECT id,actor,reason,created,expires,case_id FROM suppressions WHERE id=?",(a["suppression_id"],)).fetchone()
            item["Suppression"]=dict(rule)
        body["Matches"].append(item)
    return body

def fields(value,label=""):
    if isinstance(value,dict):
        for k,v in value.items():
            yield from fields(v,f"{label} / {k}" if label else k)
    elif isinstance(value,list) and value:
        for n,v in enumerate(value,1):
            yield from fields(v,f"{label} {n}")
    elif value not in (None,"",[]):
        yield label,value

def render(body,fmt):
    rows=list(fields(body))
    if fmt=="xlsx": return spreadsheet("xlsx",[("Evidence field","Historical value"),*rows])
    pdf=FPDF()
    pdf.add_font("Evidence",fname=str(Path(__file__).parent/"fonts/DejaVuSans.ttf"))
    pdf.set_text_shaping(True)
    pdf.set_auto_page_break(True,15)
    pdf.add_page()
    pdf.set_font("Evidence",size=16)
    pdf.cell(text="Folio screening evidence",new_x=XPos.LMARGIN,new_y=YPos.NEXT)
    for label,value in rows:
        pdf.set_font("Evidence",size=8)
        pdf.set_text_color(65,65,65)
        pdf.multi_cell(0,4,label,new_x=XPos.LMARGIN,new_y=YPos.NEXT)
        pdf.set_font("Evidence",size=10)
        pdf.set_text_color(10,10,10)
        pdf.multi_cell(0,5,str(value),new_x=XPos.LMARGIN,new_y=YPos.NEXT)
        pdf.ln(1)
    return bytes(pdf.output())

def export(store,kind,ident,fmt,actor):
    if fmt not in MIME: raise HTTPException(404,"Unknown report format.")
    with store.connect() as db:
        db.execute("BEGIN")
        body=evidence(db,kind,ident)
        key=hashlib.sha256(json.dumps(body,sort_keys=True).encode()).hexdigest()
        params=(kind,ident,fmt,key)
        cached=db.execute("SELECT id,bytes FROM report_files WHERE kind=? AND subject=? AND fmt=? AND evidence_digest=?",params).fetchone()
    payload=cached["bytes"] if cached else render(body,fmt)
    with store.connect(write=True) as db:
        if not cached:
            db.execute("INSERT OR IGNORE INTO report_files(kind,subject,fmt,evidence_digest,created,bytes) VALUES(?,?,?,?,?,?)",(*params,now(),payload))
            cached=db.execute("SELECT id,bytes FROM report_files WHERE kind=? AND subject=? AND fmt=? AND evidence_digest=?",params).fetchone()
        event(db,actor,"report.export",f"{kind}/{ident}",format=fmt,archive=cached["id"])
    return cached["id"],cached["bytes"]
