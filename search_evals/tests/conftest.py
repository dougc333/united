"""A small made-up directory, in the same table layout as providers.db. The numbers are not real providers."""
import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from provider_search import adapters  # noqa: E402
from provider_search.data import plain, read_only  # noqa: E402

ROWS = [  # name, npi, specialty, address, city, state, zip, phone, accepting, notes, problems, path, page
    ("Testperson, Anna B, MD, (F), B", "1000000001", "Cardiology / Cardiología", "10 Main St Ste 1", "Springfield", "TX", "75001", "(555) 555-0101", "Accepting New Patients", "", "", "a.pdf", 5),
    ("Testperson, Anna B, MD, (F), B", "1000000001", "Cardiology", "10 Main St Ste 1", "Springfield", "TX", "75001", "(555) 555-0101", "Accepting New Patients", "", "", "b.pdf", 7),
    ("Testperson, Anna, MD, F", "1000000001", "Cardiology", "99 Oak Ave", "Shelbyville", "TX", "75002", "(555) 555-0102", "", "", "", "a.pdf", 6),
    ("Samplewicz, Carl, DO, M", "1000000002", "Cardiology", "12 Main St", "Springfield", "TX", "75001", "(555) 555-0103", "Accepting Existing Patients Only", "", "", "a.pdf", 5),
    ("Fakename, Dora, MD, F", "1000000003", "Pediatrics", "14 Main St", "Springfield", "TX", "75001", "(555) 555-0104", "", "3", "", "a.pdf", 8),
    ("Fakename, Dora, NP, F", "1000000004", "Nurse Practitioner", "5 Elm St", "Capital City", "TX", "75003", "(555) 555-0105", "", "", "", "a.pdf", 9),
    ("Springfield Test Clinic", "", "Clinic", "1 Elm St", "Springfield", "TX", "75001", "(555) 555-0106", "", "", "", "a.pdf", 9),
    ("Broken, Row, MD, M", "1000000005", "Cardiology", "7 Bad St", "Ogdenville", "TX", "75004", "(555) 555-0107", "", "", "text in no field", "a.pdf", 10)]


def make_directory(path: Path, rows=ROWS) -> Path:
    db = sqlite3.connect(path)
    db.execute('create table rows(id integer primary key, path, page int, name, "group", npi, provider_id, specialty, county, address, city, state, zip, phone, notes, accepting, fields, problems, same)')
    db.execute("create table pages(path, page int, kind, rows int, missed, problems)")
    for name, npi, sp, ad, city, st, z, ph, acc, notes, problems, doc, page in rows:
        db.execute("insert into rows values(null,?,?,?,'',?,'',?,'',?,?,?,?,?,?,?,?,?,?)", (doc, page, name, npi, sp, ad, city, st, z, ph, notes, acc, json.dumps({"languages": "Spanish"}), problems,
                                                                                         "|".join([npi, plain(name)[:8], plain(ad), z])))
    for doc, page in sorted({(r[-2], r[-1]) for r in rows}):
        db.execute("insert into pages values(?,?,'list',1,'{\"npi\": 0}','')", (doc, page))
    db.commit()
    db.close()
    return path


@pytest.fixture(scope="session")
def con(tmp_path_factory):
    d = tmp_path_factory.mktemp("index")
    adapters.run_build_index([make_directory(d / "providers.db")], d / "index.db")
    return read_only(d / "index.db")
