from inventory import HERE, ROOT
import os
os.chdir(ROOT)
import hashlib, json, runpy
from collections import defaultdict
from pathlib import Path

d = runpy.run_path("audit/v2_certify/gate0/build_gate0_cohort.py")
c = d["Corpus"]()
def stem(e):
    return c.fingerprints[e.qid][0]
def ids(e):
    return (e.uid, e.qid, stem(e))
def cols(es):
    return [set(col) for col in zip(*(ids(e) for e in es))]
def count(es):
    return (len(es), *(len(col) for col in cols(es)))
def digest(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()
def rank(*parts):
    return digest("\0".join(("ACL-MAIN-20261212-v1", *parts)))

silver = {e.uid: e for e in c.silver}
p = Path("audit/v2_certify/gate0/gate0_public_inputs.jsonl")
gate = [silver[json.loads(line)["uid"]] for line in p.read_text().splitlines()]
g, h = cols(c.gold), cols(gate)
raw = [e for e in c.silver if all(v not in gs | hs for v, gs, hs in zip(ids(e), g, h))]
base = [e for e in raw if e.qid not in d["GOLD_TEXT_ALIASES"]]
old = {e.uid for e in d["eligible"](c)[0]}
print("Gold, Gate, Silver, fresh, alias-clean:", *(count(x) for x in (c.gold, gate, c.silver, raw, base)))
block = g[2] | h[2] | {stem(e) for e in base}
anchored = {stem(e) for e in base if c.anchor_indices(e)}

def prefixes(q):
    paths = [k.split("----") for k in c.info[q]["concepts"]]
    return {"----".join(p[:n]) for p in paths if p[0] in d["KC_ROOTS"]
            for n in range(2, len(p) + 1)}
def historical(e):
    seq = c.seqs[e.uid]
    seen, pairs = set(), []
    for turn in reversed(seq[:-1]):
        q = turn["question"]
        if q in seen:
            continue
        seen.add(q)
        if (turn["timestamp"] >= seq[-1]["timestamp"] or turn["response"] != 1
            or c.flags[q] or c.fingerprints[q][0] in block or q in d["GOLD_TEXT_ALIASES"]):
            continue
        depth = max((len(k.split("----")) for k in prefixes(q) & prefixes(e.qid)), default=0)
        if depth >= 2:
            pairs.append((depth, q))
    return [q for _, q in sorted(set(pairs), key=lambda x: (-x[0], rank("anchor", e.uid, x[1])))]

families, prior = defaultdict(list), {}
for e in base:
    if c.flags[e.qid] or stem(e) in anchored:
        continue
    prior[e.uid] = historical(e)
    if prior[e.uid]:
        families[stem(e)].append(e)
chosen = sorted(families, key=lambda s: rank("factor-family", s))[:60]
fac = [min(families[s], key=lambda e: rank("factor-uid", e.uid)) for s in chosen]
used, anchors = set(), {}
for e in fac:
    q = next(q for q in prior[e.uid] if c.fingerprints[q][0] not in used)
    anchors[e.uid] = q
    used.add(c.fingerprints[q][0])
pool = defaultdict(list)
for e in base:
    if stem(e) not in chosen:
        pool[stem(e)].append(e)
ordered = [min(pool[s], key=lambda e: rank("cert-uid", e.uid))
           for s in sorted(pool, key=lambda s: rank("cert-family", s))]
cert, dev, spare = ordered[:200], ordered[200:224], ordered[224:]
assert count(fac + cert + dev + spare) == (299, 299, 299, 299)
print("factor, cert, dev, spare:", *(len(z) for z in (fac, cert, dev, spare)))
print("quality / anchor / old eligible+anchor:", sum(not c.flags[e.qid] for e in cert),
      sum(bool(c.anchor_indices(e)) for e in cert),
      sum(e.uid in old and bool(c.anchor_indices(e)) for e in cert))
for es in (fac, cert):
    print(digest("".join(f"{e.uid},{e.qid}\n" for e in es)))
print(digest("".join(f"{e.uid},{e.qid},{anchors[e.uid]}\n" for e in fac)))
def public_episode(c, e, indices, episode_id):
    seq = c.seqs[e.uid]
    target = c.info[e.qid]
    prior = c.prior(e)
    related = [t for _, t in prior if c.kcs[t["question"]] & c.kcs[e.qid]]
    history = [{"qid": t["question"], "date": t["timestamp"], "kc": c.info[t["question"]]["concepts"],
                "correct": bool(t["response"])} for _, t in prior[-10:]]
    anchors = []
    pointers = []
    for i in indices[:5]:
        t = seq[i]
        qid = t["question"]
        info = c.info[qid]
        anchors.append({"qid": qid, "date": t["timestamp"], "kc": info["concepts"],
                        "stem": info["content"], "options": info["options"]})
        pointers.append({"qid": qid, "turn_index": i, "question_line": c.question_lines[qid]})
    pin = anchors[0] if anchors else None
    identity = {"episode_id": episode_id, "uid": e.uid, "current_qid": e.qid}
    public = {**identity, "target_question_public": {"stem": target["content"], "options": target["options"],
              "type": target["type"], "kc": target["concepts"]},
              "kc_stats": {"prior_attempts": len(prior), "prior_correct": sum(t["response"] for _, t in prior),
                           "same_kc_attempts": len(related), "same_kc_correct": sum(t["response"] for t in related)},
              "top5_positive_anchors": anchors, "pinned_anchor": pin, "recent_history_compact": history}

    return public
hashes = [digest(''.join(f'{e.uid},{e.qid}\n' for e in es)) for es in (fac,cert)]
hashes.append(digest(''.join(f'{e.uid},{e.qid},{anchors[e.uid]}\n' for e in fac)))
assert hashes == ['c87a343b1726f09adef2a7541b552d89e382aba76c189c13b148399619433f76','eb842a307378cfa275e39bd01fe644c3afe98ee442d67e135e65a710d0c8a764','85f05eef9fd64617ac9a9ac5fa12af76dd1f2fefcfca5fc2c4b1d8a168579ffa']
inputs=[d['DATA']/d['SILVER'], d['DATA']/d['GOLD'], p]
source_hashes={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in inputs}
assert list(source_hashes.values())==['197f6726f2b2e2ead971b90e81829fcf564ff86277d4b1ee9660a7009be06676','03f72952c60aa3ec016670bbdc0c702f9a97b031b31140191087934469ddf828','3b8513ab3e307ce2293afa01e4278c388077a813b407b00cf86ca3ea5ecf67da']
overlaps={}
for name, group in [('gold1000',c.gold),('gate0_1',gate),('factorial60',fac),('cert200',cert)]:
    overlaps[name]=dict(zip(('uid','target_qid','normalized_stem'),[len(a & b) for a,b in zip(cols(dev),cols(group))]))
    assert not any(overlaps[name].values())
rows=[]
for i,e in enumerate(dev,1):
    latest={t['question']:j for j,t in enumerate(c.seqs[e.uid][:-1])}
    indices=[latest[q] for q in historical(e)]
    rows.append(public_episode(c,e,indices,f'P1-{i:03}'))
raw=''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows)
receipt=dict(cohort_sha256=digest(raw), n=len(rows),overlaps=overlaps,pinned=sum(bool(r['pinned_anchor']) for r in rows),anchor_rule='Appendix A historical(e), highest KC prefix depth then seeded rank; latest prior outcome',strict_anchor_count=sum(bool(c.anchor_indices(e)) for e in dev),cert_anchor_ceiling=sum(bool(historical(e)) for e in cert),inputs=source_hashes,assignment_commitments=hashes,flags={r['episode_id']:c.flags[r['current_qid']] for r in rows})
for filename,content in [('p1_cohort_24.jsonl',raw),('cohort_disjointness_receipt.json',json.dumps(receipt,indent=2)+'\n')]:
    path=HERE/filename
    if path.exists():
        assert path.read_text()==content
    else:
        path.write_text(content)
print(receipt)
