"""Apply release grants using only the migration service account."""

from pathlib import Path
from screener.postgres import connect

if __name__ == "__main__":
    with connect(write=True) as db:
        db.raw.execute(Path("/opt/folio/grants.sql").read_text())
