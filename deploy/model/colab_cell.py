#@title vLLM + Qwen3.5 4B + Cloudflare (choose the L4 runtime first)
import json, os, re, secrets, subprocess, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
MODEL, VLLM = "Qwen/Qwen3.5-4B", "http://127.0.0.1:8000"

def up():
    try: return urllib.request.urlopen(VLLM + "/health", timeout=5).status == 200
    except Exception: return False

# 1. vLLM and the model, only reachable inside this machine
if not up():
    subprocess.run("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader", shell=True, check=True)
    if not os.path.exists("/content/serve/ok"):
        subprocess.run("pip install -q uv && uv venv -q --clear --python 3.12 /content/serve && uv pip install -q --python /content/serve/bin/python vllm==0.36.0 && touch /content/serve/ok", shell=True, check=True)
    server = subprocess.Popen(["/content/serve/bin/vllm", "serve", MODEL, "--served-model-name", "agent-model", "--host", "127.0.0.1", "--port", "8000",
        "--max-model-len", "32768", "--max-num-seqs", "16", "--gpu-memory-utilization", "0.90", "--language-model-only", "--reasoning-parser", "qwen3", "--enable-prefix-caching"],
        stdout=open("/content/serve.log", "w"), stderr=subprocess.STDOUT, start_new_session=True, env={**os.environ, "PATH": "/content/serve/bin:" + os.environ["PATH"]})
    start = time.time()
    while not up():
        if server.poll() is not None or time.time() - start > 1800: raise RuntimeError(open("/content/serve.log").read()[-3000:])
        time.sleep(5)
RUNNING = json.load(urllib.request.urlopen(VLLM + "/v1/models", timeout=20))["data"][0]      # whatever was started, under whatever name
print("vLLM is running", RUNNING.get("root") or RUNNING["id"])

# 2. A door that checks a key: only this is on the internet, because vLLM's built-in key check doesn't cover all of its addresses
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
            x["model"], x["stream"], x["max_tokens"] = RUNNING["id"], False, min(int(x.get("max_tokens") or 4000), 4000)     # Cloudflare gives up after about 100 seconds
            if "gpt-oss" in str(RUNNING): x.pop("chat_template_kwargs", None); x["reasoning_effort"] = "low"     # it can't stop thinking, only think less
            else: x.setdefault("chat_template_kwargs", {"enable_thinking": False})
            with urllib.request.urlopen(urllib.request.Request(VLLM + self.path, json.dumps(x).encode(), {"Content-Type": "application/json"}), timeout=95) as r: self.give(200, r.read())
        except urllib.error.HTTPError as e: self.give(e.code, e.read())
        except (ValueError, TypeError, AttributeError): self.give(400, b'{"error": "not valid"}')
        except OSError as e: self.give(503, json.dumps({"error": str(e)}).encode())
if "DOOR" in globals(): DOOR.shutdown(); DOOR.server_close()
DOOR = ThreadingHTTPServer(("127.0.0.1", 8001), Door); threading.Thread(target=DOOR.serve_forever, daemon=True).start()

# 3. Cloudflare tunnel to the door
if not os.path.exists("/content/cloudflared"):
    subprocess.run("wget -q https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -O /content/cf && chmod +x /content/cf && mv /content/cf /content/cloudflared", shell=True, check=True)
if "TUNNEL" in globals(): TUNNEL.terminate()
TUNNEL = subprocess.Popen(["/content/cloudflared", "tunnel", "--url", "http://127.0.0.1:8001", "--no-autoupdate"], stdout=open("/content/tunnel.log", "w"), stderr=subprocess.STDOUT)
URL = None
for _ in range(60):
    if m := re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", open("/content/tunnel.log").read()): URL = m.group(0); break
    time.sleep(1)
if not URL: raise RuntimeError("No tunnel:\n" + open("/content/tunnel.log").read()[-1500:])

# 4. Test it through the internet
def ask(key):
    body = {"model": "agent-model", "messages": [{"role": "user", "content": "Reply with one word: ready"}]}
    r = urllib.request.Request(URL + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json", "Authorization": f"Bearer {key}", "User-Agent": "united-agent"})
    with urllib.request.urlopen(r, timeout=100) as a: return json.load(a)["choices"][0]["message"]["content"].strip()
for i in range(30):                                      # a new address takes a little while to work everywhere
    try: print("Test answer:", ask(KEY)); break
    except Exception:
        if i == 29: raise
        time.sleep(4)
try: ask("wrong"); raise SystemExit("STOP: it answers without the right key")
except urllib.error.HTTPError as e: assert e.code == 401, e
print(f"\nPaste into a terminal on the Mac. Keep the key private.\n\nexport MODEL_URL={URL}\nexport MODEL_KEY={KEY}")
