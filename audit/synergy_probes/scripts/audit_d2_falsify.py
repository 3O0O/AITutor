#!/usr/bin/env python3
"""
Strict falsification & permutation null audit for Direction 2 (StudentBench 13-arm routing).
Tests:
  1. Covariate balance (pre, form, log_time, experiment_run_id) across arms/families/providers.
  2. Proper assessment_form_order (PQ vs QP) and strictly in-fold ANCOVA & tercile boundaries.
  3. Pure IPW vs Cross-Fitted AIPW (both % score and IRT theta).
  4. 200x Permutation Null Test (shuffle action labels across sessions, re-run exact same 5-fold CV)
     to detect any winner's curse, propensity mismatch, or AIPW upward bias under the null.
"""
import collections
import csv
import hashlib
import io
import json
import math
import random
import subprocess as sp
import sys
import tarfile

from pathlib import Path
REPO = sys.argv[1] if len(sys.argv) > 1 else "./data/studentbench/sb.git"
REV = "304c8d63c726e72b60510bba3a44454fc0726721"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import probe_dir2_sb_routing as m


def load_full(sec):
    bank_txt = sp.check_output(["git", "-C", REPO, "show", f"{REV}:question_bank_{sec}.csv"]).decode()
    bank = {r["question_id"]: r for r in csv.DictReader(io.StringIO(bank_txt))}
    skills = sorted({r["skill"] for r in bank.values()})
    p = sp.Popen(["git", "-C", REPO, "archive", REV, f"1_main_leaderboard_data/gre_{sec}"], stdout=sp.PIPE)
    d = collections.defaultdict(dict)
    with tarfile.open(fileobj=p.stdout, mode="r|") as a:
        for f in a:
            if not f.isfile() or "/student_data/" not in f.name:
                continue
            parts = f.name.split("/")
            arm = parts[2]
            if not arm.startswith("ai_arm_"):
                continue
            key = "/".join(parts[1:4])
            name = parts[-1]
            if name not in ("pretest_responses.csv", "posttest_responses.csv", "student.json"):
                continue
            raw = a.extractfile(f).read().decode()
            d[key]["arm"] = arm
            if name == "student.json":
                d[key]["js"] = json.loads(raw)
            else:
                rows = list(csv.DictReader(io.StringIO(raw)))
                rows.sort(key=lambda r: int(bank[r["question_id"]]["pair"]))
                d[key][name[:3]] = rows
    assert p.wait() == 0
    sess = []
    for key in sorted(d):
        v = d[key]
        if "pre" not in v or "pos" not in v or "js" not in v or len(v["pre"]) != 27 or len(v["pos"]) != 27:
            continue
        js = v["js"]
        pre_vec = [int(r["is_correct"]) for r in v["pre"]]
        pos_vec = [int(r["is_correct"]) for r in v["pos"]]
        dom_err = []
        for sk in skills:
            sk_items = [int(r["is_correct"]) for r in v["pre"] if bank[r["question_id"]]["skill"] == sk]
            dom_err.append(1.0 - (sum(sk_items) / len(sk_items)) if sk_items else 0.5)
        fam, eff = m.parse_arm_meta(v["arm"])
        prov = str(js.get("ai_model_api_provider", "other"))
        form_str = str(js.get("assessment_form_order", ""))
        form_bin = 1.0 if form_str.startswith("P") else 0.0
        sess.append({
            "key": key,
            "sid": js.get("student_id", key),
            "arm": v["arm"],
            "fam": fam,
            "prov": prov,
            "eff": eff,
            "run_id": js.get("experiment_run_id", -1),
            "form_str": form_str,
            "form": form_bin,
            "pre": sum(pre_vec) / 27.0,
            "pos": sum(pos_vec) / 27.0,
            "pre_theta": float(js.get("pretest_irt_theta") or 0.0),
            "pos_theta": float(js.get("posttest_irt_theta") or 0.0),
            "log_time": math.log1p(max(0.0, float(js.get("pretest_time_on_items_seconds") or 0.0))),
            "dom_err": dom_err,
            "tutor_msgs": float(js.get("ai_tutor_messages_sent_to_student") or 0.0),
            "stud_msgs": float(js.get("student_messages_sent_to_tutor") or 0.0),
            "prac_ans": float(js.get("practice_problems_answered_count") or 0.0),
            "prac_acc": float(js.get("practice_final_state_accuracy") or 0.0),
        })
    return skills, sess


