"""LoRA on the text part of the model; the picture part stays as it is.   python train.py MODEL WORK SAVE MERGED HOURS

Two passes over the training pages, or one if two don't fit in HOURS (measured after 20 steps); if one doesn't fit either, it stops.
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


def main(name, work, save, merged, hours, device="cuda", dtype=torch.bfloat16, only=0):
    """only: measure this many steps after the first two, print the pace and keep nothing."""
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
    pages = [json.loads(l) for l in open(work / "train.jsonl")]; order = []
    for e in range(2): o = list(range(len(pages))); random.Random(e).shuffle(o); order += o
    one = len(pages) // GROUP; plan = plan or 2 * one; begin, first, long_, losses = time.time(), step, 0, []
    def keep():
        tmp = save.with_name(save.name + ".part"); shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
        model.save_pretrained(tmp / "adapter"); torch.save(opt.state_dict(), tmp / "optimizer.pt"); (tmp / "state.json").write_text(json.dumps({"step": step, "plan": plan}))
        shutil.rmtree(save, ignore_errors=True); os.replace(tmp, save)
    while step < plan:
        for g in opt.param_groups: g["lr"] = RATE * min(1, (step + 1) / 10) * (.05 + .95 * (1 + math.cos(math.pi * step / plan)) / 2)
        total = 0
        for i in order[step * GROUP:(step + 1) * GROUP]:
            x = example(pages[i], work, proc)
            if x["input_ids"].shape[1] > MAX_LENGTH: long_ += 1; continue
            with torch.autocast(device, dtype=torch.bfloat16, enabled=device == "cuda"): loss = model(**x.to(device)).loss / GROUP
            loss.backward(); total += loss.item()
        torch.nn.utils.clip_grad_norm_(train, 1.0); opt.step(); opt.zero_grad(set_to_none=True); step += 1; losses.append(total)
        if step % 5 == 0: print(f"  step {step} of {plan}, loss {sum(losses[-5:]) / len(losses[-5:]):.3f}, {(time.time() - begin) / (step - first):.0f} s a step", flush=True)
        if only and step - first == 2: begin2 = time.time()
        if only and step - first == 2 + only:
            pace = (time.time() - begin2) / only; mem = torch.cuda.max_memory_allocated() / 1e9 if device == "cuda" else 0
            print(f"TIMING {name}: {pace:.0f} s a step of {GROUP} pages, one pass over {len(pages)} pages {one * pace / 3600:.1f} hours, two passes {2 * one * pace / 3600:.1f} hours, most memory {mem:.0f} GB; {long_} pages too long", flush=True); return 0
        if step - first == MEASURE:
            pace = (time.time() - begin) / MEASURE; left = hours * 3600 - (time.time() - t0) - 600  # 10 minutes to merge
            if (plan - step) * pace > left and step < one: plan = one
            print(f"  measured: {pace:.0f} s a step, {plan} steps, {(plan - step) * pace / 3600:.1f} hours to go", flush=True)
            if (plan - step) * pace > left: keep(); print("STOPPED: training doesn't fit in the hours that are left"); return 4
        if step % SAVE_EVERY == 0: keep()
    keep(); print(f"trained {step} steps; {long_} pages were too long and left out")
    model = model.merge_and_unload(); model.to(dtype); model.save_pretrained(merged); proc.save_pretrained(merged)
    return 0


if __name__ == "__main__": sys.exit(main(sys.argv[1], *map(Path, sys.argv[2:5]), float(sys.argv[5]), only=int(sys.argv[6]) if len(sys.argv) > 6 else 0))
