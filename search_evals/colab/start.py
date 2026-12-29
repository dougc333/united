"""Runs inside the Colab notebook (the cell does exec on it). Installs, starts the model on this machine only, and goes through three stages:
10 questions to see if tool calls work, all 179 questions that Opus had, then the pairs: plain BM25 against the kept search. Each answer is stored once and copied to the bucket, so a new start carries on."""
import json, os, subprocess, threading, time, urllib.request
from pathlib import Path
B = "gs://upheld-momentum-518817-e1-united/search"; W, OUT = Path("/content/search"), Path("/content/search_out"); LIMIT = 5.0      # hours; then it saves and disconnects
MODEL, URL, PY = "Qwen/Qwen3.8-27B-FP8", "http://127.0.0.1:8000", "/content/serve/bin/python"
PACKAGE = json.loads((W / "package.json").read_text())["hash"]; KEEP = f"{B}/out-{PACKAGE}"; OUT.mkdir(exist_ok=True); START = time.time()


def sh(c):
    r = subprocess.run(c, shell=True, capture_output=True, text=True)
    if r.returncode: print(r.stdout[-1500:], r.stderr[-2500:]); raise RuntimeError(c)


def save(): return subprocess.run(["gcloud", "storage", "rsync", "-r", "--exclude", r".*\.part$", str(OUT), KEEP], capture_output=True, text=True)
def say(*a): print(time.strftime("%H:%M", time.gmtime()), *a, flush=True); open(OUT / "log.txt", "a").write(" ".join(map(str, (time.strftime("%H:%M", time.gmtime()), *a))) + "\n")


def up():
    try: return urllib.request.urlopen(URL + "/health", timeout=5).status == 200
    except Exception: return False


def keep():
    while True:
        time.sleep(180); save()
        if time.time() - START > LIMIT * 3600 + 900: leave("the time limit is over")


def leave(why):
    for _ in range(4):
        r = save()
        if not r.returncode: break
        time.sleep(30)
    else: say("NOT saved to the bucket, so the runtime stays on:", r.stderr[-300:]); return
    say("Everything is in the bucket.", why, "- disconnecting."); save()
    from google.colab import runtime; runtime.unassign()


def server():
    """The first cell has normally started it. If not, or if it has stopped, the same code does it here."""
    if not up(): say("Installing and starting the model"); exec(compile((W / "first_cell.py").read_text(), "first_cell.py", "exec"), {})
    say("The model is running")


def stage(which, questions, folder, versions, parallel, *more):
    p = subprocess.Popen([PY, "-u", str(W / "ask.py"), which, questions, str(OUT / folder), versions, URL, MODEL, str(parallel), *more], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True); last = ""
    for line in p.stdout: last = line.strip() or last; (print if line.startswith("  ") else lambda *a: None)(line.rstrip(), flush=True)
    if p.wait() or not last.startswith("{"): raise RuntimeError(f"{folder} stopped: {last[-800:]}")
    d = json.loads(last); save()
    if d["server gone"]: raise RuntimeError("The model server stopped. Run the cell again, it carries on.")
    return d


def go():
    gpu = subprocess.run("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits", shell=True, capture_output=True, text=True).stdout.strip()
    if not gpu or int(gpu.split(",")[1]) < 39000: raise RuntimeError(f"This needs a GPU with 40 GB or more, not {gpu or 'none'}: Runtime > Change runtime type")
    subprocess.run(["gcloud", "storage", "rsync", "-r", KEEP, str(OUT)], capture_output=True)                      # answers of an earlier start
    r = save()
    if r.returncode and "matched no objects" not in r.stderr: raise RuntimeError("Saving to the bucket doesn't work, so nothing was started:\n" + r.stderr[-600:])
    if "SEARCH_KEEPER" not in globals(): globals()["SEARCH_KEEPER"] = threading.Thread(target=keep, daemon=True); SEARCH_KEEPER.start()
    say("GPU:", gpu, "| package", PACKAGE); server(); until = f"until={START + LIMIT * 3600:.0f}"
    d = stage("old", "questions_179.json", "opus179", "one.json", 10, "first=10"); a = d["versions"]["same"]
    say(f"Stage 1, 10 questions: {a['ended with an answer']} ended with an answer, {a['broken tool calls']} broken tool calls, {a['right']} right")
    if a["ended with an answer"] < 8: return leave("Tool calls don't work well enough, so the rest was not started. Tell Claude.")
    d = stage("old", "questions_179.json", "opus179", "one.json", 12, until); a = d["versions"]["same"]
    say(f"Stage 2, the questions that Opus had: {a['answered']} of {a['of']} answered, {d['seconds'] / 60:.0f} minutes")
    if d["asked now"] > 50:
        pairs = json.loads((W / "package.json").read_text())["pairs"]
        say(f"The {pairs} pairs will take about {2 * pairs * d['seconds'] / d['asked now'] / 3600:.1f} hours at this speed; it stops by itself after {LIMIT:.0f} hours in all")
    d = stage("new", "questions_pairs.json", "pairs", "two.json", 12, until)
    say("Stage 3, pairs answered:", {k: f"{v['answered']} of {v['of']}" for k, v in d["versions"].items()}, f"{d['seconds'] / 60:.0f} minutes")
    leave("Finished.")


try: go()
except Exception as e: say("STOPPED:", str(e)[:1500]); save(); raise
