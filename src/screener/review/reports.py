"""Render saved evidence and persist each exported revision for exact retrieval."""

import hashlib
import io
import json
import re
from pathlib import Path

from fastapi import HTTPException
from fpdf import FPDF
from fpdf.enums import XPos, YPos
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from screener.review.audit import event
from screener.review.groups import case_id
from screener.review.workflow import alert, case
from screener.storage import now

MIME = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def evidence(db, kind, ident):
    if kind == "case":
        ident = case_id(db, ident)
        case(db, ident)
        sid = alert(db, ident)["search_id"]
    elif kind == "search":
        sid = ident
    else:
        raise HTTPException(404, "Unknown report type.")
    s = db.execute("SELECT * FROM searches WHERE id=?", (sid,)).fetchone()
    if not s:
        raise HTTPException(404, "Search not found.")
    saved = json.loads(s["result"])
    body = {
        "Report": f"{kind.capitalize()} {ident}",
        "Search": sid,
        "Captured (UTC)": s["created"],
        "Screened by": s["actor"],
        "Submitted details": saved["query"],
        "Data release": saved["snapshot"],
        "Policy": json.loads(s["policy"]),
        "Threshold": saved["threshold"],
        "Engine": saved["engine"],
        "Referral count": len(saved["matches"]),
        "Candidate count": saved["candidate_count"],
        "Candidate limit reached": saved["limited"],
        "Highest score": saved["highest_score"],
        "Matches": [],
    }
    for key in ("providers", "groups", "trade", "monitoring"):
        if key in saved:
            body[key.capitalize()] = saved[key]
    if s["job"]:
        body.update({"Batch": s["job"], "File row": s["row_number"]})
    for a in db.execute(
        "SELECT * FROM alerts WHERE search_id=? ORDER BY position", (sid,)
    ):
        member_case = case_id(db, a["id"])
        if kind == "case" and member_case != ident:
            continue
        item = {
            "Alert": a["id"],
            "Assignee": a["assignee"],
            "Review status": a["state"],
            "Evidence": saved["matches"][a["position"]],
        }
        c = db.execute("SELECT * FROM cases WHERE id=?", (member_case,)).fetchone()
        if c:
            item["Case"] = dict(c)
            item["Decision history"] = [
                {
                    "At": r["at"],
                    "Actor": r["actor"],
                    "Event": r["action"],
                    **json.loads(r["detail"]),
                }
                for r in db.execute(
                    "SELECT * FROM audit WHERE subject=? AND action LIKE 'decision.%' ORDER BY id",
                    (str(member_case),),
                )
            ]
        if a["suppression_id"]:
            rule = db.execute(
                "SELECT id,actor,reason,created,expires,case_id FROM suppressions WHERE id=?",
                (a["suppression_id"],),
            ).fetchone()
            item["Suppression"] = dict(rule)
        body["Matches"].append(item)
    if kind == "search":
        for hit in saved["matches"]:
            if hit.get("existing_alert_id"):
                body["Matches"].append(
                    {
                        "Alert": hit["existing_alert_id"],
                        "Review status": "Previously referred",
                        "Evidence": hit,
                    }
                )
    return body


def fields(value, label=""):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from fields(v, f"{label} / {k}" if label else k)
    elif isinstance(value, list) and value:
        for n, v in enumerate(value, 1):
            yield from fields(v, f"{label} {n}")
    elif value not in (None, "", []):
        yield label, value


def summary(body):
    query = body["Submitted details"]
    yield "Report", body["Report"]
    yield "Submitted name or IMO", query.get("name") or query.get("id_value", "")
    yield "Screened by", body["Screened by"]
    yield "Captured (UTC)", body["Captured (UTC)"]
    yield "Provider", body["Data release"].get("provider", "Local index")
    yield "Data version", body["Data release"]["version"]
    yield "Policy", body["Policy"]["version"]
    yield "Referral threshold", body["Threshold"]
    yield "Referrals", body["Referral count"]
    for item in body["Matches"]:
        hit = item["Evidence"]
        yield "Listed name", hit["record"]["name"]
        yield "Score", hit["score"]
        yield "Review status", item["Review status"]
        for field, label in (
            ("decision", "Decision"),
            ("comment", "Reason"),
            ("decided_by", "Decision by"),
            ("proposed", "Decision time (UTC)"),
            ("approved_by", "Approved by"),
            ("approved", "Approval time (UTC)"),
        ):
            if item.get("Case", {}).get(field):
                yield label, item["Case"][field]


