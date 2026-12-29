"""Runs inside the Colab notebook (the cell does exec on it): the learning curve of the 9B, as fixed in plan.md. Made from colab2/start2.py by build.py."""
import datetime as dt, json, os, re, shutil, subprocess, threading, time, urllib.request
from pathlib import Path
B = "gs://upheld-momentum-518817-e1-united/flywheel"; W, NEW, OUT = Path("/content/last/work"), Path("/content/curve/work"), Path("/content/flywheel/out"); LIMIT = 12.0
GIVEN = dt.datetime(2026, 12, 25, 20, 41, tzinfo=dt.timezone.utc).timestamp()  # when this runtime was handed to the flywheel: idle time counts from here
MODEL = "Qwen/Qwen3.5-9B"; OUT.mkdir(parents=True, exist_ok=True); CLOCK = OUT / "hours.json"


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


def server(model):
    global MODEL; MODEL = model
    """This round needs its own server settings, so a server of round 1 is replaced."""
    mode = Path("/content/serve.mode")
    if up() and mode.exists() and mode.read_text().endswith(" " + model) and works(): return
    mode.unlink(missing_ok=True); subprocess.run(["pkill", "-f", "vllm serve"]); time.sleep(20)
    for steady in (True, False):
        print("Starting the model", "with repeatable answers" if steady else "without repeatable answers", "(about 5 to 10 minutes)")
        if start(steady) and works():
            mode.write_text(("repeatable " if steady else "not repeatable ") + model); (OUT / "curve").mkdir(exist_ok=True); open(OUT / "curve/server.txt", "a").write(mode.read_text() + "\n"); print("The model is running,", mode.read_text()); return
        print("\n".join(open("/content/serve.log").read().splitlines()[-15:])[-2500:]); subprocess.run(["pkill", "-f", "vllm serve"]); time.sleep(20)
    raise RuntimeError("The model did not start. Send these lines to Claude.")


KEEP = f"{B}/curve-kept"; LOG = OUT / "curve/log.txt"


def say(*a):
    t = " ".join(map(str, a)); print(t[:300], flush=True); LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a") as f: f.write(time.strftime("%H:%M ", time.gmtime()) + t + "\n")


def ship(size, kept, stop):
    """While training runs: every new checkpoint goes to the bucket whole, under its step number; "latest" names it only after the upload worked."""
    last = -1
    while True:
        done = stop.wait(120)
        try:
            step = json.loads((kept / "state.json").read_text())["step"]
            if step != last:
                tmp = Path(f"/content/ship-{size}"); shutil.rmtree(tmp, ignore_errors=True); shutil.copytree(kept, tmp)
                if json.loads((tmp / "state.json").read_text())["step"] == json.loads((kept / "state.json").read_text())["step"] == step and not cp(f"{tmp}/*", f"{KEEP}/{size}/{step}/").returncode:
                    (tmp / "latest").write_text(str(step))
                    if not cp(tmp / "latest", f"{KEEP}/{size}/latest").returncode: last = step; say(f"checkpoint of step {step} is in the bucket")
        except (OSError, ValueError) as e:
            if kept.exists(): say("checkpoint not copied this time:", e)
        if done: return last


def fetch(size, kept):
    """A checkpoint of an earlier session, if there is one."""
    if kept.exists(): return
    r = subprocess.run(["gcloud", "storage", "cat", f"{KEEP}/{size}/latest"], capture_output=True, text=True)
    if r.returncode or not r.stdout.strip().isdigit(): return
    kept.mkdir(parents=True); r2 = cp(f"{KEEP}/{size}/{r.stdout.strip()}/*", kept)
    if r2.returncode or not (kept / "state.json").exists(): shutil.rmtree(kept); say("the saved checkpoint could not be read, training starts again")
    else: say("carrying on from the checkpoint of step", r.stdout.strip())


def uploaded():
    """True when every result file is in the bucket with the same size."""
    for wait in (0, 30, 60, 120, 300):
        time.sleep(wait); save(); r = subprocess.run(["gcloud", "storage", "ls", "-l", f"{B}/out/curve/**"], capture_output=True, text=True); there = {}
        for l in r.stdout.splitlines():
            q = l.split()
            if len(q) == 3 and q[0].isdigit(): there[q[2].split("/out/curve/")[1]] = int(q[0])
        lost = [str(f.relative_to(OUT / "curve")) for f in (OUT / "curve").rglob("*") if f.is_file() and there.get(str(f.relative_to(OUT / "curve"))) != f.stat().st_size]
        if not lost: return True
    print("NOT in the bucket:", lost[:10]); return False


def quiet(cmd): subprocess.run(cmd, shell=True, check=True)


def run(cmd, show=lambda l: True):
    p = subprocess.Popen(list(map(str, cmd)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**os.environ, "MPLBACKEND": "Agg"}); tail = []
    try:
        for line in p.stdout:
            tail = (tail + [line.rstrip()])[-20:]
            if "pymupdf_layout" not in line and show(line): say(line.rstrip())
    finally:
        if p.poll() is None: p.terminate()
        p.wait(); save()
    if p.returncode: say("\n".join(tail)[-2500:]); raise RuntimeError(f"This step stopped (code {p.returncode}). Everything finished is saved. Send the lines above to Claude.")


