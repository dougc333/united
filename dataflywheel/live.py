"""The review page of the last round with live error rates: http://localhost:8798   No model. Colab is only read, through what it saves to the bucket every 5 minutes.

    /Users/dc/geha/.venv/bin/python live.py
"""
import functools, http.server, subprocess, sys, threading, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; RESULTS = HERE / "rounds/round-2/results"; BUCKET = "gs://upheld-momentum-518817-e1-united/flywheel/out"


def state(): return {str(f): hash(f.read_bytes()) for f in [*RESULTS.iterdir(), RESULTS.parent / "hours.json"] if f.exists()}


def repaired():
    """Once the repaired run (last2) has its first file, it takes the place of the first run."""
    global RESULTS
    new = HERE / "rounds/round-2/repaired/results"; new.mkdir(parents=True, exist_ok=True)
    got = subprocess.run(["gcloud", "storage", "rsync", "-r", BUCKET + "/last2", str(new)], capture_output=True, text=True)
    if not got.returncode and any(new.iterdir()): RESULTS = new


def follow():
    done = None
    while True:
        repaired()
        got = subprocess.run(["gcloud", "storage", "rsync", "-r", BUCKET + "/last", str(HERE / "rounds/round-2/results")], capture_output=True, text=True); subprocess.run(["gcloud", "storage", "cp", BUCKET + "/hours.json", str(RESULTS.parent)], capture_output=True)
        if got.returncode and "matched no objects" not in got.stderr and "not exist" not in got.stderr: print("bucket not read:", got.stderr.strip()[-200:], flush=True)
        if state() != done:
            r = subprocess.run([sys.executable, str(HERE / "review2.py"), str(RESULTS)], capture_output=True, text=True); print(time.strftime("%H:%M"), "updated" if not r.returncode else r.stderr[-500:], flush=True)
            if not r.returncode: done = state()
        time.sleep(60)


RESULTS.mkdir(parents=True, exist_ok=True); threading.Thread(target=follow, daemon=True).start()
http.server.ThreadingHTTPServer(("127.0.0.1", 8798), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(HERE / "review2"))).serve_forever()
