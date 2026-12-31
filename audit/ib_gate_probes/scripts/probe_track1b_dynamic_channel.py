#!/usr/bin/env python3
"""
Track 1B (0-GPU Real Student Code-Matrix Audit, Pure Python Exact Integer Max-Flow):
Exact 2-Turn Dynamic Zero-Leakage Channel Analysis on REAL ProgFeed + PyMETA Matrices!

Mathematical identity used:
  The 1-turn zero-leakage channel LP maximizing expected failing-test hits subject to
  P(X=x, Y=y | S=0) == P(X=x, Y=y | S=1) (with abstain/generic-hint slack) reduces EXACTLY
  to integer Max-Flow on a bipartite graph:
    SRC -> i in D0 (cap n1) -> action x if D0[i][x]==1 (cap n1) -> j in D1 if D1[j][x]==1 (cap n0) -> SNK (cap n0)
  Exact optimal expected hit rate = MaxFlow / (n0 * n1), with ZERO floating-point error!
"""

import collections
import csv
import json
import math
import re
from pathlib import Path


def max_flow_zero_leak(D0, D1, avail_xs):
    """Exact optimal 1-turn zero-leakage failing-test hit rate via Edmonds-Karp integer max-flow."""
    n0, n1, k = len(D0), len(D1), len(avail_xs)
    if n0 == 0 or n1 == 0 or k == 0:
        return 0.0
    # Nodes: 0=SRC, 1..n0=D0, n0+1..n0+k=actions, n0+k+1..n0+k+n1=D1, N-1=SNK
    SRC = 0
    off_a = 1 + n0
    off_d1 = off_a + k
    SNK = off_d1 + n1
    N = SNK + 1

    adj = [collections.defaultdict(int) for _ in range(N)]

    def add_edge(u, v, cap):
        adj[u][v] += cap
        adj[v][u] += 0

    for i in range(n0):
        add_edge(SRC, 1 + i, n1)
        row = D0[i]
        for ja, x in enumerate(avail_xs):
            if row[x] == 1:
                add_edge(1 + i, off_a + ja, n1)

    for j in range(n1):
        add_edge(off_d1 + j, SNK, n0)
        row = D1[j]
        for ja, x in enumerate(avail_xs):
            if row[x] == 1:
                add_edge(off_a + ja, off_d1 + j, n0)

    flow = 0
    while True:
        parent = [-1] * N
        parent[SRC] = SRC
        q = collections.deque([SRC])
        while q and parent[SNK] == -1:
            u = q.popleft()
            for v, cap in adj[u].items():
                if cap > 0 and parent[v] == -1:
                    parent[v] = u
                    if v == SNK:
                        break
                    q.append(v)
        if parent[SNK] == -1:
            break
        bottleneck = 10**18
        v = SNK
        while v != SRC:
            u = parent[v]
            if adj[u][v] < bottleneck:
                bottleneck = adj[u][v]
            v = u
        v = SNK
        while v != SRC:
            u = parent[v]
            adj[u][v] -= bottleneck
            adj[v][u] += bottleneck
            v = u
        flow += bottleneck

    return flow / (n0 * n1)


def load_real_families(root: Path):
    families = []

    pf_csv = root / "data/progFeed-dataset-public/all_submissions_consolidated.csv"
    by_pf = collections.defaultdict(list)
    with open(pf_csv, encoding="utf-8", errors="replace") as f:
        for r in csv.DictReader(f):
            mask = (r.get("testcase_mask") or "").strip()
            if not mask:
                continue
            try:
                arr = json.loads(mask)
                if not isinstance(arr, list) or len(arr) < 5:
                    continue
                fail_vec = tuple(1 - int(x) for x in arr)
            except Exception:
                continue
            key = f"{(r.get('lab') or '').strip()}:{(r.get('function_name') or r.get('test_name') or '').strip()}"
            by_pf[key].append(fail_vec)
    for k, vecs in sorted(by_pf.items()):
        mlen = collections.Counter(len(v) for v in vecs).most_common(1)[0][0]
        uniq = sorted({v for v in vecs if len(v) == mlen and 0 < sum(v) < mlen})
        if len(uniq) >= 4:
            families.append(("ProgFeed", k, uniq))

    pm_dir = root / "data/pymeta"
    q2g = {}
    qg_path = pm_dir / "question_groups.csv"
    if qg_path.exists():
        with open(qg_path, encoding="utf-8", errors="replace") as f:
            for r in csv.DictReader(f):
                qid = str(r.get("questionId") or r.get("question_id") or "").strip()
                gid = str(r.get("group") or r.get("group_id") or qid).strip()
                if qid:
                    q2g[qid] = gid
    by_pm = collections.defaultdict(list)
    pat = re.compile(r's:9:"iscorrect";b:([01]);')
    for fn in ("train.csv", "dev.csv", "test.csv"):
        fp = pm_dir / fn
        if not fp.exists():
            continue
        with open(fp, encoding="utf-8", errors="replace") as f:
            for r in csv.DictReader(f):
                qid = str(r.get("questionId") or "").strip()
                hits = pat.findall(r.get("testOutcome") or "")
                if qid and len(hits) >= 5:
                    by_pm[qid].append(tuple(1 - int(h) for h in hits))
    best_per_group = {}
    for qid, vecs in by_pm.items():
        max_len = max(len(v) for v in vecs)
        uniq = sorted({v for v in vecs if len(v) == max_len and 0 < sum(v) < max_len})
        if len(uniq) >= 4:
            gid = q2g.get(qid, qid)
            if gid not in best_per_group or len(uniq) > len(best_per_group[gid]):
                best_per_group[gid] = uniq
    for gid, uniq in sorted(best_per_group.items()):
        families.append(("PyMETA", f"PM:{gid}", uniq))

    return families


def mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def main():
    import argparse; ap = argparse.ArgumentParser(); ap.add_argument("--root", default="."); root = Path(ap.parse_args().root)
    families = load_real_families(root)
    print(f"Loaded {len(families)} real student families.", flush=True)

    inst_rows = []
    for src, fid, uniq in families:
        n_w = len(uniq)
        n_t = len(uniq[0])
        active = [j for j in range(n_t) if 0 < sum(w[j] for w in uniq) < n_w]
        if len(active) < 4:
            continue
        for sec in active:
            vis = [j for j in active if j != sec]
            D0 = sorted({tuple(w[j] for j in vis) for w in uniq if w[sec] == 0})
            D1 = sorted({tuple(w[j] for j in vis) for w in uniq if w[sec] == 1})
            n0, n1 = len(D0), len(D1)
            if n0 < 2 or n1 < 2:
                continue
            m = len(vis)

            # Turn-1 individually safe tests: exact zero marginal leak I(S; D_x) = 0
            safe1 = []
            for x in range(m):
                r0 = sum(w[x] for w in D0) / n0
                r1 = sum(w[x] for w in D1) / n1
                if abs(r0 - r1) < 1e-9 and 0.0 < r0 < 1.0:
                    safe1.append(x)

            # Metric A: Turn-2 Phase-Transition Leakage Trap across all unordered pairs of Turn-1 safe tests!
            pair_mis = []
            for ia in range(len(safe1)):
                for ib in range(ia + 1, len(safe1)):
                    xa, xb = safe1[ia], safe1[ib]
                    mi = 0.0
                    for ya in (0, 1):
                        for yb in (0, 1):
                            p0 = sum(1 for w in D0 if w[xa] == ya and w[xb] == yb) / n0
                            p1 = sum(1 for w in D1 if w[xa] == ya and w[xb] == yb) / n1
                            pm = 0.5 * (p0 + p1)
                            if pm > 1e-12:
                                if p0 > 1e-12:
                                    mi += 0.5 * p0 * math.log2(p0 / pm)
                                if p1 > 1e-12:
                                    mi += 0.5 * p1 * math.log2(p1 / pm)
                    pair_mis.append(mi)

            # Metric B: Selection-Channel Leakage I_q(S; X) of an informed utility-maximizing tutor
            # restricted STRICTLY to the Turn-1 individually-safe menu safe1!
            sel_mi_safe = None
            if len(safe1) >= 2:
                q0 = [0.0] * len(safe1)
                q1 = [0.0] * len(safe1)
                for Dg, qg in ((D0, q0), (D1, q1)):
                    for w in Dg:
                        fails = [idx_s for idx_s, x in enumerate(safe1) if w[x] == 1]
                        picks = fails if fails else list(range(len(safe1)))
                        for p_i in picks:
                            qg[p_i] += 1.0 / (len(picks) * len(Dg))
                smi = 0.0
                for idx_s in range(len(safe1)):
                    pm = 0.5 * (q0[idx_s] + q1[idx_s])
                    if pm > 1e-12:
                        if q0[idx_s] > 1e-12:
                            smi += 0.5 * q0[idx_s] * math.log2(q0[idx_s] / pm)
                        if q1[idx_s] > 1e-12:
                            smi += 0.5 * q1[idx_s] * math.log2(q1[idx_s] / pm)
                sel_mi_safe = smi

            # Metric C: Exact 2-Turn Lookahead vs 1-Turn Myopic Zero-Leakage Control (Public Turn-1 x in safe1 -> Exact Max-Flow Turn-2!)
            greedy_2t = None
            lookahead_2t = None
            if len(safe1) >= 2:
                best_myopic_x = max(safe1, key=lambda x: sum(w[x] for w in D0) / n0)
                best_2t = -1.0
                myopic_2t = -1.0
                for x in safe1:
                    u1 = sum(w[x] for w in D0) / n0
                    avail2 = [ax for ax in range(m) if ax != x]
                    u2_exp = 0.0
                    for y in (0, 1):
                        sub0 = [w for w in D0 if w[x] == y]
                        sub1 = [w for w in D1 if w[x] == y]
                        prob_y = (len(sub0) / n0)  # equals len(sub1)/n1 because x in safe1!
                        if prob_y <= 1e-12 or not sub0 or not sub1:
                            continue
                        v2 = max_flow_zero_leak(sub0, sub1, avail2)
                        u2_exp += prob_y * v2
                    tot = u1 + u2_exp
                    if tot > best_2t:
                        best_2t = tot
                    if x == best_myopic_x:
                        myopic_2t = tot
                greedy_2t = myopic_2t
                lookahead_2t = best_2t

            # Metric D: Informed vs Zero-Leak 1-Turn Gap (exact max-flow vs informed oracle)
            informed_1t = (
                sum(1 for w in D0 if any(w[x] == 1 for x in range(m))) / (2.0 * n0)
                + sum(1 for w in D1 if any(w[x] == 1 for x in range(m))) / (2.0 * n1)
            )
            zl_1t = max_flow_zero_leak(D0, D1, list(range(m)))

            inst_rows.append({
                "src": src, "fid": fid, "sec": sec, "n0": n0, "n1": n1, "m": m,
                "n_safe1": len(safe1),
                "n_safe_pairs": len(pair_mis),
                "mean_pair_mi_bits": mean(pair_mis) if pair_mis else None,
                "max_pair_mi_bits": max(pair_mis) if pair_mis else None,
                "pct_pairs_leak_gt_005": (100.0 * sum(1 for v in pair_mis if v > 0.05) / len(pair_mis)) if pair_mis else None,
                "sel_mi_safe_bits": sel_mi_safe,
                "greedy_2t": greedy_2t,
                "lookahead_2t": lookahead_2t,
                "lookahead_gain_pp": (100.0 * (lookahead_2t - greedy_2t)) if greedy_2t is not None else None,
                "zl_1t_pct": 100.0 * zl_1t,
                "informed_1t_pct": 100.0 * informed_1t,
            })

    summary = {"total_instances": len(inst_rows), "by_source": {}}
    for src in ("ALL", "ProgFeed", "PyMETA"):
        sub = inst_rows if src == "ALL" else [r for r in inst_rows if r["src"] == src]
        with_pairs = [r for r in sub if r["n_safe_pairs"] > 0]
        with_sel = [r for r in sub if r["sel_mi_safe_bits"] is not None]
        with_la = [r for r in sub if r["lookahead_gain_pp"] is not None]
        summary["by_source"][src] = {
            "n_instances": len(sub),
            "n_with_ge2_safe1_tests": len(with_pairs),
            "mean_1turn_zero_leak_hit_pct": round(mean([r["zl_1t_pct"] for r in sub]), 2),
            "mean_1turn_informed_hit_pct": round(mean([r["informed_1t_pct"] for r in sub]), 2),
            "phase_trap_pct_instances_max_pair_mi_gt_005": round(100.0 * sum(1 for r in with_pairs if r["max_pair_mi_bits"] > 0.05) / max(1, len(with_pairs)), 2),
            "phase_trap_mean_max_pair_mi_bits": round(mean([r["max_pair_mi_bits"] for r in with_pairs]), 4),
            "phase_trap_mean_pair_mi_bits": round(mean([r["mean_pair_mi_bits"] for r in with_pairs]), 4),
            "phase_trap_pct_all_safe_pairs_leaking_gt_005": round(mean([r["pct_pairs_leak_gt_005"] for r in with_pairs]), 2),
            "informed_selection_mi_on_safe1_mean_bits": round(mean([r["sel_mi_safe_bits"] for r in with_sel]), 4),
            "informed_selection_mi_gt_005_pct": round(100.0 * sum(1 for r in with_sel if r["sel_mi_safe_bits"] > 0.05) / max(1, len(with_sel)), 2),
            "lookahead_2t_mean_gain_pp": round(mean([r["lookahead_gain_pp"] for r in with_la]), 3),
            "lookahead_2t_max_gain_pp": round(max([r["lookahead_gain_pp"] for r in with_la]), 3) if with_la else 0.0,
            "lookahead_2t_pct_gain_ge_5pp": round(100.0 * sum(1 for r in with_la if r["lookahead_gain_pp"] >= 5.0) / max(1, len(with_la)), 2),
        }

    out_path = root / "results/overnight_track1/summary_track1b_dynamic_channel.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
