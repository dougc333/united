"""Ask the running model for a set of pages.   python read.py WORK OUT.jsonl MINUTES SET [SET ...]

Limits: 6,000 tokens an answer, 5 minutes a page, one more try only when the connection failed, and MINUTES for the whole set. A long or
endless answer is cut off and counts as wrong; it is never asked again. Each answer is written at once, and finished pages are skipped.
"""
import base64, json, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import task
MAX_TOKENS, PAGE_SECONDS, AT_ONCE, URL = 6000, 300, 24, "http://127.0.0.1:8000/v1/chat/completions"


def ask(page, work, url=URL):
    picture = base64.b64encode((work / "pictures" / f"{page['file']}.jpg").read_bytes()).decode()
    body = {"model": "reader", "temperature": 0, "max_tokens": MAX_TOKENS, "chat_template_kwargs": {"enable_thinking": False}, "messages": [{"role": "system", "content": task.PROMPT}, {"role": "user", "content": [
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + picture}}, {"type": "text", "text": task.question(page["stored"], page["draft"])}]}]}
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=PAGE_SECONDS) as r: v = json.load(r)
            return {"text": v["choices"][0]["message"]["content"] or "", "end": v["choices"][0]["finish_reason"], "in": v["usage"]["prompt_tokens"], "out": v["usage"]["completion_tokens"]}
        except TimeoutError: return {"text": "", "end": "timeout"}
        except urllib.error.HTTPError as e: return {"text": "", "end": f"refused: {e.code} {e.read()[:200].decode(errors='ignore')}"}
        except OSError as e:
            if "timed out" in str(e): return {"text": "", "end": "timeout"}
            if attempt == 2: return {"text": "", "end": f"no connection: {e}"}
            time.sleep(5)


def main(work, out, minutes, sets, url=URL):
    pages = [json.loads(l) for s in sets for l in open(work / f"{s}.jsonl")]
    done = {json.loads(l)["key"] for l in open(out)} if out.exists() else set()
    todo, end, lock, n = [p for p in pages if p["key"] not in done], time.time() + 60 * minutes, threading.Lock(), [0]
    def one(p):
        if time.time() > end: return
        t = time.time(); r = {"key": p["key"], **ask(p, work, url), "seconds": round(time.time() - t, 1)}
        if r["end"].startswith("no connection"): return  # the model is down: leave the page for the next run
        with lock:
            with open(out, "a") as f: f.write(json.dumps(r, ensure_ascii=False) + "\n")
            n[0] += 1
            if n[0] % 25 == 0: print(f"  {n[0]} of {len(todo)} pages", flush=True)
    t = time.time()
    with ThreadPoolExecutor(AT_ONCE) as pool: list(pool.map(one, todo))
    got = [json.loads(l) for l in open(out)] if out.exists() else []
    print(f"{len(got)} of {len(pages)} pages answered, {sum(r['end'] == 'length' for r in got)} cut off at {MAX_TOKENS} tokens, {sum(r['end'] == 'timeout' for r in got)} over {PAGE_SECONDS // 60} minutes; {(time.time() - t) / 60:.1f} minutes")
    return len(got) == len(pages)


if __name__ == "__main__": sys.exit(0 if main(Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3]), sys.argv[4:]) else 3)
