"""Make colab4/train4.py from colab3/train3.py and colab4/start4.py from colab3/start3.py, and pack them for the bucket: colab4/gap.zip."""
import zipfile
from pathlib import Path
H = Path(__file__).resolve().parent
def put(s, pairs):
    for a, b in pairs: assert s.count(a) == 1, (s.count(a), a); s = s.replace(a, b)
    return s
s = put((H.parent / "colab3/train3.py").read_text(), [
    ('python train3.py MODEL', 'python train4.py MODEL'), ("Made from train.py by build.py.", "Made from train3.py by build.py. The model computes the word scores only for the answer, not for the whole question: the same loss with several GB less memory. The longest page goes through once before the training, so a lack of memory shows at once."),
    ("""loss = model(**x.to(device)).loss / GROUP""", """loss = answer_loss(model, x.to(device)) / GROUP"""),
    ("def main(name, work", '''def answer_loss(model, x):
    y = x.pop("labels"); n = int((y != -100).sum()); s = model(**x, logits_to_keep=n + 1).logits[:, :-1].float()
    return torch.nn.functional.cross_entropy(s.flatten(0, 1), y[0, -n:])


def main(name, work'''),
    ("    while step < plan:\n", '''    x = max((example(p, work, proc) for p in sorted(pages, key=lambda p: -len(json.dumps(p["answer"])) - len(task.question(p["stored"], p["draft"])))[:8]), key=lambda x: x["input_ids"].shape[1]); n = x["input_ids"].shape[1]
    with torch.autocast(device, dtype=torch.bfloat16, enabled=device == "cuda"): loss = answer_loss(model, x.to(device))
    loss.backward(); opt.zero_grad(set_to_none=True); print(f"  the longest page ({n} tokens) fits" + (f", {torch.cuda.max_memory_allocated() / 1e9:.0f} of {torch.cuda.get_device_properties(0).total_memory / 1e9:.0f} GB used" if device == "cuda" else ""), flush=True); begin = time.time()
    while step < plan:
''')])
(H / "train4.py").write_text(s)
t = (H.parent / "colab3/start3.py").read_text(); i, j = t.index("def steps():"), t.index("def go():")
t = t[:i] + '''def steps():
    if "FLYWHEEL_CLOCK" not in globals():
        cp(f"{B}/out/*", OUT); tick(); globals()["FLYWHEEL_CLOCK"] = threading.Thread(target=watch, daemon=True); FLYWHEEL_CLOCK.start()
    r = save()
    if r.returncode: raise RuntimeError("Saving to the bucket doesn't work, so nothing was started:\\n" + r.stderr[-800:])
    res = OUT / "gap"; res.mkdir(exist_ok=True); print(f"{hours():.1f} of {LIMIT:.0f} hours used, idle time included")
    if hours() > LIMIT - 5 and not (res / "t.done").exists() and not (OUT / "gap/log.txt").exists(): say("Under 5 hours are left, so nothing was started"); return
    if not W.exists(): cp(f"{B}/last.zip", "/content/last.zip"); quiet("unzip -q -o /content/last.zip -d /content/last")
    if not (NEW / "train.jsonl").exists(): cp(f"{B}/curve.zip", "/content/curve.zip"); quiet("unzip -q -o /content/curve.zip -d /content/curve")
    free = shutil.disk_usage("/content").free / 1e9; need = 130 if not Path("/content/merged-27/done").exists() else 0
    print(f"{free:.0f} GB of disk free")
    if free < need and not Path("/root/.cache/huggingface/hub/models--Qwen--Qwen3.8-27B").exists(): raise RuntimeError(f"The 27B needs about {need} GB of disk, only {free:.0f} GB are free. Start a new runtime.")
    if not os.path.exists("/content/fly/ok"): quiet("pip install -q uv && uv venv -q --clear --python 3.12 /content/fly && uv pip install -q --python /content/fly/bin/python pymupdf==1.28.2 pypdfium2==5.13.0 lxml==6.1.3 numpy matplotlib && touch /content/fly/ok")
    if not os.path.exists("/content/train/ok"):
        quiet("uv venv -q --clear --python 3.12 /content/train && uv pip install -q --python /content/train/bin/python torch==2.14.0 torchvision==0.29.2 transformers==5.27.1 peft==0.22.0 accelerate pillow && touch /content/train/ok")
        subprocess.run("uv pip install -q --python /content/train/bin/python 'flash-linear-attention==0.6.2' 'fla-core[cuda]==0.6.2'", shell=True)
    quiet(f"cp {NEW}/code/last2.py /content/gap/work/code/*.py {W}/code/")
    ready = lambda who: (res / f"{who}.done").exists()
    def measure(who): run(["/content/fly/bin/python", "-u", W / "code/point.py", W, res, who])
    if not ready("u"): server("Qwen/Qwen3.8-27B"); measure("u")
    if not ready("t"):
        merged, kept = Path("/content/merged-27"), Path("/content/kept-27")
        if not (merged / "done").exists():
            subprocess.run(["pkill", "-f", "vllm serve"]); time.sleep(20); fetch("27b", kept); left = LIMIT - hours() - 1.2
            say(f"Training the 27B on 802 pages, 3 passes; {hours():.1f} of {LIMIT:.0f} hours used")
            stop = threading.Event(); t = threading.Thread(target=ship, args=("27b", kept, stop)); t.start()
            try: run(["/content/train/bin/python", "-u", W / "code/train4.py", "Qwen/Qwen3.8-27B", NEW, kept, merged, f"{left:.2f}", 802, 3], lambda l: re.search("fits|measured|trained|STOPPED|carrying|step \\\\d*[05]0 of", l))
            finally: stop.set(); t.join()
            shutil.copytree(kept / "adapter", res / "adapter-27b", dirs_exist_ok=True)
        server(str(merged)); measure("t")
    say(f"Finished; {hours():.1f} of {LIMIT:.0f} hours used")


''' + t[j:]
t = t.replace("the learning curve of the 9B, as fixed in plan.md. Made from colab2/start2.py by build.py.", "the untrained and the trained 27B, as fixed in gap/plan.md. Made from colab3/start3.py by colab4/build.py.").replace('MODEL = "Qwen/Qwen3.5-9B"', 'MODEL = "Qwen/Qwen3.8-27B"').replace("/out/curve/", "/out/gap/").replace('OUT / "curve', 'OUT / "gap').replace('f"{B}/curve-kept"', 'f"{B}/gap-kept"')
assert "curve-kept" not in t and '"curve' not in t.split("def steps")[0]
(H / "start4.py").write_text(t)
with zipfile.ZipFile(H / "gap.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for f in ("train4.py", "point.py", "start4.py"): z.write(H / f, f"work/code/{f}")
