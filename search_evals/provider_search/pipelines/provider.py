"""Everything the directories say about one provider, each fact with a document and page that prints it."""
from __future__ import annotations

import sqlite3

from provider_search.pipelines.plans import plans_of


def get(con: sqlite3.Connection, npi: str, limit: int = 20) -> dict | None:
    """The first `limit` offices (some chains have thousands); `offices_total` says how many there are. None if the NPI is in no directory."""
    total = con.execute("select count(*) from records where npi=? and npi<>''", (npi,)).fetchone()[0]
    if not total:
        return None
    rs = con.execute("select * from records where npi=? order by printed desc, id limit ?", (npi, limit)).fetchall()
    offices = []
    for r in rs:
        path, page = con.execute("select path, page from sources join documents on id=document where record=? order by document, page limit 1", (r["id"],)).fetchone()
        offices.append({"record": r["id"], "name": r["name"], "specialties": r["specialties"].split("; "), "address": r["address"], "city": r["city"], "state": r["state"], "zip": r["zip"],
                        "phones": r["phones"].split(), "accepting": r["accepting"] or "not printed", "languages": r["languages"], "group": r["group"],
                        "source": {"path": path, "page": page, "plans": plans_of(con, r["id"])}})
    return {"npi": npi, "offices_total": total, "offices": offices}
