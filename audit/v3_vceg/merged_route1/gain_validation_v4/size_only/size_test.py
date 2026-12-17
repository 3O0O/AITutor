"""Conditional comparison for two whole classrooms per problem, known complete roster."""
import argparse
import csv
from collections import Counter
from fractions import Fraction
import hashlib
import json
from math import comb, exp, fsum
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
THETAS = (0., .025, .05, .10, .20)
LOCKED = {
    "size_only/design.md": "5c8d2ecece9811cbdd81e042d0ce980ca6e750adf88153bb19376967e0219f80",
    "archive/input/counts.csv": "e66ccebdf49e8508878f414f87fa811776ddc911c1cb83e265d50ad43cef154c",
    "paired_gate/results.json": "93b8c7d830173ef53f9a05dfa7701cd76177f328554afcf7166aa2428f597d0e",
}


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def add_laws(a, b):
    res = Counter()
    for x, m in a.items():
        for y, n in b.items():
            res[x+y] += m*n
    return res


def subset_law(changes, k):
    """Coefficient of z^k in the product over distinct IDs of (1+z t^delta)."""
    check(type(k) is int and 0 <= k <= len(changes), "invalid accepted count")
    layers = [Counter({0: 1})] + [Counter() for _ in range(k)]
    for h, d in enumerate(changes,1):
        for j in range(min(h,k),0,-1):
            for value, count in layers[j-1].items():
                layers[j][value+d] += count
    check(sum(layers[k].values()) == comb(len(changes),k), "subset mass")
    return layers[k]


def prepare(rows,n=16,cap=12):
    check(type(n) is int and type(cap) is int and 0 <= cap <= n and n > 0, "invalid design")
    u = Counter({0:1})
    crossed, ids = [], set()
    stable, informative, k, obs_u, obs_v = 0,0,0,0,0
    for uid,x,y in rows:
        check(isinstance(uid,str) and uid.strip() and uid.strip()==uid and uid not in ids, "bad ID")
        check(all(type(v) is int and 0 <= v <= n for v in (x,y)), "bad hits")
        ids.add(uid)
        if max(x,y) <= cap:
            stable += 1
            obs_u += y-x
            if x != y:
                informative += 1
                u = add_laws(u, {x-y:1, y-x:1})
        elif min(x,y) <= cap:
            crossed.append(abs(x-y))
            if x <= cap:
                obs_v += y-x
                k += 1
    check(stable+k>0, "empty accepted list")
    v = subset_law(crossed,k)
    check(obs_u in u and obs_v in v and sum(u.values()) == 2**informative, "support")
    expected = Fraction(k*sum(crossed),len(crossed)) if crossed else Fraction()
    check(sum(j*w for j,w in v.items()) == sum(v.values())*expected, "subset mean")
    meta = dict(pairs=len(ids), n=n, cap=cap, stable=stable, informative=informative,
                crossing=len(crossed), never=len(ids)-stable-len(crossed), k=k, kept=stable+k,
                possible_lists=sum(v.values()), observed_u=obs_u, observed_v=obs_v,
                observed_total=obs_u+obs_v, expected_v=float(expected))
    return meta,u,v


def upper(law,observed):
    denom = sum(law.values())
    tail = 0
    strict = None
    for score in sorted(law,reverse=True):
        if 20*(tail+law[score]) > denom:
            break
        strict = score
        tail += law[score]
    p = Fraction(sum(w for x,w in law.items() if x>=observed),denom)
    gamma = Fraction(denom-20*tail,20*law[score])
    check(0 <= gamma < 1 and (strict is not None and observed >= strict) == (p<=Fraction(1,20)),
          "tail disagreement")
    return dict(cut=strict,size=tail/denom,tail=float(p),tail_fraction=str(p),
                random_boundary=score,random_probability=float(gamma))


def tilt(w,theta):
    """Normalized positive-tilt weights. Exact integer support, float exponentials."""
    high = max(w)
    total = sum(w.values())
    raw = {j:(n/total)*exp(theta*(j-high)) for j,n in w.items()}
    mass = fsum(raw.values())
    check(mass>0,"tilt underflow")
    return {j:p/mass for j,p in raw.items()}


