"""Runs inside the Colab notebook (the cell does exec on it): clock, saving to the bucket, model server, then the repaired last round (last2.py). Made from colab/start.py."""
import datetime as dt, json, os, re, shutil, subprocess, threading, time, urllib.request
from pathlib import Path
B = "gs://upheld-momentum-518817-e1-united/flywheel"; W, OUT = Path("/content/last/work"), Path("/content/flywheel/out"); LIMIT = 12.0
GIVEN = dt.datetime(2026, 12, 25, 20, 41, tzinfo=dt.timezone.utc).timestamp()  # when this runtime was handed to the flywheel: idle time counts from here
MODEL = "Qwen/Qwen3.8-27B-FP8"; OUT.mkdir(parents=True, exist_ok=True); CLOCK = OUT / "hours.json"


def cp(*a): return subprocess.run(["gcloud", "storage", "cp", "-r", *map(str, a)], capture_output=True, text=True)
def save(): return subprocess.run(["gcloud", "storage", "rsync", "-r", str(OUT), f"{B}/out"], capture_output=True, text=True)
def hours(): return sum(b - a for _, a, b in json.loads(CLOCK.read_text())) / 3600


def tick():
    """One line for each runtime: [its id, first moment, last moment]."""
    seen = json.loads(CLOCK.read_text()) if CLOCK.exists() else []; me = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    if not seen or seen[-1][0] != me: seen.append([me, time.time() if seen else GIVEN, 0])
    seen[-1][2] = time.time(); CLOCK.write_text(json.dumps(seen))


def watch():
    n = 0
    while True:
        time.sleep(60); n += 1
        try:
            tick()
            if n % 5 == 0: save()
            if hours() >= LIMIT:
                print(f"The {LIMIT:.0f} hours are used. Saving and disconnecting."); save()
                from google.colab import runtime; runtime.unassign()
        except Exception as e: print("clock:", e)


def up():
    try: return urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=5).status == 200
    except Exception: return False


def busy():
    t = urllib.request.urlopen("http://127.0.0.1:8000/metrics", timeout=10).read().decode()
    return sum(float(x) for x in re.findall(r"^vllm:num_requests_(?:running|waiting)\{[^}]*\} ([\d.e+]+)", t, re.M))


def start(steady):
    compat = "/usr/local/cuda-13.5/compat"
    if not os.path.exists("/content/serve/bin/vllm"): subprocess.run("pip install -q uv && uv venv -q --python 3.12 /content/serve && uv pip install -q --python /content/serve/bin/python vllm==0.36.0", shell=True, check=True)
    if not os.path.exists(compat): subprocess.run("apt-get update -qq && apt-get install -y -qq cuda-compat-13-5", shell=True, check=True)
    log = open("/content/serve.log", "w")
    p = subprocess.Popen(["/content/serve/bin/vllm", "serve", MODEL, "--port", "8000", "--host", "127.0.0.1", "--max-model-len", "40960", "--gpu-memory-utilization", "0.92", "--limit-mm-per-prompt", '{"image": 2, "video": 0}', "--no-enable-prefix-caching",
        "--structured-outputs-config", '{"backend": "xgrammar", "disable_any_whitespace": true}'], stdout=log, stderr=log, start_new_session=True,
        env={**os.environ, "PATH": "/content/serve/bin:" + os.environ["PATH"], "VLLM_ENABLE_CUDA_COMPATIBILITY": "1", "VLLM_CUDA_COMPATIBILITY_PATH": compat, "VLLM_BATCH_INVARIANT": "1" if steady else "0"})
    t = time.time()
    while not up():
        if p.poll() is not None or time.time() - t > 2400:
            if p.poll() is None: p.terminate(); time.sleep(20)
            return False
        time.sleep(10)
    return True


def works():
    """One small request with forced JSON, so a server that starts but can't answer is noticed before the run."""
    body = {"model": MODEL, "temperature": 0, "max_tokens": 50, "chat_template_kwargs": {"enable_thinking": False}, "messages": [{"role": "user", "content": "Say hello as JSON."}], "response_format": {"type": "json_schema", "json_schema": {"name": "x", "schema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"], "additionalProperties": False}}}}
    try:
        with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8000/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=300) as r: return "text" in json.loads(json.load(r)["choices"][0]["message"]["content"])
    except Exception as e: print("test request failed:", e); return False


def server():
    """This round needs its own server settings, so a server of round 1 is replaced."""
    mode = Path("/content/serve.mode")
    if up() and mode.exists() and works(): print("The model is running,", mode.read_text()); return
    mode.unlink(missing_ok=True); subprocess.run(["pkill", "-f", "vllm serve"]); time.sleep(20)
    for steady in (True, False):
        print("Starting the model", "with repeatable answers" if steady else "without repeatable answers", "(about 5 to 10 minutes)")
        if start(steady) and works():
            mode.write_text("repeatable" if steady else "not repeatable"); (OUT / "last").mkdir(exist_ok=True); (OUT / "last/server.txt").write_text(mode.read_text()); print("The model is running,", mode.read_text()); return
        print("\n".join(open("/content/serve.log").read().splitlines()[-15:])[-2500:]); subprocess.run(["pkill", "-f", "vllm serve"]); time.sleep(20)
    raise RuntimeError("The model did not start. Send these lines to Claude.")


def go():
    if "FLYWHEEL_CLOCK" not in globals():
        r = cp(f"{B}/out/*", OUT)  # results of an earlier session, if any
        tick(); globals()["FLYWHEEL_CLOCK"] = threading.Thread(target=watch, daemon=True); FLYWHEEL_CLOCK.start()
    r = save()
    if r.returncode: raise RuntimeError("Saving to the bucket doesn't work, so nothing was started:\n" + r.stderr[-800:])
    print(f"{hours():.1f} of {LIMIT:.0f} hours used, idle time included")
    if not os.path.exists("/content/fly/ok"):
        subprocess.run("pip install -q uv && uv venv -q --clear --python 3.12 /content/fly && uv pip install -q --python /content/fly/bin/python pymupdf==1.28.2 pypdfium2==5.13.0 lxml==6.1.3 numpy matplotlib && touch /content/fly/ok", shell=True, check=True)
    server(); t = time.time()
    p = subprocess.Popen(["/content/fly/bin/python", "-u", str(W / "code/last2.py"), str(W), str(OUT / "last2"), "420"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**os.environ, "MPLBACKEND": "Agg"})  # the notebook's own chart setting breaks matplotlib in a separate program
    try:
        for line in p.stdout:
            if "pymupdf_layout" not in line: print(line.rstrip()[:300])
    finally:
        if p.poll() is None: p.terminate()
        p.wait(); r = save(); print("saved to the bucket" if not r.returncode else "NOT SAVED: " + r.stderr[-500:])
        print(f"this step took {(time.time() - t) / 60:.0f} minutes; {hours():.1f} of {LIMIT:.0f} hours used")
    if (OUT / "last2/last.png").exists() and p.returncode == 0:
        from IPython.display import Image, display; display(Image(str(OUT / "last2/last.png")))


go()
