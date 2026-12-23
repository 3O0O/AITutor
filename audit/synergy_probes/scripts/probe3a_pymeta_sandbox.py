#!/usr/bin/env python3
"""
Probe 3A (Candidate B CPU Verification): Sandboxed Execution Replay on PyMETA v2 (1,724 pairs).
Follows zzm's ROUND2_CRITIQUE.md Day-1 protocol strictly:
  - Whitelist byte-length parser for PHP-serialized testOutcome (no PHP eval/deserialization).
  - Isolated execution via bubblewrap (bwrap --unshare-net --ro-bind / / --tmpfs /tmp) + RLIMIT_AS + timeout.
  - Gate 1: Replay 100 deterministic hash-sampled real next-submissions; report exact match rate
            on (error_type, test_vector).
  - Gate 2 (if Gate 1 >= 85%): Execute all 1,724 real next-versions + top-8 deterministic syntax repairs
            (deduplicated by (questionId, normalized_ast)) in parallel across CPU cores, and compute
            exact Oracle - BestSingleRule headroom (overall, multi-AST 997 pool, multi-test slice,
            cluster bootstrap CIs by student and problem_group).
"""

import ast
import collections
import concurrent.futures
import csv
import difflib
import hashlib
import itertools
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import warnings
from pathlib import Path


csv.field_size_limit(10**7)

EXPECTED_SHAS = {
    "dev.csv": "767541f2f630b9f42bef9fd45934adf674fe6f4acee4c7b6fa21cc2a5018727e",
    "test.csv": "314fd14743cde7fbb029fa9585cce3da859e3d5da14963d7cfe985a543af5832",
    "train.csv": "66b217b6a6920decc91cdf7633945fdabf59e669cec3a35be45730fa8351c22d",
    "question_groups.csv": "24c1e36cd7052fe478726647b8d54d96a4d4bdfa4bd68026e07e4f03715d152e",
}


def parse_php_testresults(raw_str: str):
    """Safe whitelist byte-length parser extracting only test_result fields from PHP serialized string."""
    b = raw_str.encode("utf-8", errors="surrogateescape")
    marker = b'"qtype_coderunner_test_result":'
    pos = 0
    results = []

    def read_php_string(buf, idx):
        # expects s:<len>:"<bytes>";
        if not buf.startswith(b"s:", idx):
            return None, idx
        c1 = buf.find(b":", idx + 2)
        if c1 < 0:
            return None, idx
        length = int(buf[idx + 2:c1])
        # expect :"
        if buf[c1:c1 + 2] != b':"':
            return None, idx
        start = c1 + 2
        val = buf[start:start + length].decode("utf-8", errors="replace")
        end = start + length
        # skip ";
        if buf[end:end + 2] == b'";':
            end += 2
        return val, end

    def read_php_val(buf, idx):
        if buf.startswith(b"s:", idx):
            return read_php_string(buf, idx)
        if buf.startswith(b"b:", idx):
            semi = buf.find(b";", idx)
            return (buf[idx + 2:semi] == b"1"), semi + 1
        if buf.startswith(b"i:", idx):
            semi = buf.find(b";", idx)
            return int(buf[idx + 2:semi]), semi + 1
        if buf.startswith(b"d:", idx):
            semi = buf.find(b";", idx)
            return float(buf[idx + 2:semi]), semi + 1
        if buf.startswith(b"N;", idx):
            return None, idx + 2
        return None, idx

    while True:
        m = b.find(marker, pos)
        if m < 0:
            break
        brace = b.find(b"{", m + len(marker))
        if brace < 0:
            break
        # field count between marker and brace
        try:
            n_fields = int(b[m + len(marker):brace - 1])
        except Exception:
            pos = brace + 1
            continue
        cur = brace + 1
        obj = {}
        ok = True
        for _ in range(n_fields):
            k, cur2 = read_php_string(b, cur)
            if k is None:
                ok = False
                break
            v, cur3 = read_php_val(b, cur2)
            cur = cur3
            if k in ("id", "questionid", "testcode", "stdin", "expected", "iscorrect", "got"):
                obj[k] = v
        if ok and "iscorrect" in obj:
            results.append(obj)
        pos = cur + 1
    return results