def steps():
    if "FLYWHEEL_CLOCK" not in globals():
        cp(f"{B}/out/*", OUT); tick(); globals()["FLYWHEEL_CLOCK"] = threading.Thread(target=watch, daemon=True); FLYWHEEL_CLOCK.start()
    r = save()
    if r.returncode: raise RuntimeError("Saving to the bucket doesn't work, so nothing was started:\n" + r.stderr[-800:])
    plan = json.loads((NEW / "plan.json").read_text()); res = OUT / "curve"; res.mkdir(exist_ok=True); print(f"{hours():.1f} of {LIMIT:.0f} hours used, idle time included")
    if not W.exists(): cp(f"{B}/last.zip", "/content/last.zip"); quiet("unzip -q -o /content/last.zip -d /content/last")
    done = OUT / "last2/last.json"
    if not (done.exists() and json.loads(done.read_text()).get("finished")) and not (res / "n0.done").exists():  # the repaired round of the 27B comes first, if its own cell didn't run
        say("The repaired last round isn't finished, so it runs first")
        try: cp(f"{B}/last2.py", f"{B}/start2b.py", W / "code/"); exec(open(W / "code/start2b.py").read(), {"__name__": "repair", "FLYWHEEL_CLOCK": FLYWHEEL_CLOCK})
        except Exception as e: say("The repaired round did not finish:", repr(e)[:500])
    if not os.path.exists("/content/fly/ok"): quiet("pip install -q uv && uv venv -q --clear --python 3.12 /content/fly && uv pip install -q --python /content/fly/bin/python pymupdf==1.28.2 pypdfium2==5.13.0 lxml==6.1.3 numpy matplotlib && touch /content/fly/ok")
    if not os.path.exists("/content/train/ok"):
        quiet("uv venv -q --clear --python 3.12 /content/train && uv pip install -q --python /content/train/bin/python torch==2.14.0 torchvision==0.29.2 transformers==5.27.1 peft==0.22.0 accelerate pillow && touch /content/train/ok")
        subprocess.run("uv pip install -q --python /content/train/bin/python 'flash-linear-attention==0.6.2' 'fla-core[cuda]==0.6.2'", shell=True)
    quiet(f"cp {NEW}/code/task.py {NEW}/code/curve.py {NEW}/code/train3.py {NEW}/code/last2.py {W}/code/")
    def check(size):
        """Dev for every point; test only for the untrained model and the largest set, as fixed in plan.md."""
        run(["/content/fly/bin/python", "-u", W / "code/curve.py", W, res, size, "test" if size in (0, plan["sizes"][-1]) else "dev", json.dumps(plan["sizes"])])
    ready = lambda size: (res / f"n{size}.done").exists()
    if not ready(0): server("Qwen/Qwen3.5-9B"); check(0)
    if not globals().get("TRAIN"): say(f"The untrained 9B is measured. Training waits for the check of the 16 new tables; {hours():.1f} of {LIMIT:.0f} hours used"); return
    for size in plan["sizes"]:
        if ready(size): continue
        merged, kept = Path(f"/content/merged-{size}"), Path(f"/content/kept-{size}")
        if not (merged / "done").exists():
            subprocess.run(["pkill", "-f", "vllm serve"]); time.sleep(20); fetch(size, kept); left = LIMIT - hours() - 0.7
            say(f"Training on {size} pages, {plan['passes']} passes; {hours():.1f} of {LIMIT:.0f} hours used")
            stop = threading.Event(); t = threading.Thread(target=ship, args=(size, kept, stop)); t.start()
            try: run(["/content/train/bin/python", "-u", W / "code/train3.py", "Qwen/Qwen3.5-9B", NEW, kept, merged, f"{left:.2f}", size, plan["passes"]], lambda l: re.search("measured|trained|STOPPED|carrying|step \\d*[05]0 of", l))
            finally: stop.set(); t.join()
            shutil.copytree(kept / "adapter", res / f"adapter-{size}", dirs_exist_ok=True)
        server(str(merged)); check(size); subprocess.run(["pkill", "-f", "vllm serve"]); time.sleep(20); shutil.rmtree(merged)
    say(f"Finished; {hours():.1f} of {LIMIT:.0f} hours used")
    from IPython.display import Image, display; display(Image(str(res / "curve.png")))



def go():
    """With TRAIN set, nobody has to watch: a failed step is tried once more, and at the end the runtime is given back, but only when every result is in the bucket."""
    night = bool(globals().get("TRAIN"))
    for attempt in (1, 2):
        try: steps(); break
        except Exception as e:
            say("STOPPED:", repr(e)[:1500])
            if not night: save(); raise
            if attempt == 1: say("trying once more"); time.sleep(60)
    if night:
        if uploaded():
            say("Every result is in the bucket. Disconnecting."); save()
            from google.colab import runtime; runtime.unassign()
        else: print("Not everything is in the bucket, so the runtime stays on until the 12 hours are over.")
    else: print("saved to the bucket" if uploaded() else "NOT SAVED")


go()