def rejection(probs,rule):
    b = rule["random_boundary"]
    size = fsum(p for j,p in probs.items() if j>b)
    return size, size+probs[b]*rule["random_probability"]


def describe(rows,n=16,cap=12):
    meta,u,v = prepare(rows,n,cap)
    sum_law = add_laws(u,v)
    exact_id = upper(u,meta["observed_u"])
    exact_k = upper(sum_law,meta["observed_total"])
    contrasts = {"tilt_D":[],"tilt_U":[]}
    scale = 100/(n*meta["kept"])
    for key, seq in contrasts.items():
        for theta in THETAS:
            # Under either alternative U and V remain independent given k.
            # The ID rule conditions on the observed V, so rejects by U alone.
            pu = tilt(u,theta)
            pv = tilt(v,theta if key == "tilt_D" else 0.)
            pd = add_laws(pu,pv)
            check(abs(fsum(pd.values())-1) < 1e-12, "tilt mass")
            rid, rid_rand = rejection(pu,exact_id)
            rk, rk_rand = rejection(pd,exact_k)
            check(rk_rand+1e-12>=rid_rand if key=="tilt_D" else rid_rand+1e-12>=rk_rand,
                  "likelihood-ratio ordering failed")
            if theta == 0:
                check(abs(rk-exact_k["size"])<1e-12 and abs(rid-exact_id["size"])<1e-12 and
                      all(abs(v-.05)<1e-12 for v in (rk_rand,rid_rand)), "null levels")
            change = (fsum(j*p for j,p in pd.items())-meta["expected_v"])*scale
            seq.append(dict(theta=theta,expected_shift_pp=round(change,10),
                            id_rate=rid,k_rate=rk,k_minus_id_pp=100*(rk-rid),
                            id_rate_randomized=rid_rand,k_rate_randomized=rk_rand,
                            randomized_k_minus_id_pp=100*(rk_rand-rid_rand)))
    return dict(**meta, fixed_ids=exact_id,fixed_count=exact_k,controls=contrasts)


def panels():
    for path,expected in LOCKED.items():
        check(hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==expected,"input changed: "+path)
    out = {"N_TR":[],"N_C":[]}
    with (ROOT/"archive/input/counts.csv").open(newline="") as stream:
        for r in csv.DictReader(stream):
            for panel in ("316","424","721"):
                if r[panel+"_N"]:
                    x = int(r[panel+"_N"])
                    out["N_TR"].append((r["id"],x,int(r["TR_transfer"])))
                    if panel!="316":
                        out["N_C"].append((r["id"],x,int(r[panel+"_C"])))
    check([len(rows) for rows in out.values()]==[336,240],"panel coverage")
    return out


def archived():
    data = panels()
    reference = json.loads((ROOT/"paired_gate/results.json").read_text())
    results = {}
    for name,rows in data.items():
        results[name] = {}
        for tag,pairs in (("N_first",rows),("reversed",[(uid,y,x) for uid,x,y in rows])):
            old = reference[name][tag]
            rec = describe(pairs)
            rule = old["tests"]["pair_screen"]
            check((rec["kept"],rec["k"],rec["informative"],rec["observed_total"])==
                  (old["accepted"],old["fixed"],old["informative"],old["y_hits"]-old["x_hits"]),
                  "paired-gate ID mismatch")
            check(rec["fixed_ids"]["size"]==rule["false_rejection"] and
                  rec["fixed_ids"]["tail"]==rule["stored_orientation_p"],"ID replication")
            check(all(abs(a["id_rate"]-b["detect"])<1e-12 for a,b in
                      zip(rec["controls"]["tilt_D"],old["positive_control"])), "ID power mismatch")
            results[name][tag] = rec
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record",action="store_true",help="write snapshot only if missing")
    args = p.parse_args()
    obj = archived()
    path = HERE/"results.json"
    if args.record:
        with path.open("x") as stream:
            json.dump(obj,stream,indent=2,allow_nan=False)
            stream.write("\n")
    else:
        check(json.loads(path.read_text())==obj,"snapshot mismatch")
    for name,item in obj.items():
        for direction,r in item.items():
            print(name,direction,"kept",r["kept"],"U",r["observed_u"],"V",r["observed_v"],
                  "p(ID)",r["fixed_ids"]["tail"],"p(k)",r["fixed_count"]["tail"])
