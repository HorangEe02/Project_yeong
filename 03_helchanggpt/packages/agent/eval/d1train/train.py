"""Stage-2 d1 trainer, run inside the d1train container; a rewrite of the 2026-12-08 trial's smoke.py.

    python /scripts/train.py answer                     the original model, every pool row -> /work/answers/orig.json
    python /scripts/train.py cv --setting=s1 --fold=0   train on the train.json rows of the other folds, answer this
                                                        fold's rows -> /work/answers/s1/fold-0.json (exits at once when
                                                        that file exists)
    python /scripts/train.py final --setting=s1         train on every train.json row -> /work/final/s1/adapter/,
                                                        pt.json (every pool row, before merging), merged/
    python /scripts/train.py dry                        2 steps of s1 on 8 pool rows of fold 0; writes nothing

Every mode loads /hf unfused. Output files appear only when complete (written under a temporary name, then renamed).
Logs carry ids, counts and numbers, never a sentence.
"""
import argparse
import gc
import importlib
import json
import os
import shutil
import sys
import threading
import time

import torch

HF, WORK = "/hf", "/work"
CTX = {}  # mode, setting, fold: the head of every log line
# The read temperature: /hf/calibration.json's "default" (no per-question ones), the value the 2026-12-08 trial
# logged; the plan's "1.337" is this rounded. Training must read with it unchanged.
TEMPERATURE = 1.337398453966105
# The trial measured 1.66e-2 between this batched read and system_one: padded batches attend through flash varlen,
# a lone row through SDPA (attention.py `Sees._plan`).
READ_GAP = 0.03


def gib(n):
    return f"{n / 2**30:.2f}GiB"


class MemPeak(threading.Thread):
    """The trial's container memory: the cgroup's usage minus inactive_file (what `docker stats` shows), its peak
    sampled every 0.2 s."""

    def __init__(self):
        super().__init__(daemon=True)
        self.peak = 0

    def run(self):
        while True:
            with open("/sys/fs/cgroup/memory.stat") as f:
                inactive = next((int(v) for k, v in map(str.split, f) if k == "inactive_file"), 0)
            with open("/sys/fs/cgroup/memory.current") as f:
                self.peak = max(self.peak, int(f.read()) - inactive)
            time.sleep(0.2)


MEM = MemPeak()


def log(*parts):
    print(time.strftime("%H:%M:%S"), *(f"{k}={v}" for k, v in CTX.items()), *parts,
          f"gpu_peak={gib(torch.cuda.max_memory_allocated())}", f"mem_peak={gib(MEM.peak)}", flush=True)


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(path + ".tmp", path)
    log("wrote", path)


def versions():
    import peft
    import transformers
    from transformers.utils import logging as hf_logging

    if transformers.__version__ != "5.19.0" or peft.__version__ != "0.21.1":
        sys.exit(f"needs transformers 5.19.0 and peft 0.21.1, found {transformers.__version__} and {peft.__version__}")
    hf_logging.disable_progress_bar()  # line-oriented logs
    log(f"torch {torch.__version__} cuda {torch.version.cuda} transformers {transformers.__version__} "
        f"peft {peft.__version__}")


def load():
    from transformers import AutoModel

    model = AutoModel.from_pretrained(HF, trust_remote_code=True, dtype=torch.bfloat16)
    model.fuse_projections = lambda: None  # q/k/v/gate and w1/w3 stay separate linears, for LoRA (the trial's lora.md)
    model.to("cuda")
    log(f"loaded {HF}: attention {model.engine.attention}, gpu {gib(torch.cuda.memory_allocated())}")
    return model


def remote(model, name):
    """A module of the release's own code (prompt.py, attention.py) as transformers loaded it."""
    return importlib.import_module(type(model.engine).__module__.rsplit(".", 1)[0] + "." + name)


def setting_named(cfg, name):
    found = [s for s in cfg["settings"] if s["name"] == name]
    if not found:
        sys.exit(f"settings.json has no setting {name!r}")
    return found[0]


def answers(model, question, rows):
    """system_one's answer for each row, the shape d1train.ts reads: [{id, choice, confidence, probabilities}]."""
    assert len({r["id"] for r in rows}) == len(rows), "duplicate ids in the rows to answer"
    model.eval()
    out = []
    with torch.no_grad():
        for i, r in enumerate(rows, 1):
            a = model.system_one(r["text"], {"kind": question})["answers"]["kind"]
            out.append({"id": r["id"], "choice": a["choice"], "confidence": a["confidence"],
                        "probabilities": a["probabilities"]})
            if i % 200 == 0 or i == len(rows):
                log(f"answered {i}/{len(rows)}")
    return out


