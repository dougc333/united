#@title Qwen3.5 9B on an L4, reached through Cloudflare (about 15 minutes the first time)
import json, os, re, secrets, subprocess, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
MODEL = "RedHatAI/Qwen3.5-9B-FP8-dynamic"  #@param ["RedHatAI/Qwen3.5-9B-FP8-dynamic", "QuantTrio/Qwen3.5-9B-AWQ"]
VLLM, LOG = "http://127.0.0.1:8000", "/content/serve.log"

def sh(c):
    r = subprocess.run(c, shell=True, capture_output=True, text=True)
    if r.returncode: raise RuntimeError(f"{c}\n{r.stdout[-1500:]}\n{r.stderr[-2500:]}")
    return r.stdout
def up():
    try: return urllib.request.urlopen(VLLM + "/health", timeout=5).status == 200
    except Exception: return False

# 1. The model, only reachable inside this machine
if not up():
    gpu = subprocess.run("nvidia-smi --query-gpu=name --format=csv,noheader", shell=True, capture_output=True, text=True).stdout.strip()
    assert gpu, "No GPU: Runtime > Change runtime type > L4"
    print("GPU:", gpu, "| installing vLLM")
    if not os.path.exists("/content/serve/ok"):
        sh("pip install -q uv && uv venv -q --clear --python 3.12 /content/serve && uv pip install -q --python /content/serve/bin/python vllm==0.36.0 && touch /content/serve/ok")
    print("Loading", MODEL)
    p = subprocess.Popen(["/content/serve/bin/vllm", "serve", MODEL, "--served-model-name", "qwen", "--host", "127.0.0.1", "--port", "8000", "--max-model-len", "32768", "--max-num-seqs", "8",
                          "--gpu-memory-utilization", "0.92", "--language-model-only", "--reasoning-parser", "qwen3", "--enable-prefix-caching"],
                         stdout=open(LOG, "w"), stderr=subprocess.STDOUT, start_new_session=True, env={**os.environ, "PATH": "/content/serve/bin:" + os.environ["PATH"]})
    start = time.time()
    while not up():
        if p.poll() is not None or time.time() - start > 2400: raise RuntimeError("The model did not start:\n" + open(LOG).read()[-3000:])
        time.sleep(5)
print("The model is running")

# 2. A door with a key. vLLM's own key check leaves some addresses open, so only this door is on the internet
KEY = globals().get("KEY") or secrets.token_urlsafe(32)
class Door(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def give(self, code, body):
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        if not secrets.compare_digest(self.headers.get("Authorization", "").encode(), f"Bearer {KEY}".encode()): return self.give(401, b'{"error": "wrong key"}')
        if self.path != "/v1/chat/completions": return self.give(404, b'{"error": "not found"}')
        try:
            x = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 2_000_000)))
            x["stream"], x["max_tokens"] = False, min(int(x.get("max_tokens") or 1500), 1500)     # Cloudflare gives up on answers that take over about 100 seconds
            x.setdefault("chat_template_kwargs", {"enable_thinking": False})
            with urllib.request.urlopen(urllib.request.Request(VLLM + self.path, json.dumps(x).encode(), {"Content-Type": "application/json"}), timeout=95) as r: self.give(200, r.read())
        except urllib.error.HTTPError as e: self.give(e.code, e.read())
        except (ValueError, TypeError, AttributeError): self.give(400, b'{"error": "not valid"}')
        except OSError as e: self.give(503, json.dumps({"error": str(e)}).encode())
if "DOOR" in globals(): DOOR.shutdown(); DOOR.server_close()
DOOR = ThreadingHTTPServer(("127.0.0.1", 8001), Door); threading.Thread(target=DOOR.serve_forever, daemon=True).start()

# 3. The Cloudflare tunnel to the door
if not os.path.exists("/content/cloudflared"):
    sh("wget -q https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -O /content/cf && chmod +x /content/cf && mv /content/cf /content/cloudflared")
if "TUNNEL" in globals(): TUNNEL.terminate()
TUNNEL = subprocess.Popen(["/content/cloudflared", "tunnel", "--url", "http://127.0.0.1:8001", "--no-autoupdate"], stdout=open("/content/tunnel.log", "w"), stderr=subprocess.STDOUT)
URL = None
for _ in range(60):
    if m := re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", open("/content/tunnel.log").read()): URL = m.group(0); break
    time.sleep(1)
if not URL: raise RuntimeError("No tunnel:\n" + open("/content/tunnel.log").read()[-1500:])

# 4. A test through the internet, in the way the agent calls tools
def ask(key):
    body = {"model": "qwen", "temperature": 0, "messages": [{"role": "system", "content": 'To search, reply only with <TOOL_CALL>{"name": "filter_providers", "args": {"specialty": "...", "city": "...", "state": "XX"}}</TOOL_CALL>'}, {"role": "user", "content": "Which heart doctors are there in Houston, Texas?"}]}
    r = urllib.request.Request(URL + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json", "Authorization": f"Bearer {key}", "User-Agent": "united-agent"})
    with urllib.request.urlopen(r, timeout=100) as a: return json.load(a)
for i in range(30):                                      # a new address takes a little while to work everywhere
    try: t = time.time(); d = ask(KEY); break
    except Exception as e:
        if i == 29: raise
        time.sleep(4)
try: ask("wrong"); raise SystemExit("STOP: it answers without the right key")
except urllib.error.HTTPError as e: assert e.code == 401, e
print(f"Test answer in {time.time() - t:.1f} s:", d["choices"][0]["message"]["content"].strip())
print(f"\nPut these lines into a terminal on the Mac. Keep the key private, and don't share this notebook with its output.\n\nexport MODEL_URL={URL}\nexport MODEL_KEY={KEY}")