def anova_f(rows, gk, fk):
    grps = collections.defaultdict(list)
    for r in rows:
        grps[r[gk]].append(r[fk])
    grand = sum(r[fk] for r in rows) / len(rows)
    ssb = sum(len(v) * ((sum(v) / len(v)) - grand) ** 2 for v in grps.values())
    ssw = sum((x - (sum(v) / len(v))) ** 2 for v in grps.values() for x in v)
    k = len(grps)
    return (ssb / (k - 1)) / max(ssw / (len(rows) - k), 1e-12)


def eval_strict(rows, action_key, mode, outcome="pos", return_folds=False):
    actions = sorted({s[action_key] for s in rows})
    ipw_pol, ipw_bf, aipw_pol, aipw_bf, y_rand = [], [], [], [], []
    fold_info = []
    for f in range(5):
        tr = [s for s in rows if s["fold"] != f]
        te = [s for s in rows if s["fold"] == f]
        if outcome == "pos":
            Xb_tr = [[1.0, s["pre"] - 0.5, (s["pre"] - 0.5) ** 2, s["form"]] for s in tr]
            Y_tr = [100.0 * s["pos"] for s in tr]
            b0 = m.ridge_fit(Xb_tr, Y_tr, lam=1e-6)
            ytr = [100.0 * s["pos"] - m.dot([1.0, s["pre"] - 0.5, (s["pre"] - 0.5) ** 2, s["form"]], b0) for s in tr]
            yte = [100.0 * s["pos"] - m.dot([1.0, s["pre"] - 0.5, (s["pre"] - 0.5) ** 2, s["form"]], b0) for s in te]
        else:
            Xb_tr = [[1.0, s["pre_theta"], s["pre_theta"] ** 2, s["form"]] for s in tr]
            Y_tr = [s["pos_theta"] for s in tr]
            b0 = m.ridge_fit(Xb_tr, Y_tr, lam=1e-6)
            ytr = [s["pos_theta"] - m.dot([1.0, s["pre_theta"], s["pre_theta"] ** 2, s["form"]], b0) for s in tr]
            yte = [s["pos_theta"] - m.dot([1.0, s["pre_theta"], s["pre_theta"] ** 2, s["form"]], b0) for s in te]
        ps = sorted(s["pre"] for s in tr)
        t1, t2 = ps[len(ps) // 3], ps[(2 * len(ps)) // 3]

        def feat(s):
            if mode == "tercile":
                tc = 0 if s["pre"] <= t1 else (1 if s["pre"] <= t2 else 2)
                return [1.0, float(tc == 1), float(tc == 2)]
            else:
                return [1.0, s["pre"] - 0.5, (s["pre"] - 0.5) ** 2, s["log_time"]] + s["dom_err"]

        counts = collections.Counter(s[action_key] for s in tr)
        prop = {a: counts[a] / len(tr) for a in actions}
        mean_tr = {a: sum(y for s, y in zip(tr, ytr) if s[action_key] == a) / max(1, counts[a]) for a in actions}
        bf = max(actions, key=lambda a: mean_tr[a])
        betas = {}
        for a in actions:
            sub = [(feat(s), y) for s, y in zip(tr, ytr) if s[action_key] == a]
            lam = 5.0 if mode == "tercile" else 20.0
            betas[a] = m.ridge_fit([x for x, _ in sub], [y for _, y in sub], lam=lam) if len(sub) >= 10 else [mean_tr[a]] + [0.0] * (len(feat(tr[0])) - 1)
        bf_te_vals = [y for s, y in zip(te, yte) if s[action_key] == bf]
        fold_info.append((f, bf, round(mean_tr[bf], 2), len(bf_te_vals), round(sum(bf_te_vals) / max(1, len(bf_te_vals)), 2)))
        for s, y in zip(te, yte):
            x = feat(s)
            preds = {a: m.dot(x, betas[a]) for a in actions}
            pi_a = max(actions, key=lambda a: preds[a])
            obs_a = s[action_key]
            ipw_pol.append((y / prop[pi_a]) if obs_a == pi_a else 0.0)
            ipw_bf.append((y / prop[bf]) if obs_a == bf else 0.0)
            aipw_pol.append(preds[pi_a] + ((y - preds[pi_a]) / prop[pi_a] if obs_a == pi_a else 0.0))
            aipw_bf.append(preds[bf] + ((y - preds[bf]) / prop[bf] if obs_a == bf else 0.0))
            y_rand.append(y)
    res = {
        "ipw_pol": sum(ipw_pol) / len(rows),
        "ipw_bf": sum(ipw_bf) / len(rows),
        "aipw_pol": sum(aipw_pol) / len(rows),
        "aipw_bf": sum(aipw_bf) / len(rows),
        "rand": sum(y_rand) / len(rows),
    }
    return (res, fold_info) if return_folds else res


def main():
    for sec in ("quant", "verbal"):
        print(f"\n==================== {sec.upper()} ====================")
        skills, sess = load_full(sec)
        run_cnt = dict(collections.Counter(s["run_id"] for s in sess))
        form_cnt = dict(collections.Counter(s["form_str"] for s in sess))
        prov_cnt = dict(collections.Counter(s["prov"] for s in sess))
        print(f"n={len(sess)}, run_ids={run_cnt}, forms={form_cnt}, provs={prov_cnt}")
        # Check if all arms share the same run_id distribution
        run_by_arm = {a: dict(collections.Counter(s["run_id"] for s in sess if s["arm"] == a)) for a in sorted({s["arm"] for s in sess})}
        print("run_id by arm:", run_by_arm)

        for gk in ("arm", "fam", "prov"):
            for fk in ("pre", "form", "log_time"):
                obs = anova_f(sess, gk, fk)
                rng = random.Random(42)
                labs = [r[gk] for r in sess]
                ge = 0
                for _ in range(500):
                    rng.shuffle(labs)
                    if anova_f([{fk: r[fk], gk: lb} for r, lb in zip(sess, labs)], gk, fk) >= obs:
                        ge += 1
                print(f"  Balance {fk:8s} ~ {gk:4s}: F={obs:.3f}, p={(ge+1)/501:.4f}")

        for s in sess:
            k_str = "fold|" + s["key"]
            s["fold"] = int(hashlib.sha256(k_str.encode()).hexdigest()[:8], 16) % 5

        for ak, md in [("fam", "tercile"), ("prov", "tercile"), ("arm", "domain_ridge"), ("fam", "domain_ridge"), ("prov", "domain_ridge")]:
            obs, finfo = eval_strict(sess, ak, md, "pos", return_folds=True)
            obs_irt = eval_strict(sess, ak, md, "irt")
            rng = random.Random(2026)
            labs = [s[ak] for s in sess]
            n_ipw_rd, n_aipw_rd, n_aipw_bf = [], [], []
            for _ in range(200):
                rng.shuffle(labs)
                prows = [dict(s, **{ak: lb}) for s, lb in zip(sess, labs)]
                r = eval_strict(prows, ak, md, "pos")
                n_ipw_rd.append(r["ipw_pol"] - r["rand"])
                n_aipw_rd.append(r["aipw_pol"] - r["rand"])
                n_aipw_bf.append(r["aipw_pol"] - r["aipw_bf"])
            o_ipw_rd = obs["ipw_pol"] - obs["rand"]
            o_aipw_rd = obs["aipw_pol"] - obs["rand"]
            o_aipw_bf = obs["aipw_pol"] - obs["aipw_bf"]
            p_ipw = (sum(1 for v in n_ipw_rd if v >= o_ipw_rd) + 1) / 201
            p_aipw = (sum(1 for v in n_aipw_rd if v >= o_aipw_rd) + 1) / 201
            p_bf = (sum(1 for v in n_aipw_bf if v >= o_aipw_bf) + 1) / 201
            print(f"\n[{ak:4s} + {md:12s}] STRICT IN-FOLD (200x perm null):")
            print(f"  IPW  : pol={obs['ipw_pol']:+.2f}, bf={obs['ipw_bf']:+.2f}, rand={obs['rand']:+.2f} | pol-rand={o_ipw_rd:+.2f} (null={sum(n_ipw_rd)/200:+.2f}, p={p_ipw:.4f})")
            print(f"  AIPW : pol={obs['aipw_pol']:+.2f}, bf={obs['aipw_bf']:+.2f}, rand={obs['rand']:+.2f} | pol-rand={o_aipw_rd:+.2f} (null={sum(n_aipw_rd)/200:+.2f}, p={p_aipw:.4f}) | pol-bf={o_aipw_bf:+.2f} (null={sum(n_aipw_bf)/200:+.2f}, p={p_bf:.4f})")
            print(f"  IRT  : aipw_pol={obs_irt['aipw_pol']:+.4f}, aipw_bf={obs_irt['aipw_bf']:+.4f}, rand={obs_irt['rand']:+.4f} (pol-rand={obs_irt['aipw_pol']-obs_irt['rand']:+.4f})")
            print(f"  BF folds: {finfo}")


if __name__ == "__main__":
    main()
