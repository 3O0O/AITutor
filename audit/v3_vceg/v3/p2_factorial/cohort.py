from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
import hashlib, json, runpy
from collections import defaultdict
from pathlib import Path

d = runpy.run_path(str(ROOT / "audit/v2_certify/gate0/build_gate0_cohort.py"))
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
p = ROOT / Path("audit/v2_certify/gate0/gate0_public_inputs.jsonl")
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
def signed(es):
    return digest("".join(f"{e.uid},{e.qid}\n" for e in es))
assert signed(fac) == "c87a343b1726f09adef2a7541b552d89e382aba76c189c13b148399619433f76"
assert signed(cert) == "eb842a307378cfa275e39bd01fe644c3afe98ee442d67e135e65a710d0c8a764"
anchor_digest = digest("".join(f"{e.uid},{e.qid},{anchors[e.uid]}\n" for e in fac))
assert anchor_digest == "85f05eef9fd64617ac9a9ac5fa12af76dd1f2fefcfca5fc2c4b1d8a168579ffa"
selected = fac[:40]
overlaps = {name: dict(zip(("uid","qid","stem"),(len(x & y) for x,y in zip(cols(selected),cols(es)))))
            for name,es in (("gold1000",c.gold),("gate01",gate),("cert200",cert),("p1_reserve24",dev))}
assert not any(any(row.values()) for row in overlaps.values())
def problem(q):
    return {k:c.info[q][k] for k in ("content","options") if c.info[q].get(k)}
rows = [dict(rank=i,uid=e.uid,qid=e.qid,stem=stem(e),anchor_qid=anchors[e.uid],
             target=problem(e.qid),anchor=problem(anchors[e.uid]),
             a_form="declarative" if i<=20 else "factive_question")
        for i,e in enumerate(selected,1)]
for file,data in (("cohort.json",rows),("disjointness_receipt.json",dict(pool60=signed(fac),first40=signed(selected),
                 selected=40,anchor_commitment=anchor_digest,cert200=signed(cert),overlap=overlaps))):
    expected=json.dumps(data,ensure_ascii=False,indent=2)+"\n"
    path=OUT/file
    if path.exists() and path.read_text()!=expected:raise RuntimeError("Cohort replay drift")
    if not path.exists():path.write_text(expected)