def reader(model, question, names):
    """The trial's `option_logp`: what `prompt.readouts` computes, kept differentiable (the best form per option, the
    served temperature, a log-softmax), for a batch of texts in one forward."""
    eng, P = model.engine, remote(model, "prompt")
    q = P.as_question(question)
    order, temperature = list(q.criteria), eng.calibration.temperature(q)
    log(f"temperature {temperature!r}, options {order}")
    assert order == names, f"the read's options {order} are not pool.json's names {names}"
    assert abs(temperature - TEMPERATURE) <= 1e-6, f"calibration temperature {temperature!r} is not {TEMPERATURE!r}"
    tokens, forms, _ = P.readout_table(eng.tokenizer, q)
    tokens, forms = torch.tensor(tokens, device="cuda"), torch.tensor(forms, device="cuda")

    def option_logp(texts):
        seqs = eng._sequences([(t, [q], []) for t in texts])
        assert len(seqs) == len(texts) and all(len(s[5]) == 1 and len(s[5][0]) == 1 for s in seqs), "one slot a row"
        slots = [(r, (r, 0), q, seqs[r][5][0][0]) for r in range(len(seqs))]
        logz, _ = eng._slot_logits(seqs, list(range(len(seqs))), slots, None)
        return torch.log_softmax(logz[:, tokens][:, forms].max(-1).values / temperature, -1)

    return option_logp


def read_check(model, question, names, option_logp, rows):
    """Before the first step, LoRA at its start: the training read against system_one on the first batch."""
    served = answers(model, question, rows)
    texts = [r["text"] for r in rows]

    def worst(p):
        return max((abs(p[i][j] - a["probabilities"][n]), a["id"], n)
                   for i, a in enumerate(served) for j, n in enumerate(names))

    gap, row, name = worst(option_logp(texts).detach().exp().tolist())  # with grad, as the steps read
    with torch.no_grad():
        nograd = worst(option_logp(texts).exp().tolist())[0]
    log(f"read_gap grad={gap:.2e} nograd={nograd:.2e} limit={READ_GAP} ({name}) over {len(rows)} rows")
    assert gap <= READ_GAP, f"the training read differs from system_one by {gap:.3e} on {row} ({name})"


def train(model, question, names, rows, setting, batch, seed):
    """LoRA on every linear of the language model's layers, trained on `rows` ({text, target}) under `setting`.
    Returns the PEFT model (its LoRA sits in `model`'s linears) and the language model's name."""
    from peft import LoraConfig, get_peft_model

    option_logp = reader(model, question, names)
    lm = remote(model, "attention").language_model(model)
    lm_name = next(n for n, m in model.named_modules() if m is lm)
    targets = sorted(n for n, m in model.named_modules()
                     if isinstance(m, torch.nn.Linear) and n.startswith(lm_name + ".layers."))
    assert len(targets) == 153, f"{len(targets)} linears under {lm_name}.layers., expected 153"
    torch.manual_seed(seed)  # LoRA's A init
    rank = setting["rank"]
    peft_model = get_peft_model(model, LoraConfig(r=rank, lora_alpha=2 * rank, lora_dropout=0.0,
                                                  target_modules=targets, bias="none"))
    lora = [(n, p) for n, p in peft_model.named_parameters() if p.requires_grad]
    assert lora and all("lora_" in n for n, _ in lora), "only LoRA weights may train"
    assert len(lora) == 2 * len(targets), f"{len(lora)} LoRA tensors for {len(targets)} targets, expected {2 * len(targets)}"
    log(f"{len(targets)} targets under {lm_name}.layers., rank {rank}, "
        f"{sum(p.numel() for _, p in lora):,} trainable in {len(lora)} tensors, {len(rows)} rows")

    opt = torch.optim.AdamW([p for _, p in lora], lr=setting["lr"], weight_decay=0.0)
    step = 0
    for epoch in range(setting["epochs"]):
        order = torch.randperm(len(rows), generator=torch.Generator().manual_seed(seed + epoch)).tolist()
        for at in range(0, len(order), batch):
            part = [rows[j] for j in order[at:at + batch]]
            if step == 0:
                read_check(model, question, names, option_logp, part)
            model.train()
            opt.zero_grad(set_to_none=True)
            target = torch.tensor([r["target"] for r in part], dtype=torch.float32, device="cuda")
            assert target.shape == (len(part), len(names)), f"target shape {tuple(target.shape)}, expected {(len(part), len(names))}"
            loss = -(target * option_logp([r["text"] for r in part])).sum(-1).mean()
            loss.backward()
            opt.step()
            step += 1
            log(f"epoch={epoch + 1} step={step} loss={loss.item():.4f}")
    model.eval()
    del opt
    gc.collect()
    torch.cuda.empty_cache()
    return peft_model, lm_name


def storage_check(model):
    """Before training: each tensor model.safetensors will hold (the release file's keys) owns its storage, else
    save_file refuses them after the merge."""
    from safetensors import safe_open

    with safe_open(os.path.join(HF, "model.safetensors"), "pt") as f:
        keys = list(f.keys())
    sd, groups = model.state_dict(), {}
    for k in keys:
        groups.setdefault(sd[k].untyped_storage().data_ptr(), []).append(k)
    shared = [g for g in groups.values() if len(g) > 1]
    assert not shared, f"tensors sharing storage, which save_file refuses: {shared}"
    log(f"storage check: {len(keys)} file tensors, each its own storage")


