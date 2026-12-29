#@title Install and load the model (about 15 minutes)
import os, subprocess, time, urllib.request
MODEL = "Qwen/Qwen3.8-27B-FP8"; COMPAT = "/usr/local/cuda-13.5/compat"
def sh(c):
    r = subprocess.run(c, shell=True, capture_output=True, text=True)
    if r.returncode: print(r.stdout[-1500:], r.stderr[-2500:]); raise RuntimeError(c)
def up():
    try: return urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=5).status == 200
    except Exception: return False
def tail(n): return "\n".join(open("/content/serve.log").read().splitlines()[-n:])[-3000:]
def serve(compat):
    env = {**os.environ, "PATH": "/content/serve/bin:" + os.environ["PATH"], "VLLM_WORKER_MULTIPROC_METHOD": "spawn"}
    if compat: env |= {"VLLM_ENABLE_CUDA_COMPATIBILITY": "1", "VLLM_CUDA_COMPATIBILITY_PATH": COMPAT}
    log = open("/content/serve.log", "w"); t = time.time()
    p = subprocess.Popen(["/content/serve/bin/vllm", "serve", MODEL, "--host", "127.0.0.1", "--port", "8000", "--max-model-len", "40960", "--max-num-seqs", "12", "--gpu-memory-utilization", "0.94",
                          "--language-model-only", "--reasoning-parser", "qwen3", "--enable-prefix-caching", "--enable-prompt-tokens-details"], stdout=log, stderr=log, start_new_session=True, env=env)
    while not up():
        if p.poll() is not None: return False
        if time.time() - t > 2400: p.terminate(); return False
        time.sleep(10)
    return True
if not up():
    if not os.path.exists("/content/serve/ok"):
        print("Installing"); sh("pip install -q uv && uv venv -q --clear --python 3.12 /content/serve && uv pip install -q --python /content/serve/bin/python vllm==0.36.0 jsonschema && touch /content/serve/ok")
    print("Loading the model, 31 GB to download"); ok = serve(False)
    if not ok:
        print(tail(12)); print("Trying again with the newer CUDA libraries")
        sh("apt-get update -qq && apt-get install -y -qq cuda-compat-13-5"); ok = serve(True)
    if not ok: print(tail(30)); raise RuntimeError("The model did not start. Send these lines to Claude.")
print("MODEL IS RUNNING"); print(subprocess.run("nvidia-smi --query-gpu=name,driver_version,memory.used,memory.total --format=csv,noheader; grep -iE 'KV cache|concurrency|weights took|falling back|fallback' /content/serve.log | cut -c1-260 | tail -8", shell=True, capture_output=True, text=True).stdout)
