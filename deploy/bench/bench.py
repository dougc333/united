"""The same work on plain Kubernetes and on Agent Substrate, one after the other. Called by ../deploy.sh compare.

N agents each talk to one user. Only a few users are active at the same time; the others are away. Then every user comes back.
- Kubernetes: one pod for each agent, always on. Extra round: all pods off and on again, the usual way to stop paying for idle ones.
- Substrate: a few workers. An agent is put to sleep when its user stops, and the next question wakes it.
Times of questions are taken inside the cluster. Times of sleeping and creating are taken from the Mac and include the tool's own start."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from statistics import median

DEPLOY = Path(__file__).resolve().parent.parent
RESULTS = DEPLOY / "results"
FIRST = ["Only look in Texas.", "Which cardiology providers are there in Houston, TX?", "Which pediatrics providers are there in Dallas, TX?", "Which dermatology providers are there in Austin, TX?"]
AGAIN = ["Which cardiology providers are there in San Antonio, TX?"]


def run(*cmd: str, text: str | None = None, ok: bool = False) -> str:
    r = subprocess.run(cmd, input=text, capture_output=True, text=True, cwd=DEPLOY)
    if r.returncode and not ok:
        raise SystemExit(f"{' '.join(cmd)[:200]}\n{r.stderr.strip()[-1500:]}")
    return r.stdout


def timed(do) -> float:
    start = time.perf_counter()
    do()
    return round(time.perf_counter() - start, 2)


def spread(values: list[float]) -> dict:
    v = sorted(values)
    return {"half": round(median(v), 1), "95%": round(v[min(len(v) - 1, int(.95 * len(v)))], 1), "most": round(v[-1], 1), "n": len(v)} if v else {}


def ask(side: str, agent: str, questions: list[str], session: str = "") -> list[dict]:
    place = {"url": f"http://{agent}.united-agent.united-k8s.svc.cluster.local:8080"} if side == "k8s" else {"url": "https://atenet-router.ate-system.svc", "target": f"united/{agent}"}
    out = run("kubectl", "exec", "-i", "-n", "united-bench", f"probe-{side}", "--", "python", "/probe/probe.py", text=json.dumps({"agent": agent, "session": session, "questions": questions, **place}))
    return [json.loads(x) for x in out.splitlines()]


def amount(x: str) -> float:
    """'250m' -> 0.25, '512Mi' -> bytes"""
    for unit, n in {"Ki": 2**10, "Mi": 2**20, "Gi": 2**30, "m": .001}.items():
        if x.endswith(unit):
            return float(x[:-len(unit)]) * n
    return float(x)


def reserved(namespace: str) -> dict:
    """What the pods of a namespace hold, used or not. This is what fills the nodes, and nodes are what you pay for."""
    pods = [p for p in json.loads(run("kubectl", "get", "pods", "-n", namespace, "-o", "json"))["items"] if p["status"]["phase"] == "Running"]
    asked = [c.get("resources", {}).get("requests", {}) for p in pods for c in p["spec"]["containers"]]
    top = [x.split() for x in run("kubectl", "top", "pods", "-n", namespace, "--no-headers", ok=True).splitlines()]
    return {"pods": len(pods), "cpus": round(sum(amount(a.get("cpu", "0")) for a in asked), 2), "gib": round(sum(amount(a.get("memory", "0")) for a in asked) / 2**30, 2),
            "used_cpus": round(sum(amount(t[1]) for t in top), 3) if top else None, "used_gib": round(sum(amount(t[2]) for t in top) / 2**30, 2) if top else None}


def seconds_to_ready() -> list[float]:
    when = lambda t: datetime.fromisoformat(t.replace("Z", "+00:00"))  # noqa: E731
    pods = json.loads(run("kubectl", "get", "pods", "-n", "united-k8s", "-l", "app=united-agent", "-o", "json"))["items"]
    return [(when(next(c["lastTransitionTime"] for c in p["status"]["conditions"] if c["type"] == "Ready" and c["status"] == "True")) - when(p["metadata"]["creationTimestamp"])).total_seconds() for p in pods]


def work(side: str, agents: list[str], active: int, after) -> dict:
    """Every agent: a first question, three more, and then its user goes away. Later every user comes back."""
    def first(a):
        rows = ask(side, a, FIRST)
        return rows, after(a)

    def again(a):
        rows = ask(side, a, AGAIN, sessions[a])
        return rows, after(a)

    with ThreadPoolExecutor(active) as pool:
        one = list(pool.map(first, agents))
        sessions = {a: rows[-1]["session"] for a, (rows, _) in zip(agents, one)}
        print("  everybody is away; waiting 90 seconds, so that the measured use is that of idle agents")
        time.sleep(90)
        idle = reserved("united-k8s" if side == "k8s" else "united-substrate")
        two = list(pool.map(again, agents))
    rows = [r for got, _ in one + two for r in got]
    return {"first_question_ms": spread([r[0]["ms"] for r, _ in one]), "next_questions_ms": spread([x["ms"] for r, _ in one for x in r[1:]]), "back_after_a_break_ms": spread([r[0]["ms"] for r, _ in two]),
            "remembered_after_a_break": f"{sum(r[0]['remembered'] for r, _ in two)} of {len(two)}", "failed": sum(not r["ok"] for r in rows), "errors": sorted({r["error"] for r in rows if r.get("error")})[:3],
            "came_back_more_than_once": sum(r["tries"] > 1 for r in rows), "idle": idle, "sleep_s": spread([s for _, s in one + two if s is not None]), "sessions": sessions}


def k8s(o) -> dict:
    agents = [f"united-agent-{i}" for i in range(o.agents)]
    if run("kubectl", "get", "statefulset", "united-agent", "-n", "united-k8s", "--ignore-not-found"):
        raise SystemExit("It is deployed already, so the time to deploy can't be measured. Run: ./deploy.sh remove k8s")
    run("./deploy.sh", "probe", "k8s")
    print(f"Kubernetes: {o.agents} pods")
    out = {"deploy_s": timed(lambda: run("./deploy.sh", "k8s", str(o.agents)))}
    out |= work("k8s", agents, o.active, lambda a: None)
    print("  all pods off and on again")
    run("kubectl", "scale", "statefulset/united-agent", "-n", "united-k8s", "--replicas", "0")
    run("kubectl", "wait", "--for=delete", "pod", "-l", "app=united-agent", "-n", "united-k8s", "--timeout", "5m")
    run("kubectl", "scale", "statefulset/united-agent", "-n", "united-k8s", "--replicas", str(o.agents))
    run("kubectl", "rollout", "status", "statefulset/united-agent", "-n", "united-k8s", "--timeout", "15m")
    ready = spread(seconds_to_ready())
    with ThreadPoolExecutor(o.active) as pool:
        rows = [r[0] for r in pool.map(lambda a: ask("k8s", a, AGAIN, out["sessions"][a]), agents)]
    return out | {"off_and_on": {"pod_start_s": ready, "remembered": f"{sum(r['remembered'] for r in rows)} of {len(rows)}"}}


def substrate(o) -> dict:
    if o.active > o.workers:
        raise SystemExit("Give at least as many workers as active users.")
    if run("kubectl", "get", "workerpool", "united-agent", "-n", "united-substrate", "--ignore-not-found"):
        raise SystemExit("It is deployed already, so the time to deploy can't be measured. Run: ./deploy.sh remove substrate")
    ate, tag = os.environ["ATE"], datetime.now().strftime("%m%d%H%M%S")        # names must never be used twice
    agents = [f"a-{tag}-{i}" for i in range(o.agents)]
    run("./deploy.sh", "probe", "substrate")
    print(f"Substrate: {o.agents} agents on {o.workers} workers")
    out = {"deploy_s": timed(lambda: run("./deploy.sh", "substrate", str(o.workers)))}
    template = "agent-" + (DEPLOY / ".work/image").read_text().split("@sha256:")[1][:10]
    with ThreadPoolExecutor(o.active) as pool:
        out["create_s"] = spread(list(pool.map(lambda a: timed(lambda: run(ate, "create", "actor", a, "-a", "united", "--template", template)), agents)))
    out |= work("substrate", agents, o.active, lambda a: timed(lambda: run(ate, "suspend", "actor", a, "-a", "united")))
    return out | {"control_plane": reserved("ate-system")}


def newest(side: str) -> dict | None:
    files = sorted(RESULTS.glob(f"{side}-*.json"))
    return json.loads(files[-1].read_text()) if files else None


def show() -> None:
    a, b = newest("k8s"), newest("substrate")
    if not a and not b:
        raise SystemExit("Nothing is measured yet.")
    if a and b and (a["agents"], a["active"], a["image"]) != (b["agents"], b["active"], b["image"]):
        print("CAREFUL: the two runs differ in the number of agents, of active users, or in the image. Measure again before you compare.\n")
    get = lambda x, *keys: "" if not x else next((str(v) for v in [_dig(x, keys)] if v is not None), "")  # noqa: E731
    per = lambda x, k: "" if not x else f"{x['idle'][k] / x['agents']:.3f}"  # noqa: E731
    rows = [("Agents, active at once", *(f"{x['agents']}, {x['active']}" if x else "" for x in (a, b))),
            ("Pods that run them", get(a, "idle", "pods"), get(b, "idle", "pods")),
            ("Deploy until ready, s", get(a, "deploy_s"), get(b, "deploy_s")),
            ("First question, ms (half / 95%)", *_two(a, b, "first_question_ms")),
            ("Next questions, ms", *_two(a, b, "next_questions_ms")),
            ("First question after a break, ms", *_two(a, b, "back_after_a_break_ms")),
            ("Conversation remembered after the break", get(a, "remembered_after_a_break"), get(b, "remembered_after_a_break")),
            ("CPUs reserved while idle", get(a, "idle", "cpus"), get(b, "idle", "cpus")),
            ("GiB reserved while idle", get(a, "idle", "gib"), get(b, "idle", "gib")),
            ("  for each agent: CPUs", per(a, "cpus"), per(b, "cpus")),
            ("  for each agent: GiB", per(a, "gib"), per(b, "gib")),
            ("Extra for Substrate itself: CPUs, GiB", "0, 0" if a else "", f"{b['control_plane']['cpus']}, {b['control_plane']['gib']}" if b else ""),
            ("Pods off and on: seconds until ready", *(f"{x['half']} / {x['95%']}" if x else "" for x in ((a or {}).get("off_and_on", {}).get("pod_start_s"), None))),
            ("  conversation remembered then", get(a, "off_and_on", "remembered"), "(not needed)" if b else ""),
            ("Putting an agent to sleep, s", "(stays on)" if a else "", _two(b, None, "sleep_s")[0]),
            ("Questions that failed", get(a, "failed"), get(b, "failed"))]
    print("| | Kubernetes | Substrate |\n|---|---|---|")
    for r in rows:
        print("| " + " | ".join(r) + " |")


def _dig(x, keys):
    for k in keys:
        x = (x or {}).get(k)
    return x


def _two(a, b, key):
    return [f"{x[key]['half']} / {x[key]['95%']}" if x and x.get(key) else "" for x in (a, b)]


if __name__ == "__main__":
    p = argparse.ArgumentParser(prog="./deploy.sh compare")
    p.add_argument("side", choices=["k8s", "substrate", "show"])
    p.add_argument("--agents", type=int, default=20)
    p.add_argument("--active", type=int, default=4)
    p.add_argument("--workers", type=int, default=5)
    o = p.parse_args()
    if o.side != "show":
        out = {"at": datetime.now().isoformat(timespec="seconds"), "agents": o.agents, "active": o.active, "workers": o.workers if o.side == "substrate" else None, "image": (DEPLOY / ".work/image").read_text().strip(), **globals()[o.side](o)}
        RESULTS.mkdir(exist_ok=True)
        (RESULTS / f"{o.side}-{datetime.now():%Y%m%d-%H%M%S}.json").write_text(json.dumps(out, indent=1))
        if out["failed"]:
            print(f"{out['failed']} questions failed: {out['errors']}", file=sys.stderr)
    show()
