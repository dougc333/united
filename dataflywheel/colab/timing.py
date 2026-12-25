"""Second cell: can the 27B, or else the 9B, be trained on this card in the hours that are left? Measures 8 steps with each and throws the result away.
Runs after start.py in the same notebook, and uses its clock and saving."""
import os, re, subprocess, time
from pathlib import Path


def timing():
    if not os.path.exists("/content/train/ok"):
        subprocess.run("uv venv -q --clear --python 3.12 /content/train && uv pip install -q --python /content/train/bin/python torch==2.14.0 torchvision==0.29.2 transformers==5.27.1 peft==0.22.0 accelerate pillow && touch /content/train/ok", shell=True, check=True)
        r = subprocess.run("uv pip install -q --python /content/train/bin/python 'flash-linear-attention==0.6.2' 'fla-core[cuda]==0.6.2'", shell=True, capture_output=True, text=True)
        print("fast kernels installed" if not r.returncode else "fast kernels did not install, so this will be slow: " + r.stderr[-300:])
    subprocess.run(["pkill", "-f", "vllm serve"]); time.sleep(20)  # the model server and the training don't fit on the card together
    free = os.statvfs("/content"); free = free.f_bavail * free.f_frsize / 1e9; print(f"{free:.0f} GB of disk free"); lines = []
    for name, need in (("Qwen/Qwen3.8-27B", 65), ("Qwen/Qwen3.5-9B", 25)):
        if free < need: print(name, "doesn't fit on the disk"); continue
        t = time.time(); p = subprocess.Popen(["/content/train/bin/python", "-u", str(W / "code/train.py"), name, str(W), "/content/none", "/content/none", "2", "8"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True); tail = []
        for line in p.stdout:
            tail = (tail + [line.rstrip()])[-15:]
            if re.search("TIMING|falling back|trainable", line): print(line.rstrip()[:260]); lines += [line] if "TIMING" in line else []
            if time.time() - t > 2700: p.kill(); print(name, "took over 45 minutes, stopped")
        if p.wait(): print(name, "did not work:\n" + "\n".join(tail))
        free -= need
    (OUT / "timing.txt").write_text("".join(lines)); r = save(); print("saved to the bucket" if not r.returncode else "NOT SAVED: " + r.stderr[-400:]); print(f"{hours():.1f} of {LIMIT:.0f} hours used")


timing()
