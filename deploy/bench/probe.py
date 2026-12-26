"""Runs in the cluster. Reads one job from standard input, asks one agent some questions, prints one JSON line for each.

{"agent": "a-0", "url": "http://...", "target": "united/a-0" or null, "session": "" , "questions": [...], "patience": 90}"""
import http.client
import json
import ssl
import sys
import time
from urllib.parse import urlsplit

job = json.load(sys.stdin)
url, session = urlsplit(job["url"]), job.get("session", "")
headers = {"Host": "agent", "Content-Type": "application/json"} | ({"ate-target-actor": job["target"]} if job.get("target") else {})


def connect():
    if url.scheme == "http":
        return http.client.HTTPConnection(url.hostname, url.port or 80, timeout=60)
    tls = ssl.create_default_context(cafile="/run/router-client/router-ca.pem")          # Substrate's router asks for a client certificate
    tls.load_cert_chain("/run/router-client/credential-bundle.pem")
    return http.client.HTTPSConnection(url.hostname, url.port or 443, timeout=60, context=tls)


def ask(question: str) -> dict:
    """The time a user waits, with every retry in it. A busy pool answers 503, and then a client has to come back."""
    start, tries, last = time.perf_counter(), 0, ""
    while True:
        tries += 1
        try:
            con = connect()
            con.request("POST", "/api/chat", json.dumps({"message": question, "session": session}), headers)
            r = con.getresponse()
            if r.status == 200:
                events = [json.loads(x) for x in r.read().splitlines()]
                got = next((e["session"] for e in events if e["type"] == "session"), "")
                done = any(e["type"] == "end" and e["status"] == "done" for e in events)
                return {"ok": done, "ms": round(1000 * (time.perf_counter() - start), 1), "tries": tries, "session": got, "remembered": bool(session) and got == session}
            last = f"{r.status} {r.read(200).decode(errors='replace')}"
            if r.status not in (429, 502, 503, 504):
                break
        except (OSError, http.client.HTTPException) as e:
            last = f"{type(e).__name__}: {e}"
        if time.perf_counter() - start > job.get("patience", 90):
            break
        time.sleep(min(.05 * 2 ** tries, 1))
    return {"ok": False, "ms": round(1000 * (time.perf_counter() - start), 1), "tries": tries, "session": session, "remembered": False, "error": last}


for q in job["questions"]:
    out = ask(q)
    session = out["session"]
    print(json.dumps({"agent": job["agent"], **out}), flush=True)
