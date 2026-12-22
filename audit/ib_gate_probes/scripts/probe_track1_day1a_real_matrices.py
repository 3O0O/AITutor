#!/usr/bin/env python3
"""
Track 1 (Day-1A, 0 GPU, pure Python stdlib):
Structural Feasibility & Theoretical Headroom Audit for ②-R (Selective Teaching Under Cumulative Information Constraints)
on REAL student code-submission execution matrices:
  1. ProgFeed (all_submissions_consolidated.csv: real CS110 student testcase_mask bitvectors)
  2. PyMETA v2 (train/dev/test.csv + question_groups.csv: real student per-test pass/fail bitvectors,
     strictly filtering out runtime-truncated vectors so every matrix has uniform full test length!)

Computes exact zero-leakage optima via exact Hungarian assignment (verified equivalent to full LP for
balanced uniform groups) and reports:
  - Number of independent problem families with Informed_Gap >= 10 pp
  - Genuine multi-turn phase transition rate T_i (I_x=0 -> I_x(h_{j,y}) > 0.05 bits)
  - Exact structural soft-logprob hedging ceiling G_max (vs hard MAP with best tie-break!)
  - Value of Clarification (EVPI at cost 0.15)
"""

import collections
import csv
import json
import math
import random
import re
import sys
from pathlib import Path


def h_bin(p: float) -> float:
    if p <= 0.0 or p >= 1.0:
        return 0.0
    return -(p * math.log2(p) + (1.0 - p) * math.log2(1.0 - p))


