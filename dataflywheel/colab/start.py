"""Runs inside the Colab notebook (the cell does exec on it): clock, saving to the bucket, model server, then the harness rounds."""
import datetime as dt, json, os, re, shutil, subprocess, threading, time, urllib.request
from pathlib import Path
B = "gs://upheld-momentum-518817-e1-united/flywheel"; W, OUT = Path("/content/flywheel/work"), Path("/content/flywheel/out"); LIMIT = 12.0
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


def server():
    """Use the model that is running. Leftover requests of the interrupted run are ended first; restart only if they won't end or it is down."""
    if up() and busy():
        print(f"{busy():.0f} requests are left over from the interrupted run; ending them"); subprocess.run(["pkill", "-f", "run.py --at-once"])
        for _ in range(12):
            time.sleep(10)
            if not busy(): break
        else: print("They don't end, so the model is restarted"); subprocess.run(["pkill", "-f", "vllm serve"]); time.sleep(20)
    if up(): print("The model is running"); return
    print("Starting the model, about 5 to 10 minutes")
    compat = "/usr/local/cuda-13.5/compat"
    if not os.path.exists("/content/serve/bin/vllm"): subprocess.run("pip install -q uv && uv venv -q --python 3.12 /content/serve && uv pip install -q --python /content/serve/bin/python vllm==0.36.0", shell=True, check=True)
    if not os.path.exists(compat): subprocess.run("apt-get update -qq && apt-get install -y -qq cuda-compat-13-5", shell=True, check=True)
    log = open("/content/serve.log", "w")
    p = subprocess.Popen(["/content/serve/bin/vllm", "serve", MODEL, "--port", "8000", "--host", "127.0.0.1", "--max-model-len", "40960", "--gpu-memory-utilization", "0.92", "--limit-mm-per-prompt", '{"image": 2, "video": 0}', "--enable-prefix-caching"],
        stdout=log, stderr=log, start_new_session=True, env={**os.environ, "PATH": "/content/serve/bin:" + os.environ["PATH"], "VLLM_ENABLE_CUDA_COMPATIBILITY": "1", "VLLM_CUDA_COMPATIBILITY_PATH": compat})
    t = time.time()
    while not up():
        if p.poll() is not None or time.time() - t > 2400: print(open("/content/serve.log").read()[-3000:]); raise RuntimeError("The model did not start. Send these lines to Claude.")
        time.sleep(10)
    print("The model is running")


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
    p = subprocess.Popen(["/content/fly/bin/python", "-u", str(W / "code/rounds.py"), str(W), str(OUT), "150"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        for line in p.stdout:
            if "pymupdf_layout" not in line: print(line.rstrip()[:300])
    finally:
        if p.poll() is None: p.terminate()
        p.wait(); r = save(); print("saved to the bucket" if not r.returncode else "NOT SAVED: " + r.stderr[-500:])
        print(f"this step took {(time.time() - t) / 60:.0f} minutes; {hours():.1f} of {LIMIT:.0f} hours used")
    if (OUT / "rounds.png").exists() and p.returncode == 0:
        from IPython.display import Image, display; display(Image(str(OUT / "rounds.png")))


go()
