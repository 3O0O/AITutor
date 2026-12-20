#!/usr/bin/env python3
"""
Direction 2 CPU Audit (0 GPU): Heterogeneous Treatment Effects & Contextual Tutor Routing
across the 13 Randomized AI Tutor Configurations in StudentBench (2,139 real human sessions).

Pure Python stdlib (zero numpy/scipy dependency) so it runs in seconds on any CPU node.
Checks:
  1. Per-arm ANCOVA-adjusted post-test gain across all 13 AI arms (Quant & Verbal separately).
  2. Omnibus heterogeneity permutation F-test across arms (are the 13 AI arms truly different?).
  3. Aptitude-Treatment Interaction (ATI): Pretest score terciles x {Model Family, Reasoning Effort}.
  4. Strict 5-fold cross-validated IPW / AIPW offline policy evaluation:
     - Random AI arm
     - Best Single Fixed AI arm (selected strictly on train folds!)
     - Pretest-tercile contextual router (over 13 arms, over 3 model families, over effort levels)
     - Domain-profile Ridge router (pretest + domain error rates + log time)
     With 2,000 paired bootstrap draws for 95% CIs vs Best Single Fixed AI.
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

REV = "304c8d63c726e72b60510bba3a44454fc0726721"


def solve_linear(A, b):
    """Gaussian elimination with partial pivoting for small p x p systems."""
    n = len(b)
    M = [list(map(float, A[i])) + [float(b[i])] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        M[col], M[piv] = M[piv], M[col]
        diag = M[col][col]
        if abs(diag) < 1e-12:
            diag = 1e-12
        for j in range(col, n + 1):
            M[col][j] /= diag
        for r in range(n):
            if r != col:
                f = M[r][col]
                for j in range(col, n + 1):
                    M[r][j] -= f * M[col][j]
    return [M[i][n] for i in range(n)]


def ridge_fit(X, y, lam=1.0):
    p = len(X[0])
    XtX = [[0.0] * p for _ in range(p)]
    Xty = [0.0] * p
    for row, yi in zip(X, y):
        for j in range(p):
            rj = row[j]
            Xty[j] += rj * yi
            for k in range(p):
                XtX[j][k] += rj * row[k]
    for j in range(1, p):  # do not penalize intercept
        XtX[j][j] += lam
    return solve_linear(XtX, Xty)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def parse_arm_meta(arm_name: str):
    # e.g., ai_arm_gemini-3.1-pro-high, ai_arm_gpt-5.5-pro-med, ai_arm_opus-5-low
    s = arm_name.replace("ai_arm_", "")
    if "gpt" in s:
        fam = "gpt"
    elif "opus" in s or "claude" in s:
        fam = "opus"
    elif "gemini" in s:
        fam = "gemini"
    else:
        fam = "other"
    if s.endswith("-high"):
        eff = "high"
    elif s.endswith("-med") or s.endswith("-medium"):
        eff = "med"
    elif s.endswith("-low"):
        eff = "low"
    else:
        eff = "other"
    return fam, eff


def read_section(repo: str, section: str):
    bank_txt = sp.check_output(["git", "-C", repo, "show", f"{REV}:question_bank_{section}.csv"]).decode()
    bank = {r["question_id"]: r for r in csv.DictReader(io.StringIO(bank_txt))}
    skills = sorted({r["skill"] for r in bank.values()})

    p = sp.Popen(["git", "-C", repo, "archive", REV, f"1_main_leaderboard_data/gre_{section}"], stdout=sp.PIPE)
    d = collections.defaultdict(dict)
    with tarfile.open(fileobj=p.stdout, mode="r|") as a:
        for f in a:
            if not f.isfile() or "/student_data/" not in f.name:
                continue
            parts = f.name.split("/")
            arm_dir = parts[2]
            if not arm_dir.startswith("ai_arm_"):
                continue
            key = "/".join(parts[1:4])
            name = parts[-1]
            if name not in ("pretest_responses.csv", "posttest_responses.csv", "student.json"):
                continue
            raw = a.extractfile(f).read().decode()
            d[key]["arm"] = arm_dir
            if name == "student.json":
                js = json.loads(raw)
                d[key]["form"] = js.get("assessment_form_order", "")
                d[key]["student_id"] = js.get("student_id") or js.get("participant_id") or key
            else:
                rows = list(csv.DictReader(io.StringIO(raw)))
                rows.sort(key=lambda r: int(bank[r["question_id"]]["pair"]))
                d[key][name[:3]] = rows
    assert p.wait() == 0

    sessions = []
    for key in sorted(d):
        v = d[key]
        if "pre" not in v or "pos" not in v or len(v["pre"]) != 27 or len(v["pos"]) != 27:
            continue
        pre_vec = [int(r["is_correct"]) for r in v["pre"]]
        pos_vec = [int(r["is_correct"]) for r in v["pos"]]
        pre_mean = sum(pre_vec) / 27.0
        pos_mean = sum(pos_vec) / 27.0
        # Domain error rates on pretest
        dom_err = []
        for sk in skills:
            sk_items = [int(r["is_correct"]) for r in v["pre"] if bank[r["question_id"]]["skill"] == sk]
            dom_err.append(1.0 - (sum(sk_items) / len(sk_items)) if sk_items else 0.5)
        # Pretest timing features if available
        times = []
        for r in v["pre"]:
            for tk in ("time_spent_seconds", "time_spent", "response_time_seconds", "duration"):
                if tk in r and r[tk]:
                    try:
                        times.append(math.log1p(max(0.0, float(r[tk]))))
                        break
                    except Exception:
                        pass
        t_mean = sum(times) / len(times) if times else 0.0
        fam, eff = parse_arm_meta(v["arm"])
        form_bin = 1.0 if "P" in str(v.get("form", ""))[:2] else 0.0
        sessions.append({
            "key": key,
            "arm": v["arm"],
            "fam": fam,
            "eff": eff,
            "form": form_bin,
            "pre": pre_mean,
            "pos": pos_mean,
            "gain": pos_mean - pre_mean,
            "dom_err": dom_err,
            "log_time": t_mean,
        })
    return skills, sessions


def eval_section(repo: str, section: str):
    skills, sess = read_section(repo, section)
    n = len(sess)
    # 1. Residualize post-test on (1, pre, pre^2, form) -> Y_adj (ANCOVA residualized outcome, pp)
    X_base = [[1.0, s["pre"] - 0.5, (s["pre"] - 0.5) ** 2, s["form"]] for s in sess]
    Y_raw = [100.0 * s["pos"] for s in sess]
    beta0 = ridge_fit(X_base, Y_raw, lam=1e-6)
    for s, xb, y in zip(sess, X_base, Y_raw):
        s["y_resid"] = y - dot(xb, beta0)

    # 2. Per-arm stats and omnibus permutation F-test across 13 arms
    by_arm = collections.defaultdict(list)
    for s in sess:
        by_arm[s["arm"]].append(s)
    arm_table = []
    for arm in sorted(by_arm):
        lst = by_arm[arm]
        arm_table.append({
            "arm": arm,
            "n": len(lst),
            "pre_pct": round(100.0 * sum(x["pre"] for x in lst) / len(lst), 2),
            "post_pct": round(100.0 * sum(x["pos"] for x in lst) / len(lst), 2),
            "gain_pp": round(100.0 * sum(x["gain"] for x in lst) / len(lst), 2),
            "ancova_resid_pp": round(sum(x["y_resid"] for x in lst) / len(lst), 2),
        })
    arm_table.sort(key=lambda x: -x["ancova_resid_pp"])

    def anova_f(rows, grp_key):
        groups = collections.defaultdict(list)
        for r in rows:
            groups[r[grp_key]].append(r["y_resid"])
        grand = sum(r["y_resid"] for r in rows) / len(rows)
        ssb = sum(len(v) * ((sum(v) / len(v)) - grand) ** 2 for v in groups.values())
        ssw = sum((x - (sum(v) / len(v))) ** 2 for v in groups.values() for x in v)
        k = len(groups)
        return (ssb / (k - 1)) / max(ssw / (len(rows) - k), 1e-12)

    def perm_p(rows, grp_key, n_perm=2000):
        obs_f = anova_f(rows, grp_key)
        rng = random.Random(20261219)
        labels = [r[grp_key] for r in rows]
        ge = 0
        for _ in range(n_perm):
            rng.shuffle(labels)
            perm_rows = [{"y_resid": r["y_resid"], grp_key: lb} for r, lb in zip(rows, labels)]
            if anova_f(perm_rows, grp_key) >= obs_f:
                ge += 1
        return round(obs_f, 3), round((ge + 1) / (n_perm + 1), 4)

    f_arm, p_arm = perm_p(sess, "arm")
    f_fam, p_fam = perm_p(sess, "fam")
    f_eff, p_eff = perm_p(sess, "eff")

    # 3. Aptitude-Treatment Interaction (Pretest terciles x Family & Effort)
    pre_sorted = sorted(s["pre"] for s in sess)
    t1, t2 = pre_sorted[n // 3], pre_sorted[(2 * n) // 3]
    for s in sess:
        s["tercile"] = 0 if s["pre"] <= t1 else (1 if s["pre"] <= t2 else 2)

    ati = {}
    for gkey in ("fam", "eff"):
        mat = {}
        for gval in sorted({s[gkey] for s in sess}):
            row = {}
            for tc in (0, 1, 2):
                sub = [s["y_resid"] for s in sess if s[gkey] == gval and s["tercile"] == tc]
                row[f"T{tc}"] = f"{sum(sub)/len(sub):+.2f} (n={len(sub)})" if sub else "NA"
            mat[gval] = row
        ati[gkey] = mat

    # 4. Strict 5-fold Cross-Validated Contextual Routing (IPW + AIPW on residualized outcome!)
    # Assign deterministic 5 folds by hash(key)
    for s in sess:
        s["fold"] = int(hashlib.sha256(f"fold|{s['key']}".encode()).hexdigest()[:8], 16) % 5

    def cv_route_eval(action_key: str, mode: str):
        # For each fold, fit routing policy & nuisance model on train, evaluate on held-out fold via AIPW
        actions = sorted({s[action_key] for s in sess})
        # Propensity estimated from training fold empirical frequencies
        dr_pol = []
        dr_best_fixed = []
        dr_rand = []
        for f in range(5):
            tr = [s for s in sess if s["fold"] != f]
            te = [s for s in sess if s["fold"] == f]
            counts = collections.Counter(s[action_key] for s in tr)
            prop = {a: counts[a] / len(tr) for a in actions}
            # Best single fixed action strictly on train fold
            mean_tr = {a: sum(s["y_resid"] for s in tr if s[action_key] == a) / max(1, counts[a]) for a in actions}
            best_fixed = max(actions, key=lambda a: mean_tr[a])

            # Fit per-action outcome predictor mu_hat(x, a) on train fold
            def feat(s):
                if mode == "tercile":
                    return [1.0, float(s["tercile"] == 1), float(s["tercile"] == 2)]
                elif mode == "domain_ridge":
                    return [1.0, s["pre"] - 0.5, (s["pre"] - 0.5) ** 2, s["log_time"]] + s["dom_err"]
                else:
                    raise ValueError(mode)

            betas = {}
            for a in actions:
                sub = [s for s in tr if s[action_key] == a]
                if len(sub) < 10:
                    betas[a] = [mean_tr[a]] + [0.0] * (len(feat(tr[0])) - 1)
                else:
                    lam = 5.0 if mode == "tercile" else 20.0
                    betas[a] = ridge_fit([feat(s) for s in sub], [s["y_resid"] for s in sub], lam=lam)

            # Evaluate AIPW on held-out test fold
            for s in te:
                x = feat(s)
                preds = {a: dot(x, betas[a]) for a in actions}
                pi_a = max(actions, key=lambda a: preds[a])
                obs_a = s[action_key]
                y = s["y_resid"]
                # AIPW score for a deterministic policy choosing target_a:
                # mu_hat(x, target_a) + I(obs_a == target_a) / prop[target_a] * (y - mu_hat(x, target_a))
                def aipw(target_a):
                    mu = preds[target_a]
                    if obs_a == target_a:
                        return mu + (y - mu) / max(prop[target_a], 1e-6)
                    return mu

                dr_pol.append(aipw(pi_a))
                dr_best_fixed.append(aipw(best_fixed))
                dr_rand.append(y)

        # Paired bootstrap 95% CI (2,000 draws) for (Policy - BestFixed) and (Policy - Random)
        rng = random.Random(20261219)
        m = len(dr_pol)
        diff_bf = [a - b for a, b in zip(dr_pol, dr_best_fixed)]
        diff_rd = [a - b for a, b in zip(dr_pol, dr_rand)]

        def boot_ci(arr):
            pt = sum(arr) / m
            bs = []
            for _ in range(2000):
                s_val = sum(arr[rng.randrange(m)] for _ in range(m)) / m
                bs.append(s_val)
            bs.sort()
            return round(pt, 2), [round(bs[50], 2), round(bs[1950], 2)]

        pt_bf, ci_bf = boot_ci(diff_bf)
        pt_rd, ci_rd = boot_ci(diff_rd)
        return {
            "action_space": action_key,
            "router": mode,
            "policy_aipw_pp": round(sum(dr_pol) / m, 2),
            "best_fixed_aipw_pp": round(sum(dr_best_fixed) / m, 2),
            "vs_best_fixed_pp": pt_bf,
            "vs_best_fixed_ci95": ci_bf,
            "vs_random_pp": pt_rd,
            "vs_random_ci95": ci_rd,
        }

    routing = [
        cv_route_eval("arm", "tercile"),
        cv_route_eval("arm", "domain_ridge"),
        cv_route_eval("fam", "tercile"),
        cv_route_eval("fam", "domain_ridge"),
        cv_route_eval("eff", "tercile"),
        cv_route_eval("eff", "domain_ridge"),
    ]

    return {
        "section": section,
        "n_ai_sessions": n,
        "n_arms": len(by_arm),
        "omnibus_F_perm_p": {
            "13_arms": {"F": f_arm, "p": p_arm},
            "model_family": {"F": f_fam, "p": p_fam},
            "reasoning_effort": {"F": f_eff, "p": p_eff},
        },
        "top3_and_bottom3_arms": arm_table[:3] + arm_table[-3:],
        "ati_tercile_tables": ati,
        "cv5_aipw_routing": routing,
    }


def main():
    repo = sys.argv[1]
    out_path = Path(sys.argv[2])
    res = {sec: eval_section(repo, sec) for sec in ("quant", "verbal")}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