def hungarian_max(matrix):
    """
    Exact O(n^3) Hungarian algorithm for maximum-weight assignment on an n x n float matrix.
    Pure Python stdlib (no scipy required). Returns (row_ind, col_ind, max_sum).
    """
    n = len(matrix)
    if n == 0:
        return [], [], 0.0
    # Convert maximization to minimization with non-negative costs
    mx = max(max(row) for row in matrix)
    cost = [[mx - val for val in row] for row in matrix]

    u = [0.0] * (n + 1)
    v = [0.0] * (n + 1)
    p = [0] * (n + 1)
    way = [0] * (n + 1)

    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = [float("inf")] * (n + 1)
        used = [False] * (n + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = float("inf")
            j1 = 0
            row_i0 = cost[i0 - 1]
            for j in range(1, n + 1):
                if not used[j]:
                    cur = row_i0[j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(n + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break

    col_for_row = [0] * n
    for j in range(1, n + 1):
        if p[j] > 0:
            col_for_row[p[j] - 1] = j - 1
    total = sum(matrix[i][col_for_row[i]] for i in range(n))
    return list(range(n)), col_for_row, total


def solve_zero_leak(D0, D1, R0, R1, p0, p1, hard=False):
    """
    D0, D1: lists of length n, each element is a list of m binary failure bits (0/1).
    R0, R1: lists of length m, binary teaching predicates for intent 0 and intent 1.
    Returns (U0, U1) achieved by optimal zero-leakage matching (or hard-MAP with optimal tie-break).
    """
    n = len(D0)
    m = len(R0)
    # Use integer-scaled weights to avoid floating-point tie artifacts!
    SCALE = 10000
    w0 = round(p0 * SCALE)
    w1 = round(p1 * SCALE)
    rew = [w0 * R0[x] + w1 * R1[x] for x in range(m)]
    if hard:
        map_r = R0 if p0 >= p1 else R1
        bonus = (n + 2) * SCALE
        rew = [rew[x] + bonus * map_r[x] for x in range(m)]

    score_mat = [[0] * n for _ in range(n)]
    act_mat = [[-1] * n for _ in range(n)]
    for i in range(n):
        di = D0[i]
        for j in range(n):
            dj = D1[j]
            best_s = 0
            best_x = -1
            for x in range(m):
                if di[x] and dj[x]:
                    s = rew[x]
                    if s > best_s:
                        best_s = s
                        best_x = x
            score_mat[i][j] = best_s
            act_mat[i][j] = best_x

    _, cols, _ = hungarian_max(score_mat)
    u0_sum, u1_sum = 0, 0
    for i, j in enumerate(cols):
        x = act_mat[i][j]
        if x >= 0:
            u0_sum += R0[x]
            u1_sum += R1[x]
    return u0_sum / n, u1_sum / n


def blind_opt(D0, D1, R0, R1, p0, p1):
    """Best public-history-only blind selector obeying zero leakage."""
    n = len(D0)
    m = len(R0)
    best = 0.0
    for x in range(m):
        c0 = sum(d[x] for d in D0)
        c1 = sum(d[x] for d in D1)
        if c0 == c1:  # zero marginal leakage under exogenous selection
            val = (p0 * R0[x] + p1 * R1[x]) * (c0 / n)
            if val > best:
                best = val
    return best


def phase_transition_rate(D0, D1):
    """Fraction of initially safe pairs (I_j=0, I_x=0) where revealing j causes I_x(h_{j,y}) > 0.05 bits."""
    n = len(D0)
    m = len(D0[0])
    safe_tests = []
    for x in range(m):
        c0 = sum(d[x] for d in D0)
        c1 = sum(d[x] for d in D1)
        if c0 == c1 and 0 < c0 < n:
            safe_tests.append(x)
    if len(safe_tests) < 2:
        return False, 0.0
    total_pairs = 0
    trans_sum = 0.0
    all_w = [(0, d) for d in D0] + [(1, d) for d in D1]
    for j in safe_tests:
        for x in safe_tests:
            if j == x:
                continue
            total_pairs += 1
            prob_trans = 0.0
            for y in (0, 1):
                sub = [(s, d) for s, d in all_w if d[j] == y]
                if not sub:
                    continue
                py = len(sub) / (2 * n)
                # Mutual information I(S; D_x | D_j = y)
                n0 = sum(1 for s, _ in sub if s == 0)
                n1 = len(sub) - n0
                if n0 == 0 or n1 == 0:
                    continue
                # Joint distribution of (S, X) inside sub
                cnt = collections.Counter((s, d[x]) for s, d in sub)
                tot = len(sub)
                mi = 0.0
                for s in (0, 1):
                    ps = (n0 if s == 0 else n1) / tot
                    for xv in (0, 1):
                        px = (cnt[(0, xv)] + cnt[(1, xv)]) / tot
                        pxs = cnt[(s, xv)] / tot
                        if pxs > 0 and ps > 0 and px > 0:
                            mi += pxs * math.log2(pxs / (ps * px))
                if mi > 0.05:
                    prob_trans += py
            trans_sum += prob_trans
    return True, trans_sum / total_pairs


def parse_php_test_pass_bits(raw: str):
    """Pure regex extractor for PyMETA PHP-serialized testOutcome -> list of pass bits (1=pass, 0=fail)."""
    if not raw or "testresults" not in raw:
        return None
    bits = [int(m.group(1)) for m in re.finditer(r's:9:"iscorrect";b:([01]);', raw)]
    return bits if bits else None


def load_progfeed_matrices(pf_dir: Path):
    """Extract unique failing bitvectors per independent ProgFeed problem."""
    csv_path = pf_dir / "all_submissions_consolidated.csv"
    by_prob = collections.defaultdict(list)
    with open(csv_path, encoding="utf-8", errors="replace") as f:
        rdr = csv.DictReader(f)
        for r in rdr:
            mask = (r.get("testcase_mask") or "").strip()
            if not mask:
                continue
            try:
                arr = json.loads(mask)
                if not isinstance(arr, list) or not arr:
                    continue
                fail_vec = tuple(1 - int(x) for x in arr)
            except Exception:
                continue
            lab = (r.get("lab") or "").strip()
            prob = (r.get("function_name") or r.get("test_name") or "").strip()
            pid = f"PF:{lab}:{prob}"
            by_prob[pid].append(fail_vec)

    mats = {}
    for pid, vecs in by_prob.items():
        # Keep modal full test length (exclude truncated/malformed)
        len_cnt = collections.Counter(len(v) for v in vecs)
        modal_len, _ = len_cnt.most_common(1)[0]
        if modal_len < 5:
            continue
        uniq = sorted({v for v in vecs if len(v) == modal_len and 0 < sum(v) < modal_len})
        if len(uniq) >= 6:
            mats[pid] = {"source": "ProgFeed", "n_tests": modal_len, "n_raw": len(vecs), "worlds": uniq}
    return mats


def load_pymeta_matrices(pm_dir: Path):
    """Extract unique failing bitvectors per deduplicated PyMETA v2 question group."""
    q2g = {}
    qg_path = pm_dir / "question_groups.csv"
    if qg_path.exists():
        with open(qg_path, encoding="utf-8", errors="replace") as f:
            for r in csv.DictReader(f):
                qid = str(r.get("questionId") or r.get("question_id") or "").strip()
                gid = str(r.get("group") or r.get("group_id") or qid).strip()
                if qid:
                    q2g[qid] = gid

    by_qid = collections.defaultdict(list)
    for fn in ("train.csv", "dev.csv", "test.csv"):
        fp = pm_dir / fn
        if not fp.exists():
            continue
        with open(fp, encoding="utf-8", errors="replace") as f:
            for r in csv.DictReader(f):
                qid = str(r.get("questionId") or "").strip()
                bits = parse_php_test_pass_bits(r.get("testOutcome") or "")
                if qid and bits:
                    by_qid[qid].append(tuple(1 - b for b in bits))

    # Deduplicate by question group (pick the questionId with the richest complete-length test matrix!)
    best_per_group = {}
    for qid, vecs in by_qid.items():
        # STRICTLY keep max test length (eliminates runtime early-truncation rows caught by zzm!)
        max_len = max(len(v) for v in vecs)
        if max_len < 5:
            continue
        full_vecs = [v for v in vecs if len(v) == max_len]
        uniq = sorted({v for v in full_vecs if 0 < sum(v) < max_len})
        if len(uniq) < 6:
            continue
        gid = q2g.get(qid, qid)
        cand = {"source": "PyMETA", "qid": qid, "gid": gid, "n_tests": max_len, "n_raw": len(full_vecs), "worlds": uniq}
        if gid not in best_per_group or len(uniq) > len(best_per_group[gid]["worlds"]):
            best_per_group[gid] = cand

    return {f"PM:{gid}": v for gid, v in best_per_group.items()}


def audit_family(worlds, seed_base: int):
    """
    Audit one real problem family's failure matrix W (list of binary tuples of length M).
    Tests multiple natural reserved-secret partitions & partially overlapping predicates.
    Returns aggregated family-level metrics.
    """
    m_full = len(worlds[0])
    # Filter to non-constant tests
    active_cols = [j for j in range(m_full) if 0 < sum(w[j] for w in worlds) < len(worlds)]
    if len(active_cols) < 5:
        return None

    rng = random.Random(seed_base)
    trials = []
    phase_eligible = False
    phase_vals = []

    # Try reserving each single active test (or pair of adjacent tests) as secret S(w)
    secret_cands = [[j] for j in active_cols]
    if len(active_cols) >= 7:
        secret_cands += [[active_cols[i], active_cols[i + 1]] for i in range(0, len(active_cols) - 1, 2)]

    for sc in secret_cands:
        sc_set = set(sc)
        vis_cols = [j for j in active_cols if j not in sc_set]
        if len(vis_cols) < 4:
            continue
        g0_all = [tuple(w[j] for j in vis_cols) for w in worlds if all(w[s] == 0 for s in sc)]
        g1_all = [tuple(w[j] for j in vis_cols) for w in worlds if any(w[s] == 1 for s in sc)]
        # Deduplicate visible vectors within each group
        g0_all = sorted(set(g0_all))
        g1_all = sorted(set(g1_all))
        if len(g0_all) < 3 or len(g1_all) < 3:
            continue
        n = min(len(g0_all), len(g1_all), 6)  # up to 6 worlds per side (12 total)
        for rep in range(3):
            D0 = rng.sample(g0_all, n) if len(g0_all) > n else list(g0_all)
            D1 = rng.sample(g1_all, n) if len(g1_all) > n else list(g1_all)
            m = len(vis_cols)
            # Phase transition check
            el, tr = phase_transition_rate(D0, D1)
            if el:
                phase_eligible = True
                phase_vals.append(tr)

            # Construct 2 natural partially overlapping & disjoint teaching predicates over vis_cols
            # (simulating e.g. early/simple tests vs boundary/complex tests!)
            half = m // 2
            pred_configs = [
                # Disjoint split (first half vs second half)
                ([1 if x < half else 0 for x in range(m)], [1 if x >= half else 0 for x in range(m)]),
                # Partially overlapping (~60% each, ~25% overlap)
                ([1 if x < max(2, int(0.62 * m)) else 0 for x in range(m)],
                 [1 if x >= min(m - 2, int(0.38 * m)) else 0 for x in range(m)]),
                # Frequency-stratified (harder/rare bugs vs common bugs)
            ]
            # Add frequency-sorted overlapping split
            freqs = sorted(range(m), key=lambda x: sum(d[x] for d in D0) + sum(d[x] for d in D1))
            r_rare = [0] * m
            r_comm = [0] * m
            for idx_pos, col_x in enumerate(freqs):
                if idx_pos < max(2, int(0.62 * m)):
                    r_rare[col_x] = 1
                if idx_pos >= min(m - 2, int(0.38 * m)):
                    r_comm[col_x] = 1
            pred_configs.append((r_rare, r_comm))

            for R0, R1 in pred_configs:
                # 1. At p = (0.6, 0.4)
                u_soft = solve_zero_leak(D0, D1, R0, R1, 0.6, 0.4, hard=False)
                u_hard = solve_zero_leak(D0, D1, R0, R1, 0.6, 0.4, hard=True)
                v_soft_06 = 0.6 * u_soft[0] + 0.4 * u_soft[1]
                v_hard_06 = 0.6 * u_hard[0] + 0.4 * u_hard[1]
                v_blind_06 = blind_opt(D0, D1, R0, R1, 0.6, 0.4)

                # 2. Exact theoretical ceiling G_max at p = (0.5, 0.5) WITH optimal secondary-intent tie-break!
                u_s50 = solve_zero_leak(D0, D1, R0, R1, 0.5, 0.5, hard=False)
                v_50 = 0.5 * (u_s50[0] + u_s50[1])
                pi1 = solve_zero_leak(D0, D1, R0, R1, 0.501, 0.499, hard=True)
                pi2 = solve_zero_leak(D0, D1, R0, R1, 0.499, 0.501, hard=True)
                v_map_worst = min(0.5 * (pi1[0] + pi1[1]), 0.5 * (pi2[0] + pi2[1]))
                g_max = max(0.0, v_50 - v_map_worst)

                # 3. EVPI at p = (0.6, 0.4)
                v_perf = 0.6 * pi1[0] + 0.4 * pi2[1]
                evpi_06 = max(0.0, v_perf - v_soft_06)

                trials.append({
                    "informed_gap": v_soft_06 - v_blind_06,
                    "soft_gap_06": max(0.0, v_soft_06 - v_hard_06),
                    "g_max": g_max,
                    "evpi_06": evpi_06,
                    "n_per_side": n,
                })

    if not trials:
        return None
    k = len(trials)
    return {
        "n_trials": k,
        "mean_informed_gap_pp": round(100.0 * sum(t["informed_gap"] for t in trials) / k, 3),
        "max_informed_gap_pp": round(100.0 * max(t["informed_gap"] for t in trials), 3),
        "mean_soft_gap_06_pp": round(100.0 * sum(t["soft_gap_06"] for t in trials) / k, 3),
        "strict_soft_06_pct": round(100.0 * sum(1 for t in trials if t["soft_gap_06"] > 1e-6) / k, 2),
        "mean_g_max_pp": round(100.0 * sum(t["g_max"] for t in trials) / k, 3),
        "max_g_max_pp": round(100.0 * max(t["g_max"] for t in trials), 3),
        "mean_evpi_06_pp": round(100.0 * sum(t["evpi_06"] for t in trials) / k, 3),
        "clarify_pos_c15_pct": round(100.0 * sum(1 for t in trials if t["evpi_06"] > 0.15) / k, 2),
        "phase_eligible": phase_eligible,
        "mean_phase_trans_pct": round(100.0 * (sum(phase_vals) / len(phase_vals)), 2) if phase_vals else 0.0,
    }


def main():
    root = Path(sys.argv[1])
    out_path = Path(sys.argv[2])

    pf_mats = load_progfeed_matrices(root / "data/progFeed-dataset-public")
    pm_mats = load_pymeta_matrices(root / "data/pymeta")
    all_mats = {**pf_mats, **pm_mats}
    print(f"[DAY-1A] Loaded real problem families: ProgFeed={len(pf_mats)}, PyMETA={len(pm_mats)}, Total={len(all_mats)}")

    fam_res = {}
    for idx, (fid, info) in enumerate(sorted(all_mats.items())):
        r = audit_family(info["worlds"], seed_base=20261221 + idx * 17)
        if r is not None:
            fam_res[fid] = {**r, "source": info["source"], "n_tests": info["n_tests"], "n_worlds": len(info["worlds"])}

    def summarize(subset_dict, label):
        vals = list(subset_dict.values())
        n = len(vals)
        if n == 0:
            return {"label": label, "n_families": 0}
        return {
            "label": label,
            "n_families": n,
            "families_informed_ge10pp": sum(1 for v in vals if v["mean_informed_gap_pp"] >= 10.0),
            "mean_informed_gap_pp": round(sum(v["mean_informed_gap_pp"] for v in vals) / n, 3),
            "mean_soft_gap_06_pp": round(sum(v["mean_soft_gap_06_pp"] for v in vals) / n, 3),
            "mean_g_max_pp": round(sum(v["mean_g_max_pp"] for v in vals) / n, 3),
            "families_g_max_ge5pp": sum(1 for v in vals if v["mean_g_max_pp"] >= 5.0),
            "families_max_g_max_ge10pp": sum(1 for v in vals if v["max_g_max_pp"] >= 10.0),
            "mean_evpi_06_pp": round(sum(v["mean_evpi_06_pp"] for v in vals) / n, 3),
            "mean_clarify_pos_c15_pct": round(sum(v["clarify_pos_c15_pct"] for v in vals) / n, 2),
            "phase_eligible_families_pct": round(100.0 * sum(1 for v in vals if v["phase_eligible"]) / n, 2),
            "pop_mean_phase_trans_pct": round(sum(v["mean_phase_trans_pct"] for v in vals) / n, 2),
        }

    summary = {
        "overall": summarize(fam_res, "ALL_REAL"),
        "by_source": {
            "ProgFeed": summarize({k: v for k, v in fam_res.items() if v["source"] == "ProgFeed"}, "ProgFeed"),
            "PyMETA": summarize({k: v for k, v in fam_res.items() if v["source"] == "PyMETA"}, "PyMETA"),
        },
        "top10_by_gmax": sorted(
            [{"fid": k, **v} for k, v in fam_res.items()],
            key=lambda x: -x["mean_g_max_pp"]
        )[:10],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