def report_book(body):
    book = Workbook()
    book.remove(book.active)
    for title, rows in (("Summary", summary(body)), ("Evidence", fields(body))):
        sheet = book.create_sheet(title)
        sheet.append(["Evidence field", "Historical value"])
        for label, value in rows:
            # Make nonprinting input visible and retain long source values across cells.
            if isinstance(value, str):
                value = re.sub(
                    r"[\x00-\x08\x0b\x0c\x0e-\x1f]",
                    lambda m: f"U+{ord(m[0]):04X}",
                    value,
                )
                parts = [value[n : n + 30000] for n in range(0, len(value), 30000)] or [
                    ""
                ]
            else:
                parts = [value]
            for n, part in enumerate(parts):
                sheet.append([label if not n else label + " (continued)", part])
                cell = sheet.cell(sheet.max_row, 2)
                if isinstance(part, str):
                    cell.data_type = "s"
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        sheet.column_dimensions["A"].width = 52
        sheet.column_dimensions["B"].width = 76
        for cell in sheet[1]:
            cell.font = Font(color="FFFFFF", bold=True)
            cell.fill = PatternFill("solid", fgColor="243440")
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue()


def render(body, fmt):
    if fmt == "xlsx":
        return report_book(body)
    pdf = FPDF()
    pdf.add_font("Evidence", fname=str(Path(__file__).parent / "fonts/DejaVuSans.ttf"))
    pdf.set_text_shaping(True)
    pdf.set_auto_page_break(True, 15)
    pdf.add_page()
    pdf.set_font("Evidence", size=16)
    pdf.cell(text="Folio screening evidence", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Evidence", size=10)
    for label, value in summary(body):
        pdf.multi_cell(0, 6, f"{label}: {value}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.add_page()
    pdf.set_font("Evidence", size=14)
    pdf.cell(text="Historical evidence", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    for label, value in fields(body):
        pdf.set_font("Evidence", size=8)
        pdf.set_text_color(65, 65, 65)
        pdf.multi_cell(0, 4, label, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_font("Evidence", size=10)
        pdf.set_text_color(10, 10, 10)
        pdf.multi_cell(0, 5, str(value), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(1)
    return bytes(pdf.output())


def export(store, kind, ident, fmt, actor):
    if fmt not in MIME:
        raise HTTPException(404, "Unknown report format.")
    with store.connect() as db:
        if not store.postgres:
            db.execute("BEGIN")
        body = evidence(db, kind, ident)
        key = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        params = (kind, ident, fmt, key)
        cached = db.execute(
            "SELECT id,bytes FROM report_files WHERE kind=? AND subject=? AND fmt=? AND evidence_digest=?",
            params,
        ).fetchone()
    payload = cached["bytes"] if cached else render(body, fmt)
    with store.connect(write=True) as db:
        if not cached:
            db.execute(
                "INSERT INTO report_files(kind,subject,fmt,evidence_digest,created,bytes) VALUES(?,?,?,?,?,?) ON CONFLICT(kind,subject,fmt,evidence_digest) DO NOTHING",
                (*params, now(), payload),
            )
            cached = db.execute(
                "SELECT id,bytes FROM report_files WHERE kind=? AND subject=? AND fmt=? AND evidence_digest=?",
                params,
            ).fetchone()
        event(
            db,
            actor,
            "report.export",
            f"{kind}/{ident}",
            format=fmt,
            archive=cached["id"],
        )
    return cached["id"], cached["bytes"]
