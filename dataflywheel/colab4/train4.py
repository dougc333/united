"""LoRA on the text part of the model; the picture part stays as it is.   python train4.py MODEL WORK SAVE MERGED HOURS PAGES PASSES

Made from train3.py by build.py. The model computes the word scores only for the answer, not for the whole question: the same loss with several GB less memory. The longest page goes through once before the training, so a lack of memory shows at once. Trains on the first PAGES pages, PASSES times. The number of passes never changes: if they don't fit in HOURS (measured after 20 steps), it stops.
SAVE gets the trained part every 25 steps, so a new session carries on. MERGED gets the whole model with the training merged in.
"""
import json, math, os, random, shutil, sys, time
from pathlib import Path
import torch
from PIL import Image
from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
from peft import LoraConfig, PeftModel, get_peft_model
import task
MAX_LENGTH, GROUP, RATE, SAVE_EVERY, MEASURE = 12000, 8, 1e-4, 25, 20
TARGET = r".*language_model.*\.(q_proj|k_proj|v_proj|o_proj|in_proj_qkv|in_proj_z|out_proj|gate_proj|up_proj|down_proj)"


def example(p, work, proc):
    msgs = [{"role": "system", "content": task.PROMPT}, {"role": "user", "content": [{"type": "image"}, {"type": "text", "text": task.question(p["stored"], p["draft"])}]}]
    start = proc.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False); end = task.answer(p["answer"]) + "<|im_end|>\n"
    x = proc(text=[start + end], images=[Image.open(work / "pictures" / f"{p['file']}.jpg").convert("RGB")], return_tensors="pt")
    n = len(proc.tokenizer(end, add_special_tokens=False)["input_ids"]); y = x["input_ids"].clone(); y[:, :-n] = -100  # only the answer is learned
    x["labels"] = y
    return x


def answer_loss(model, x):
    y = x.pop("labels"); n = int((y != -100).sum()); s = model(**x, logits_to_keep=n + 1).logits[:, :-1].float()
    return torch.nn.functional.cross_entropy(s.flatten(0, 1), y[0, -n:])


def main(name, work, save, merged, hours, count, passes, device="cuda", dtype=torch.bfloat16, only=0):
    t0 = time.time(); proc = AutoProcessor.from_pretrained(name); torch.manual_seed(0)
    model = Qwen3_5ForConditionalGeneration.from_pretrained(name, dtype=dtype).to(device); model.config.use_cache = False
    state = save / "state.json"; step, plan = 0, None
    if state.exists(): s = json.loads(state.read_text()); step, plan = s["step"], s["plan"]; model = PeftModel.from_pretrained(model, save / "adapter", is_trainable=True); print("carrying on after step", step)
    else: model = get_peft_model(model, LoraConfig(r=16, lora_alpha=32, target_modules=TARGET, task_type="CAUSAL_LM"))
    model.print_trainable_parameters(); model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False}); model.enable_input_require_grads(); model.train()
    train = [q for q in model.parameters() if q.requires_grad]
    for q in train: q.data = q.data.float()
    opt = torch.optim.AdamW(train, lr=RATE, weight_decay=0.0)
    if state.exists(): opt.load_state_dict(torch.load(save / "optimizer.pt", map_location=device))
    pages = [json.loads(l) for l in open(work / "train.jsonl")][:count]; order = []
    for e in range(passes): o = list(range(len(pages))); random.Random(e).shuffle(o); order += o
    plan = plan or passes * len(pages) // GROUP; begin, first, long_, losses = time.time(), step, 0, []
    def keep():
        tmp = save.with_name(save.name + ".part"); shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
        model.save_pretrained(tmp / "adapter"); torch.save(opt.state_dict(), tmp / "optimizer.pt"); (tmp / "state.json").write_text(json.dumps({"step": step, "plan": plan}))
        shutil.rmtree(save, ignore_errors=True); os.replace(tmp, save)
    x = max((example(p, work, proc) for p in sorted(pages, key=lambda p: -len(json.dumps(p["answer"])) - len(task.question(p["stored"], p["draft"])))[:8]), key=lambda x: x["input_ids"].shape[1]); n = x["input_ids"].shape[1]
    with torch.autocast(device, dtype=torch.bfloat16, enabled=device == "cuda"): loss = answer_loss(model, x.to(device))
    loss.backward(); opt.zero_grad(set_to_none=True); print(f"  the longest page ({n} tokens) fits" + (f", {torch.cuda.max_memory_allocated() / 1e9:.0f} of {torch.cuda.get_device_properties(0).total_memory / 1e9:.0f} GB used" if device == "cuda" else ""), flush=True); begin = time.time()
    while step < plan:
        for g in opt.param_groups: g["lr"] = RATE * min(1, (step + 1) / 10) * (.05 + .95 * (1 + math.cos(math.pi * step / plan)) / 2)
        total = 0
        for i in order[step * GROUP:(step + 1) * GROUP]:
            x = example(pages[i], work, proc)
            if x["input_ids"].shape[1] > MAX_LENGTH: long_ += 1; continue
            with torch.autocast(device, dtype=torch.bfloat16, enabled=device == "cuda"): loss = answer_loss(model, x.to(device)) / GROUP
            loss.backward(); total += loss.item()
        torch.nn.utils.clip_grad_norm_(train, 1.0); opt.step(); opt.zero_grad(set_to_none=True); step += 1; losses.append(total)
        if step % 5 == 0: print(f"  step {step} of {plan}, loss {sum(losses[-5:]) / len(losses[-5:]):.3f}, {(time.time() - begin) / (step - first):.0f} s a step", flush=True)
        if step - first == MEASURE:
            pace = (time.time() - begin) / MEASURE; left = hours * 3600 - (time.time() - t0) - 600  # 10 minutes to merge
            print(f"  measured: {pace:.0f} s a step, {plan} steps, {(plan - step) * pace / 3600:.1f} hours to go", flush=True)
            if (plan - step) * pace > left: keep(); print("STOPPED: training doesn't fit in the hours that are left"); return 4
        if step % SAVE_EVERY == 0: keep()
    keep(); print(f"trained {step} steps; {long_} pages were too long and left out")
    model = model.merge_and_unload(); model.to(dtype); model.save_pretrained(merged); proc.save_pretrained(merged)
    from huggingface_hub import snapshot_download
    base = Path(name) if Path(name).is_dir() else Path(snapshot_download(name, allow_patterns=["*.json", "*.txt", "*.jinja"]))
    for f in base.iterdir():  # files the model server may look for
        if f.suffix in (".json", ".txt", ".jinja") and "index" not in f.name and not (merged / f.name).exists(): shutil.copyfile(f, merged / f.name)
    (merged / "done").write_text(str(step))
    return 0


if __name__ == "__main__": sys.exit(main(sys.argv[1], *map(Path, sys.argv[2:5]), float(sys.argv[5]), int(sys.argv[6]), int(sys.argv[7])))
