import csv
import io
from datetime import datetime

import pytest
from openpyxl import Workbook, load_workbook

from screener.batch.files import TEMPLATE, parse_upload, spreadsheet


def workbook(rows, extra=False):
    book = Workbook()
    for row in rows:
        book.active.append(row)
    if extra:
        book.create_sheet("Other")
    buf = io.BytesIO()
    book.save(buf)
    return buf.getvalue()


@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_template_roundtrip(fmt):
    headers, rows = parse_upload("template." + fmt, spreadsheet(fmt, TEMPLATE))
    assert headers == list(TEMPLATE[0])
    assert [v for _, v in rows] == [list(v) for v in TEMPLATE[1:]]


@pytest.mark.parametrize(
    "filename,data",
    [
        ("file.xls", b"name\nAlpha"),
        ("bad.csv", b"Name,name\na,b"),
        ("bad.csv", b'name\n"unterminated'),
        ("bad.csv", b"name\na,b"),
        ("bad.csv", b"name\n"),
        ("bad.csv", b"name\n\xff"),
        ("empty.xlsx", b"bad"),
        ("long.csv", b"name\n" + b"x" * 1001),
    ],
)
def test_reject_bad_upload(filename, data):
    with pytest.raises(ValueError):
        parse_upload(filename, data)


def test_xlsx_types_and_dimensions():
    data = workbook([["name", "dob"], ["Demo name", datetime(1982, 1, 1)]])
    assert parse_upload("a.xlsx", data)[1][0][1][1] == "1982-01-01"
    for bad in (workbook([["name"], ["=1+1"]]), workbook([["name"]], True)):
        with pytest.raises(ValueError):
            parse_upload("bad.xlsx", bad)


def test_limits_and_blank_rows(monkeypatch):
    assert parse_upload("a.csv", b"name\n\nThird")[1] == [(3, ["Third"])]
    monkeypatch.setattr("screener.batch.files.MAX_ROWS", 1)
    with pytest.raises(ValueError):
        parse_upload("a.csv", b"name\na\nb")
    monkeypatch.setattr("screener.batch.files.MAX_BYTES", 4)
    with pytest.raises(ValueError):
        parse_upload("a.csv", b"name\na")


def test_safe_exports_protect_every_text_cell():
    values = [
        "=1+1",
        "  +1",
        "-1",
        "@item",
        "\tplain",
        "\nitem",
        "＝1+1",
        "'=1+1",
        'a,"b"',
        "Northglass",
        42,
    ]
    csv_cells = next(
        csv.reader(io.StringIO(spreadsheet("csv", [values]).decode("utf-8-sig")))
    )
    assert all(s.startswith("[text] ") for s in csv_cells[:8])
    assert csv_cells[8:] == ['a,"b"', "Northglass", "42"]
    book = load_workbook(io.BytesIO(spreadsheet("xlsx", [values])))
    cells = next(book.active.rows)
    assert [c.value for c in cells] == values
    assert all(c.data_type == "s" for c in cells[:-1])
    assert cells[-1].data_type == "n"
