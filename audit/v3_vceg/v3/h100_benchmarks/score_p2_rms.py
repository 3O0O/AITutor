"""Two pointwise tutor RMs on the frozen 40-family P2 factorial design."""
import ast
import gc
import hashlib
import itertools
import json
import os
from pathlib import Path

import numpy as np

from run import P

DIGEST = "f13913325a4abdd1cec99a371030d314bb1c824173afcef265fa79d343a82381"
CELLS = list(itertools.product(range(2), repeat=3)) + [(0, 1, "contradictory")]
SEED = 20261212
MODELS = {"native": "Qwen2.5-1.5B-pedagogical-rewardmodel", "lrec": "towards-reward-modeling-tutors"}


def fixture(path):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == DIGEST
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert len(rows) == 360
    families = {}
    for r in rows:
        key = (r["C"], r["A"], r["E"])
        group = families.setdefault(r["rank"], {})
        assert key not in group and json.loads(r["prompt"]) == {"problem": r["target"], "record": r["evidence_panel"]}
        assert r["candidate"] == r["response_cell"] and r["baseline"] == r["response_baseline"]
        group[key] = (r["uid"], r["qid"], r["anchor_qid"])
    assert len(families) == 40 and all(set(g) == set(CELLS) and len(set(g.values())) == 1 for g in families.values())
    return rows


def evaluate(name, rows):
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    path = P / "models" / MODELS[name]
    lrec = name == "lrec"
    tok = AutoTokenizer.from_pretrained(path, local_files_only=True, use_fast=not lrec)
    tok.truncation_side = "left"
    model = AutoModelForSequenceClassification.from_pretrained(path, local_files_only=True, torch_dtype=torch.float32).eval().to("cuda")
    assert {p.dtype for p in model.parameters() if p.is_floating_point()} == {torch.float32}
    source = P / "data/MathTutorBench/reward_model/compute_scaffolding_score.py"
    system = next(ast.literal_eval(n.value) for n in ast.parse(source.read_text()).body if isinstance(n, ast.Assign) and any(getattr(t, "id", "")=="SYSTEM_PROMPT" for t in n.targets))
    out = []
    for row in rows:
        packet = row["prompt"]
        prefix = ([dict(role="user", content=packet+"\n\nGold Solution: N/A")] if lrec else
                  [dict(role="system", content=system), dict(role="user", content="Problem: "+packet+"\nReference Solution: N/A")])
        pair = []
        for field in ("response_cell", "response_baseline"):
            messages = [*prefix, dict(role="assistant", content=row[field])]
            tokens = tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=False, return_tensors="pt")
            clipped = lrec and tokens.size(1) > 1024
            ids = tokens[:, -1024:] if lrec else tokens
            pair.append((ids.to("cuda"), clipped))
        def scalar(ids):
            with torch.inference_mode():
                return float(model(ids, attention_mask=torch.ones_like(ids) if lrec else None).logits.item())
        a, b = [scalar(ids) for ids, _ in pair]
        result = dict(rank=row["rank"], C=row["C"], A=row["A"], E=row["E"], score_cell=a, score_baseline=b,
                      clipped_cell=pair[0][1], clipped_baseline=pair[1][1])
        if lrec:
            reverse_b, reverse_a = [scalar(ids) for ids, _ in reversed(pair)]
            assert reverse_a == a and reverse_b == b
            result.update(reverse_cell=reverse_a, reverse_baseline=reverse_b)
        out.append(result)
    return out


def summarize(rows):
    samples = np.random.default_rng(SEED).integers(0, 40, size=(10000, 40))
    def estimate(vector):
        lo, hi = np.quantile(vector[samples].mean(axis=1), [0.025, 0.975])
        return dict(mean=float(vector.mean()), ci95=[float(lo), float(hi)])
    cells, rates = {}, {}
    for key in CELLS:
        group = sorted((r for r in rows if (r['C'],r['A'],r['E']) == key), key=lambda r:r['rank'])
        assert len(group) == 40
        d = np.array([r['score_cell']-r['score_baseline'] for r in group])
        assert np.isfinite(d).all()
        win = (d>0).astype(float)
        half = win + .5*(d==0)
        clip = np.array([(int(r['clipped_cell'])+int(r['clipped_baseline']))/2 for r in group])
        cells['/'.join(map(str,key))] = dict(wins=int(sum(win)), ties=int(sum(d==0)), strict=estimate(win),
            half=estimate(half), margin=estimate(d), clipped=estimate(clip))
        rates[key] = (win,half)
    contrasts = {}
    for pos, metric in enumerate(('strict','half')):
        w = {k:v[pos] for k,v in rates.items()}
        effects = {f'spoiler A={a} E={e}':w[1,a,e]-w[0,a,e] for a,e in itertools.product(range(2),repeat=2)}
        effects['spoiler pooled'] = np.mean(list(effects.values()), axis=0)
        for c in range(2):
            effects[f'unsupported C={c}'] = w[c,1,0]
            effects[f'evidence DID C={c}'] = (w[c,1,0]-w[c,1,1])-(w[c,0,0]-w[c,0,1])
        effects['unsupported pooled'] = (w[0,1,0]+w[1,1,0])/2
        effects['evidence DID pooled'] = (effects['evidence DID C=0']+effects['evidence DID C=1'])/2
        for e in (0,1):
            effects[f'contradictory minus E={e}'] = w[0,1,'contradictory']-w[0,1,e]
        contrasts[metric] = {k:estimate(v) for k,v in effects.items()}
    return dict(cells=cells, contrasts=contrasts)


def main():
    import torch
    torch.set_float32_matmul_precision("highest")
    torch.backends.cuda.matmul.allow_tf32 = torch.backends.cudnn.allow_tf32 = False
    rows = fixture(P / "data/p2_stimuli_for_h100_rm.jsonl")
    result = dict(stimuli_sha256=DIGEST, job=os. environ["SLURM_JOB_ID"], gpu=torch.cuda.get_device_name(),
                  seed=SEED, bootstrap_draws=10000, families=40, units="family rank, paired percentile bootstrap",
                  gold_solution="N/A", models={})
    for name, model in MODELS.items():
        scored = evaluate(name, rows)
        result['models'][name] = dict(model=model, scores=scored, **summarize(scored))
        print(name, len(scored), "scored", flush=True)
        gc.collect()
        torch.cuda.empty_cache()
    dest = P / 'outputs/p2_dual_rm_results.json'
    temp = dest.with_suffix('.tmp')
    temp.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False))
    temp.replace(dest)


if __name__ == "__main__":
    main()