def merge(peft_model, model, lm_name, out):
    """The trial's merge: LoRA into the bf16 weights; the release's own files kept and only model.safetensors replaced
    (never save_pretrained on the model: it rewrites auto_map)."""
    from safetensors import safe_open
    from safetensors.torch import save_file

    merged = peft_model.merge_and_unload(safe_merge=True)
    assert merged is model, "merge_and_unload returned another model"
    sd = merged.state_dict()
    os.makedirs(out)
    for name in os.listdir(HF):
        if os.path.isfile(os.path.join(HF, name)) and name != "model.safetensors":
            shutil.copy2(os.path.join(HF, name), os.path.join(out, name))
    tensors, changed = {}, 0
    with safe_open(os.path.join(HF, "model.safetensors"), "pt") as f:
        keys = list(f.keys())
        missing = sum(k not in sd for k in keys)
        assert not missing, f"{missing} tensors of the release file are not in the merged model"
        for k in keys:
            new, orig = sd[k].detach().contiguous(), f.get_tensor(k)
            assert new.shape == orig.shape and new.dtype == orig.dtype, f"{k} changed shape or dtype"
            if not torch.equal(new, orig.to(new.device)):
                assert k.startswith(lm_name + ".layers."), f"{k} changed outside the language model's layers"
                changed += 1
            tensors[k] = new  # left on the GPU: save_file brings one tensor at a time to the host
            del orig
    assert changed, "the merge changed no tensor: the trained LoRA did not reach the weights"
    log(f"merged: {changed} of {len(keys)} tensors changed")
    del sd
    gc.collect()
    save_file(tensors, os.path.join(out, "model.safetensors"), metadata={"format": "pt"})
    log("wrote", os.path.join(out, "model.safetensors"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("answer", "cv", "final", "dry"))
    ap.add_argument("--setting")
    ap.add_argument("--fold", type=int, choices=range(4))
    args = ap.parse_args()
    if args.mode in ("cv", "final") and args.setting is None or args.mode == "cv" and args.fold is None:
        ap.error("cv needs --setting and --fold, final needs --setting")
    name, fold = ("s1", 0) if args.mode == "dry" else (args.setting, args.fold)
    CTX.update(mode=args.mode, setting=name or "-", fold="-" if fold is None else fold)
    MEM.start()
    versions()

    pool = read_json(f"{WORK}/data/pool.json")
    question, names = pool["question"], pool["names"]
    cfg = read_json(f"{WORK}/data/settings.json")
    setting = None if args.mode == "answer" else setting_named(cfg, name)

    if args.mode == "answer":
        out = f"{WORK}/answers/orig.json"
        if os.path.exists(out):
            sys.exit(f"{out} exists: move it away to answer again")
        model = load()
        write_json(out, answers(model, question, pool["rows"]))

    elif args.mode == "cv":
        out = f"{WORK}/answers/{name}/fold-{fold}.json"
        if os.path.exists(out):
            log(f"{out} exists, nothing to do")
            return
        rows = read_json(f"{WORK}/data/train.json")["rows"]
        model = load()
        train(model, question, names, [r for r in rows if r["fold"] != fold], setting, cfg["batch"], cfg["seed"])
        write_json(out, answers(model, question, [r for r in rows if r["fold"] == fold]))

    elif args.mode == "final":
        base = f"{WORK}/final/{name}"
        assert not os.path.exists(base), f"{base} exists: move it away to train {name} again"
        tmp = base + ".tmp"  # renamed to `base` once adapter, pt.json and merged are all written
        shutil.rmtree(tmp, ignore_errors=True)  # a killed run's leftovers
        rows = read_json(f"{WORK}/data/train.json")["rows"]
        model = load()
        storage_check(model)
        peft_model, lm_name = train(model, question, names, rows, setting, cfg["batch"], cfg["seed"])
        peft_model.save_pretrained(f"{tmp}/adapter")  # adapter weights only
        log("wrote", f"{tmp}/adapter")
        write_json(f"{tmp}/pt.json", answers(model, question, pool["rows"]))
        merge(peft_model, model, lm_name, f"{tmp}/merged")
        os.rename(tmp, base)
        log("final outputs at", base)

    else:  # dry: train.json does not exist yet (it needs orig.json), so the rows take a uniform target
        longest = sorted((r for r in pool["rows"] if r["fold"] == 0), key=lambda r: len(r["text"]))[-8:]  # worst case
        rows = [{**r, "target": [1 / len(names)] * len(names)} for r in longest]
        model = load()
        train(model, question, names, rows, {**setting, "epochs": 2}, cfg["batch"], cfg["seed"])
        log("dry run passed, nothing written")


if __name__ == "__main__":
    main()
