"""Make colab3/train3.py from colab/train.py and colab3/start3.py from colab2/start2.py, so that what was tested stays the same."""
from pathlib import Path
H = Path(__file__).resolve().parent
def put(s, pairs):
    for a, b in pairs: assert s.count(a) == 1, a; s = s.replace(a, b)
    return s
s = put((H.parent / "colab/train.py").read_text(), [
    ("python train.py MODEL WORK SAVE MERGED HOURS\n\nTwo passes over the training pages, or one if two don't fit in HOURS (measured after 20 steps); if one doesn't fit either, it stops.",
     "python train3.py MODEL WORK SAVE MERGED HOURS PAGES PASSES\n\nMade from train.py by build.py. Trains on the first PAGES pages, PASSES times. The number of passes never changes: if they don't fit in HOURS (measured after 20 steps), it stops."),
    ('hours, device="cuda", dtype=torch.bfloat16, only=0):\n    """only: measure this many steps after the first two, print the pace and keep nothing."""', 'hours, count, passes, device="cuda", dtype=torch.bfloat16, only=0):'),
    ('open(work / "train.jsonl")]; order = []', 'open(work / "train.jsonl")][:count]; order = []'),
    ("for e in range(2): o =", "for e in range(passes): o ="),
    ("one = len(pages) // GROUP; plan = plan or 2 * one", "plan = plan or passes * len(pages) // GROUP"),
    ("            if (plan - step) * pace > left and step < one: plan = one\n", ""),
    ("model.save_pretrained(merged); proc.save_pretrained(merged)\n", "model.save_pretrained(merged); proc.save_pretrained(merged)\n    from huggingface_hub import snapshot_download\n    base = Path(name) if Path(name).is_dir() else Path(snapshot_download(name, allow_patterns=[\"*.json\", \"*.txt\", \"*.jinja\"]))\n    for f in base.iterdir():  # files the model server may look for\n        if f.suffix in (\".json\", \".txt\", \".jinja\") and \"index\" not in f.name and not (merged / f.name).exists(): shutil.copyfile(f, merged / f.name)\n    (merged / \"done\").write_text(str(step))\n"),
    ("float(sys.argv[5]), only=int(sys.argv[6]) if len(sys.argv) > 6 else 0))", "float(sys.argv[5]), int(sys.argv[6]), int(sys.argv[7])))")])
i = s.index("        if only and step - first == 2: begin2"); j = s.index("        if step - first == MEASURE:"); s = s[:i] + s[j:]
(H / "train3.py").write_text(s)
t = (H.parent / "colab2/start2.py").read_text(); i = t.index("def go():")
t = put(t[:i], [('"""Runs inside the Colab notebook (the cell does exec on it): clock, saving to the bucket, model server, then the last round (last.py). Made from colab/start.py."""',
                  '"""Runs inside the Colab notebook (the cell does exec on it): the learning curve of the 9B, as fixed in plan.md. Made from colab2/start2.py by build.py."""'),
    ('W, OUT = Path("/content/last/work")', 'W, NEW, OUT = Path("/content/last/work"), Path("/content/curve/work")'), ('MODEL = "Qwen/Qwen3.8-27B-FP8"', 'MODEL = "Qwen/Qwen3.5-9B"'),
    ("def server():\n", "def server(model):\n    global MODEL; MODEL = model\n"), ('if up() and mode.exists() and works(): print("The model is running,", mode.read_text()); return', 'if up() and mode.exists() and mode.read_text().endswith(" " + model) and works(): return'),
    ('mode.write_text("repeatable" if steady else "not repeatable"); (OUT / "last").mkdir(exist_ok=True); (OUT / "last/server.txt").write_text(mode.read_text()); print("The model is running,", mode.read_text()); return',
     'mode.write_text(("repeatable " if steady else "not repeatable ") + model); (OUT / "curve").mkdir(exist_ok=True); open(OUT / "curve/server.txt", "a").write(mode.read_text() + "\\n"); print("The model is running,", mode.read_text()); return')])
(H / "start3.py").write_text(t + (H / "go3.py").read_text())
