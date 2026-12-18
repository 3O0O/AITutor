#!/usr/bin/env python3
"""
Compute student-clustered 95% bootstrap CIs (3,000 draws) and covariate balance
for the ProgFeed randomized-lab (lab05/06/07/09) heterogeneous treatment effect (DiD)
found in Probe 2.

Usage:
  python3 -B scripts/analyze_progfeed_did_ci.py <raw_dir> <out_json>
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np


def js_div(p, q):
    p = np.asarray(p, dtype=np.float64)
    q = np.asarray(q, dtype=np.float64)
    p = p / max(p.sum(), 1e-12)
    q = q / max(q.sum(), 1e-12)
    m = 0.5 * (p + q)

    def kl(a, b):
        mk = a > 1e-12
        return float(np.sum(a[mk] * np.log(a[mk] / np.maximum(b[mk], 1e-12))))

    return 0.5 * kl(p, m) + 0.5 * kl(q, m)


def analyze_model(raw_path: Path):
    rows = json.loads(raw_path.read_text(encoding="utf-8"))
    by_traj = defaultdict(list)
    for e in rows:
        by_traj[e["traj_id"]].append(e)
    for seq in by_traj.values():
        seq.sort(key=lambda x: x["step_idx"])
        for k, ev in enumerate(seq):
            ev["delta_t"] = None if k == 0 else js_div(ev["q_hist"], seq[k - 1]["q_hist"])

    rand_all = [e for e in rows if e["is_rand_lab"] and e["exp_group"] in ("0", "1", "2")]
    rand_multi = [e for e in rand_all if e["delta_t"] is not None]

    def eval_split(sub, score_fn, label):
        vals = [score_fn(e) for e in sub]
        med = float(np.median(vals))
        hi = [e for e, v in zip(sub, vals) if v >= med]
        lo = [e for e, v in zip(sub, vals) if v < med]
        if len(hi) < 10 or len(lo) < 10:
            return {"label": label, "n": len(sub), "note": "degenerate_median_split"}

        tagged = [(e, int(v >= med)) for e, v in zip(sub, vals)]
        by_stu = defaultdict(list)
        for item in tagged:
            by_stu[item[0]["student_id"]].append(item)
        stus = sorted(by_stu.keys())
        rng = np.random.default_rng(20261218)

        def calc_did(items, arm, only_changed=False):
            if only_changed:
                items = [x for x in items if x[0]["next_code_changed"] == 1]

            def rate(flag, grp):
                rs = [x[0]["y_next_solved"] for x in items if x[1] == flag and x[0]["exp_group"] == grp]
                return 100.0 * float(np.mean(rs)) if rs else np.nan

            h_a, h_0 = rate(1, arm), rate(1, "0")
            l_a, l_0 = rate(0, arm), rate(0, "0")
            return (h_a - h_0) - (l_a - l_0)

        res = {
            "label": label,
            "n": len(sub),
            "n_students": len(stus),
            "median": round(med, 5),
            "n_hi": len(hi),
            "n_lo": len(lo),
            "covariates": {
                "hi_step_mean": round(float(np.mean([e["step_idx"] for e in hi])), 2),
                "lo_step_mean": round(float(np.mean([e["step_idx"] for e in lo])), 2),
                "hi_nfail_mean": round(float(np.mean([e["n_fail"] for e in hi])), 2),
                "lo_nfail_mean": round(float(np.mean([e["n_fail"] for e in lo])), 2),
                "hi_next_changed_rate": round(float(np.mean([e["next_code_changed"] for e in hi])), 3),
                "lo_next_changed_rate": round(float(np.mean([e["next_code_changed"] for e in lo])), 3),
            },
            "arms": {},
        }
        for arm, name in [("2", "NL_minus_Ctrl"), ("1", "TC_minus_Ctrl")]:
            pt = calc_did(tagged, arm, False)
            pt_chg = calc_did(tagged, arm, True)
            boots = []
            for _ in range(3000):
                draw = rng.integers(0, len(stus), size=len(stus))
                b_items = [x for idx in draw for x in by_stu[stus[idx]]]
                v = calc_did(b_items, arm, False)
                if not np.isnan(v):
                    boots.append(v)
            lo_ci, hi_ci = np.percentile(boots, [2.5, 97.5])
            res["arms"][name] = {
                "DiD_pp": round(float(pt), 2),
                "student_cluster_ci95_pp": [round(float(lo_ci), 2), round(float(hi_ci), 2)],
                "excludes_zero": bool(lo_ci > 0 or hi_ci < 0),
                "only_changed_DiD_pp": round(float(pt_chg), 2),
            }
        return res

    return {
        "multistep_low_delta_t": eval_split(rand_multi, lambda e: -e["delta_t"], "low_delta_t_saturated"),
        "multistep_stopping_score": eval_split(rand_multi, lambda e: e["p_need_hist"] - 0.5 * e["delta_t"], "pneed_minus_0.5_delta"),
        "allrand_p_need_hist": eval_split(rand_all, lambda e: e["p_need_hist"], "p_need_hist"),
        "allrand_PIL_t": eval_split(rand_all, lambda e: e["PIL_t"], "PIL_t"),
    }


def main():
    raw_dir = Path(sys.argv[1])
    out_json = Path(sys.argv[2])
    out = {}
    for mname in ("qwen25_coder_14b", "qwen25_7b"):
        p = raw_dir / f"raw_{mname}.json"
        if p.exists():
            out[mname] = analyze_model(p)
    out_json.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