def norm_src(v: str) -> str:
    return "\n".join(z.rstrip() for z in v.splitlines()).strip("\n")


def ast_sig(code: str):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(code)
        return ast.dump(tree, include_attributes=False)
    except Exception:
        return None


def repairs(x: str):
    """Exact copy of zzm's pymeta_probe.py deterministic syntax repair generator."""
    seen = set()
    def variants(x):
        yield unicodedata.normalize("NFKC", x)
        try:
            compile(x, "attempt", "exec")
        except SyntaxError as e:
            ln = (e.lineno or 1) - 1
            col = (e.offset or 1) - 1
        else:
            return
        t = x.splitlines()
        for i in [ln, ln - 1, ln + 1]:
            if i < 0 or i >= len(t):
                continue
            row = t[i]
            def ins(w):
                return "\n".join(t[:i] + [w] + t[i + 1:])
            for z in [":", ")", "]", "}", "'", '"']:
                yield ins(row.rstrip() + z)
            for n in [0, 4, 8, 12, 16]:
                yield ins(" " * n + row.lstrip())
            for j in sorted(range(max(0, col - 3), min(len(row) + 1, col + 4)), key=lambda j: abs(col - j)):
                for z in ["", ":", "=", ")", "(", ",", "*", " ", "[", "]", '"', "'"]:
                    yield ins(row[:j] + z + row[j + 1:])
                    if z:
                        yield ins(row[:j] + z + row[j:])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for v in variants(x):
            if v in seen or v == x:
                continue
            seen.add(v)
            try:
                compile(v, "attempt", "exec")
            except (SyntaxError, ValueError):
                continue
            yield v


def changes_dist(r, s):
    x = r["studentAnswer"].splitlines()
    y = s["studentAnswer"].splitlines()
    if len(x) != len(y):
        return False
    z = [(a, b) for a, b in zip(x, y) if a != b]
    if len(z) != 1:
        return False
    a, b = z[0]
    return sum(max(j - i, l - k) for m, i, j, k, l in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if m != "equal")


