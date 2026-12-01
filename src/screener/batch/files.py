"""Bounded, local spreadsheet ingestion. Formulas are never evaluated."""

import csv
import io
import unicodedata
import zipfile
from datetime import date, datetime
from pathlib import Path
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from openpyxl import Workbook, load_workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.utils.exceptions import InvalidFileException

MAX_BYTES = 12 * 1024 * 1024
MAX_ROWS = 25000
MAX_COLS = 40
MAX_CELL = 1000
FIELDS = ("name", "kind", "dob", "country", "gender", "id_value", "issuer", "customer_ref")
TEMPLATE = [
    FIELDS,
    ("Northglass Dawn", "Vessel", "", "PA", "", "9876543", "", "DEMO-SHIP-1"),
    ("محمد ولد النوري", "Person", "1974", "MR", "", "", "", "DEMO-PERSON-2"),
]


def excel_rows(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if (
            sum(f.file_size for f in archive.infolist()) > 64 * 1024 * 1024
            or len(archive.infolist()) > 500
        ):
            raise ValueError("The expanded workbook is too large.")
        if any(
            f.filename.lower().endswith("vbaproject.bin") for f in archive.infolist()
        ):
            raise ValueError("Use a workbook without macros.")
    book = load_workbook(
        io.BytesIO(data), read_only=True, data_only=False, keep_links=False
    )
    try:
        if len(book.worksheets) != 1:
            raise ValueError("Use a workbook with one worksheet.")
        sheet = book.worksheets[0]
        if (sheet.max_column or 0) > MAX_COLS or (sheet.max_row or 0) > MAX_ROWS + 1:
            raise ValueError("Workbook exceeds the row or column limit.")
        # Some workbook writers record an incorrect dimension in the sheet header.
        sheet.reset_dimensions()
        for row in sheet.iter_rows():
            if any(c.data_type in {"f", "e"} for c in row):
                raise ValueError(
                    "Replace spreadsheet formulas and error cells with text values."
                )
            yield [
                c.value.date().isoformat()
                if isinstance(c.value, datetime)
                else c.value.isoformat()
                if isinstance(c.value, date)
                else ""
                if c.value is None
                else str(c.value)
                for c in row
            ]
    finally:
        book.close()


def parse_upload(filename, data):
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Choose a non-empty CSV or XLSX file up to 12 MiB.")
    ext = Path(filename).suffix.lower()
    if ext not in {".csv", ".xlsx"}:
        raise ValueError("Choose a .csv or .xlsx file.")
    try:
        stream = (
            csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
            if ext == ".csv"
            else excel_rows(data)
        )
        headers = [str(v).strip() for v in next(stream, [])]
        if not 1 <= len(headers) <= MAX_COLS or any(
            not v or len(v) > 100 for v in headers
        ):
            raise ValueError(
                "Supply 1–40 named columns, with headings of up to 100 characters."
            )
        if len(set(v.casefold() for v in headers)) != len(headers):
            raise ValueError("Give every column a unique heading.")
        rows = []
        for n, cells in enumerate(stream, 2):
            if n > MAX_ROWS + 1:
                raise ValueError("A file can contain up to 25,000 data rows.")
            if len(cells) > len(headers) or any(len(v) > MAX_CELL for v in cells):
                raise ValueError(
                    f"Row {n} exceeds its header width or the 1,000-character cell limit."
                )
            if any(any(ord(c) < 32 and c not in "\n\r\t" for c in v) for v in cells):
                raise ValueError(f"Remove control characters from row {n}.")
            if any(v.strip() for v in cells):
                rows.append((n, cells + [""] * (len(headers) - len(cells))))
        if not rows:
            raise ValueError("Add at least one data row beneath the header.")
        return headers, rows
    except (
        UnicodeError,
        csv.Error,
        zipfile.BadZipFile,
        InvalidFileException,
        KeyError,
        ParseError,
        DefusedXmlException,
        EOFError,
        OSError,
        IndexError,
    ) as exc:
        raise ValueError(
            "The file could not be read. Use UTF-8 CSV or a valid XLSX workbook."
        ) from exc


def safe_text(value):
    if not isinstance(value, str):
        return value
    # Check the compatibility-normalized prefix only; preserve the original text.
    normalized = unicodedata.normalize("NFKC", value).lstrip("\ufeff \t\r\n\v\f'")
    if normalized[:1] in {"=", "+", "-", "@"} or value.startswith(("\t", "\r", "\n")):
        return "[text] " + value
    return value


def write_spreadsheet(fmt, rows, output):
    if fmt == "csv":
        text = io.TextIOWrapper(output, encoding="utf-8-sig", newline="")
        try:
            writer = csv.writer(text, quoting=csv.QUOTE_ALL)
            writer.writerows([safe_text(v) for v in row] for row in rows)
        finally:
            text.flush()
            text.detach()
        return
    if fmt != "xlsx":
        raise ValueError("Choose CSV or XLSX.")
    book = Workbook(write_only=True)
    rows = iter(rows)
    header = next(rows)
    sheet = book.create_sheet("Screening")

    def append(sheet, row):
        cells = []
        for value in row:
            cell = WriteOnlyCell(sheet, value=value)
            if isinstance(value, str):
                cell.data_type = "s"
            cells.append(cell)
        sheet.append(cells)

    append(sheet, header)
    for index, row in enumerate(rows):
        if index and index % 1048575 == 0:
            sheet = book.create_sheet("Screening " + str(index // 1048575 + 1))
            append(sheet, header)
        append(sheet, row)
    book.save(output)


def spreadsheet(fmt, rows):
    output = io.BytesIO()
    write_spreadsheet(fmt, rows, output)
    return output.getvalue()