def norm_output(s: str) -> str:
    # Moodle CodeRunner compares stripped trailing whitespace per line and trailing newlines
    lines = [ln.rstrip() for ln in s.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return "\n".join(lines).rstrip("\n")


RUNNER_PY = r"""
import sys, resource, traceback, io, contextlib, json

# Memory limit: 512MB, CPU time: 2s
try:
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
except Exception:
    pass
try:
    resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
except Exception:
    pass

payload = json.loads(sys.stdin.read())
code = payload["code"]
stdin_str = payload["stdin"]
testcode = payload.get("testcode", "")

# Determine if testcode is real python test code or just a dummy index ("0", "1", "")
tc = testcode.strip()
run_code = code
if tc and not tc.isdigit():
    run_code = code + "\n" + tc

sys.stdin = io.StringIO(stdin_str)
out_buf = io.StringIO()
err_type = "No error"
try:
    ns = {"__name__": "__main__"}
    with contextlib.redirect_stdout(out_buf):
        exec(compile(run_code, "<student>", "exec"), ns)
except SystemExit:
    pass
except BaseException as e:
    err_type = type(e).__name__

print(json.dumps({"stdout": out_buf.getvalue(), "err_type": err_type}))
"""

USE_BWRAP = shutil.which("bwrap") is not None


def run_single_test(code: str, tc: dict, timeout_s: float = 2.5):
    payload = json.dumps({
        "code": code,
        "stdin": tc.get("stdin", ""),
        "testcode": tc.get("testcode", ""),
    })
    if USE_BWRAP:
        cmd = [
            "bwrap",
            "--unshare-net",
            "--unshare-pid",
            "--die-with-parent",
            "--ro-bind", "/", "/",
            "--tmpfs", "/tmp",
            "--dev", "/dev",
            "--proc", "/proc",
            sys.executable, "-I", "-B", "-c", RUNNER_PY,
        ]
    else:
        cmd = [sys.executable, "-I", "-B", "-c", RUNNER_PY]

    try:
        proc = subprocess.run(
            cmd,
            input=payload,
            text=True,
            capture_output=True,
            timeout=timeout_s,
            env={"PATH": "/usr/bin:/bin", "PYTHONIOENCODING": "utf-8"},
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            # check if memory/timeout or runtime error crashed python
            if "MemoryError" in proc.stderr:
                return False, "MemoryError"
            if proc.returncode == -9 or proc.returncode == 137:
                return False, "TimeoutOrKilled"
            return False, "RuntimeCrash"
        res = json.loads(proc.stdout.splitlines()[-1])
        et = res["err_type"]
        if et != "No error":
            return False, et
        got = norm_output(res["stdout"])
        exp = norm_output(tc.get("expected", ""))
        return (got == exp), ("No error" if got == exp else "LogicError")
    except subprocess.TimeoutExpired:
        return False, "TimeoutError"
    except Exception:
        return False, "SandboxError"


def eval_code_on_tests(args):
    key, code, tests = args
    bits = []
    err_types = []
    for tc in tests:
        ok, et = run_single_test(code, tc)
        bits.append("1" if ok else "0")
        if not ok:
            err_types.append(et)
    vec = "".join(bits)
    if not err_types:
        agg_err = "No error"
    else:
        # PyMETA all_errortype2: if any non-LogicError runtime exception occurs, use the first exception; else LogicError
        non_logic = [e for e in err_types if e != "LogicError"]
        agg_err = non_logic[0] if non_logic else "LogicError"
    return key, agg_err, vec


def main():
    t0 = time.time()
    data_dir = Path(sys.argv[1])
    out_dir = Path(sys.argv[2])
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 16
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Verify SHAs
    for fname, exp_sha in EXPECTED_SHAS.items():
        got_sha = hashlib.sha256((data_dir / fname).read_bytes()).hexdigest()
        assert got_sha == exp_sha, f"SHA mismatch for {fname}: {got_sha} != {exp_sha}"
    print(f"[SHA] All 4 PyMETA files verified. USE_BWRAP={USE_BWRAP}, workers={workers}", flush=True)

    # 2. Extract exact 1,724 pairs
    qgroup = {r["questionId"]: r["problem_group"] for r in csv.DictReader(open(data_dir / "question_groups.csv"))}
    events = [r for fn in ("train", "dev", "test") for r in csv.DictReader(open(data_dir / f"{fn}.csv"))]
    by_att = collections.defaultdict(list)
    for r in events:
        if r["questionId"] in {"215", "241", "519", "236", "2923"}:
            continue
        r["m"] = "".join(re.findall(r'"iscorrect";b:([01]);', r["testOutcome"]))
        r["g"] = qgroup[r["questionId"]]
        by_att[r["attemptId"]].append(r)

    pairs = []
    for att_id, lst in by_att.items():
        lst.sort(key=lambda r: int(r["attemptstepid"]))
        for r, s in zip(lst, lst[1:]):
            if r["status"] == "4" or s["status"] == "4" or r["studentAnswer"] == s["studentAnswer"] or r["all_errortype2"] == "No error":
                continue
            if r["status"] == "2" and s["status"] == "1" and 0 < changes_dist(r, s) <= 3:
                tcs = parse_php_testresults(s["testOutcome"])
                pairs.append((r, s, tcs))

    print(f"[PAIRS] Extracted {len(pairs)} pairs (expected 1724)", flush=True)
    # Deterministic sort by zzm's Gate 1 hash key
    def gate1_key(item):
        r, s, _ = item
        return hashlib.sha256(f"20261217|{r['userId']}|{r['g']}|{r['attemptstepid']}".encode()).hexdigest()

    pairs.sort(key=gate1_key)

    # Check parse integrity
    parse_ok = sum(1 for _, s, tcs in pairs if len(tcs) == len(s["m"]) and "".join("1" if t["iscorrect"] else "0" for t in tcs) == s["m"])
    print(f"[PARSE] Exact PHP testOutcome parse match: {parse_ok}/{len(pairs)}", flush=True)

    # 3. Gate 1: Replay 100 real next-submissions
    gate1_jobs = []
    for idx, (r, s, tcs) in enumerate(pairs[:100]):
        gate1_jobs.append((idx, s["studentAnswer"], tcs))

    g1_exact = 0
    g1_vec = 0
    g1_mismatches = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
        for idx, pred_err, pred_vec in ex.map(eval_code_on_tests, gate1_jobs):
            r, s, _ = pairs[idx]
            gt_err, gt_vec = s["all_errortype2"], s["m"]
            if pred_vec == gt_vec:
                g1_vec += 1
            if pred_vec == gt_vec and pred_err == gt_err:
                g1_exact += 1
            else:
                if len(g1_mismatches) < 15:
                    g1_mismatches.append({
                        "qid": r["questionId"], "step": s["attemptstepid"],
                        "gt": (gt_err, gt_vec), "pred": (pred_err, pred_vec)
                    })

    print(f"[GATE 1 (N=100)] Exact (err+vec)={g1_exact}/100 | Vec-only={g1_vec}/100 | Elapsed={time.time()-t0:.1f}s", flush=True)
    if g1_mismatches:
        print("[GATE 1 SAMPLE MISMATCHES]", json.dumps(g1_mismatches[:8], ensure_ascii=False), flush=True)

    report = {
        "n_pairs": len(pairs),
        "parse_ok": parse_ok,
        "use_bwrap": USE_BWRAP,
        "gate1_100": {
            "exact_match": g1_exact,
            "vec_match": g1_vec,
            "sample_mismatches": g1_mismatches,
        },
    }

    if g1_exact < 85:
        print("[STOP] Gate 1 exact replay < 85/100; stopping before full 1,724 expansion.", flush=True)
        (out_dir / "summary_pymeta_sandbox.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
        return

    # 4. Gate 2: Expand to all 1,724 pairs (real next + top-8 deterministic repairs), deduplicated by (qid, test_sig, ast_sig)
    print("[GATE 2] Building deduplicated execution cache for all 1,724 pairs x (real + top-8)...", flush=True)
    unique_jobs = {}  # job_key -> (code, tcs)
    pair_info = []
    for idx, (r, s, tcs) in enumerate(pairs):
        qid = r["questionId"]
        t_sig = hashlib.sha256(json.dumps([(t.get("id"), t.get("stdin"), t.get("expected"), t.get("testcode")) for t in tcs], sort_keys=True).encode()).hexdigest()[:12]
        real_code = s["studentAnswer"]
        real_ast = ast_sig(real_code) or f"RAW:{hashlib.sha256(real_code.encode()).hexdigest()[:12]}"
        real_key = (qid, t_sig, real_ast)
        unique_jobs.setdefault(real_key, (real_code, tcs))

        cands = [norm_src(v) for v in itertools.islice(repairs(norm_src(r["studentAnswer"])), 8)]
        cand_keys = []
        cand_asts = set()
        for c in cands:
            ca = ast_sig(c) or f"RAW:{hashlib.sha256(c.encode()).hexdigest()[:12]}"
            cand_asts.add(ca)
            ck = (qid, t_sig, ca)
            unique_jobs.setdefault(ck, (c, tcs))
            cand_keys.append(ck)

        # Compute simple rule indices (first, min_edit, max_orig_tokens)
        orig_src = norm_src(r["studentAnswer"])
        def edit_d(c):
            return sum(max(j - i, l - k) for m, i, j, k, l in difflib.SequenceMatcher(None, orig_src, c, autojunk=False).get_opcodes() if m != "equal")
        def orig_tok_overlap(c):
            return difflib.SequenceMatcher(None, orig_src.split(), c.split(), autojunk=False).ratio()

        idx_min_edit = min(range(len(cands)), key=lambda i: (edit_d(cands[i]), i)) if cands else -1
        idx_max_tok = max(range(len(cands)), key=lambda i: (orig_tok_overlap(cands[i]), -i)) if cands else -1

        pair_info.append({
            "idx": idx,
            "userId": r["userId"],
            "group": r["g"],
            "qid": qid,
            "gt_err": s["all_errortype2"],
            "gt_vec": s["m"],
            "n_tests": len(s["m"]),
            "real_key": real_key,
            "cand_keys": cand_keys,
            "n_distinct_ast": len(cand_asts),
            "idx_min_edit": idx_min_edit,
            "idx_max_tok": idx_max_tok,
        })

    print(f"[GATE 2] Total unique (qid, tests, AST) executions: {len(unique_jobs)}", flush=True)
    job_list = [(k, v[0], v[1]) for k, v in unique_jobs.items()]
    cache_out = {}
    done = 0
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
        for k, err, vec in ex.map(eval_code_on_tests, job_list, chunksize=8):
            cache_out[k] = (err, vec)
            done += 1
            if done % 1000 == 0 or done == len(job_list):
                print(f"[GATE 2] Executed {done}/{len(job_list)} ({time.time()-t0:.1f}s)", flush=True)

    # 5. Compute exact zzm metrics: Replay fidelity, Oracle U, 4 Single Rules, Pessimistic/Optimistic bounds, Cluster CIs
    full_replay_exact = 0
    full_replay_vec = 0
    rows_eval = []
    for info in pair_info:
        r_err, r_vec = cache_out[info["real_key"]]
        gt = (info["gt_err"], info["gt_vec"])
        replay_ok = ((r_err, r_vec) == gt)
        if replay_ok:
            full_replay_exact += 1
        if r_vec == info["gt_vec"]:
            full_replay_vec += 1

        c_outs = [cache_out[ck] for ck in info["cand_keys"]]
        if not c_outs:
            hit_oracle = 0
            hit_first = hit_min_edit = hit_max_tok = hit_mode = 0
            fp_first = fp_mode = 0
        else:
            hit_oracle = int(any(o == gt for o in c_outs))
            hit_first = int(c_outs[0] == gt)
            hit_min_edit = int(c_outs[info["idx_min_edit"]] == gt)
            hit_max_tok = int(c_outs[info["idx_max_tok"]] == gt)
            # Majority vote over outcomes (tie -> earliest occurrence)
            cnt = collections.Counter(c_outs)
            best_c = max(cnt.values())
            mode_out = next(o for o in c_outs if cnt[o] == best_c)
            hit_mode = int(mode_out == gt)
            # False alarm on truly all-passing next versions
            is_all_pass = (info["gt_err"] == "No error")
            fp_first = int(is_all_pass and c_outs[0][0] != "No error")
            fp_mode = int(is_all_pass and mode_out[0] != "No error")

        rows_eval.append({
            "userId": info["userId"],
            "group": info["group"],
            "n_tests": info["n_tests"],
            "n_distinct_ast": info["n_distinct_ast"],
            "n_cands": len(c_outs),
            "replay_ok": int(replay_ok),
            "is_all_pass": int(info["gt_err"] == "No error"),
            "oracle": hit_oracle,
            "first": hit_first,
            "min_edit": hit_min_edit,
            "max_tok": hit_max_tok,
            "mode": hit_mode,
            "fp_first": fp_first,
            "fp_mode": fp_mode,
        })

    def summarize_slice(sub, name):
        n = len(sub)
        if n == 0:
            return {"n": 0}
        U = sum(x["oracle"] for x in sub)
        rules = {r: sum(x[r] for x in sub) for r in ("first", "min_edit", "max_tok", "mode")}
        best_r = max(rules, key=lambda k: rules[k])
        S = rules[best_r]
        # Pessimistic bound: zero out oracle-best gains on replay-uncertain rows
        pess_diffs = {}
        for r in ("first", "min_edit", "max_tok", "mode"):
            pess_diffs[r] = sum((x["oracle"] - x[r]) if x["replay_ok"] else 0 for x in sub)
        pess_min_gain = min(pess_diffs.values())

        # Cluster bootstrap (5000 draws) by userId and by group (pure stdlib)
        def cluster_ci(cluster_key):
            rng = random.Random(20261218)
            by_c = collections.defaultdict(list)
            for x in sub:
                by_c[x[cluster_key]].append(x)
            keys = list(by_c.keys())
            m = len(keys)
            # Pre-aggregate per cluster: (n_c, U_c, first_c, min_edit_c, max_tok_c, mode_c)
            arr = []
            for ck in keys:
                lst = by_c[ck]
                arr.append((
                    len(lst),
                    sum(x["oracle"] for x in lst),
                    sum(x["first"] for x in lst),
                    sum(x["min_edit"] for x in lst),
                    sum(x["max_tok"] for x in lst),
                    sum(x["mode"] for x in lst),
                ))
            gains = []
            for _ in range(5000):
                sn = su = s1 = s2 = s3 = s4 = 0
                for _ in range(m):
                    c = arr[rng.randrange(m)]
                    sn += c[0]; su += c[1]; s1 += c[2]; s2 += c[3]; s3 += c[4]; s4 += c[5]
                best_s = max(s1, s2, s3, s4)
                gains.append(100.0 * (su - best_s) / sn)
            gains.sort()
            return [round(gains[125], 2), round(gains[4875], 2)]

        # Groups with >=1 first-miss rescuable
        rescuable_groups = len({x["group"] for x in sub if x["oracle"] == 1 and x["first"] == 0})
        n_pass = sum(x["is_all_pass"] for x in sub)
        return {
            "slice": name,
            "n": n,
            "replay_exact_rate": round(100.0 * sum(x["replay_ok"] for x in sub) / n, 2),
            "oracle_U": U,
            "oracle_rate": round(100.0 * U / n, 2),
            "rules_hits": rules,
            "best_single_rule": best_r,
            "best_single_S": S,
            "best_single_rate": round(100.0 * S / n, 2),
            "headroom_U_minus_S": U - S,
            "headroom_pp": round(100.0 * (U - S) / n, 2),
            "pessimistic_min_gain_n": pess_min_gain,
            "pessimistic_min_gain_pp": round(100.0 * pess_min_gain / n, 2),
            "ci95_by_user_pp": cluster_ci("userId"),
            "ci95_by_group_pp": cluster_ci("group"),
            "rescuable_groups_vs_first": rescuable_groups,
            "all_pass_fp_first_rate": round(100.0 * sum(x["fp_first"] for x in sub) / n_pass, 2) if n_pass else None,
            "all_pass_fp_mode_rate": round(100.0 * sum(x["fp_mode"] for x in sub) / n_pass, 2) if n_pass else None,
        }

    report["gate2_full"] = {
        "full_replay_exact": full_replay_exact,
        "full_replay_vec": full_replay_vec,
        "full_replay_exact_rate": round(100.0 * full_replay_exact / len(pairs), 2),
        "unique_executions": len(unique_jobs),
        "elapsed_sec": round(time.time() - t0, 1),
        "slices": {
            "all_1724": summarize_slice(rows_eval, "all_1724"),
            "multi_ast_997": summarize_slice([x for x in rows_eval if x["n_distinct_ast"] >= 2], "multi_ast_997"),
            "single_ast": summarize_slice([x for x in rows_eval if x["n_distinct_ast"] == 1], "single_ast"),
            "multi_test": summarize_slice([x for x in rows_eval if x["n_tests"] >= 2], "multi_test"),
            "single_test": summarize_slice([x for x in rows_eval if x["n_tests"] == 1], "single_test"),
        },
    }

    out_path = out_dir / "summary_pymeta_sandbox.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE] Saved to {out_path}", flush=True)
    print(json.dumps(report["gate2_full"]["slices"], indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
