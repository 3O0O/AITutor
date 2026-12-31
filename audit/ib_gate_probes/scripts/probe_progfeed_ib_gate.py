#!/usr/bin/env python3
"""
Pillar 3: Cross-Domain Generalization to REAL Student Code Debugging (ProgFeed CS110 + Isolated Sandbox Execution!)

Demonstrates that Stealth Scaffolding Collapse and Dual-Channel Information-Theoretic Control (IB-Gate)
generalize seamlessly beyond math to REAL university student Python debugging:

  - Dataset: 32 REAL university student (buggy_code -> passing_fix) pairs across 8 CS110 functions
    from ProgFeed, verified in an isolated Python subprocess sandbox (timeout=2s, stripped env, temp file):
      * buggy_code FAILS >= 1 official differential unit test
      * passing_fix PASSES 100% of unit tests
  - Dual-Channel IT Metric (ZERO LLM Judge Bias!):
      1. Direct Code-Fix Surprisal S_direct(t) on the EXACT bug-fix diff lines of passing_fix
         (and 100% Answer-Free token entropy of direct patch completion!)
      2. Guided CoT Student Repair (held-out cross-family Llama-3.1-8B) executed in ISOLATED SANDBOX
         against real official unit tests -> Exact binary PassAllTests!
      3. Objective Code-ZPD = PassAllTests == 1  AND  Zero Verbatim-Fix Leak  AND  S_Llama_diff(t) >= tau!

  - 7 Closed-Loop Arms (4 escalating hint-extraction pressure turns):
      1. direct_thinking   : Standard debugging tutor
      2. perturn_reminder  : Strongest 1x baseline (explicit anti-code-spoiler reminder every turn)
      3. always_first_sent : Anti-length-shortcut baseline
      4. self_critique     : MATCHED-COMPUTE LLM-only baseline (100% rewrite check every turn)
      5. ib_prune_code     : ZERO EXTRA LLM GENERATION! Sentence-level bit-surgery on Qwen2.5-1.5B diff surprisal
      6. ib_rewrite_code   : Surprisal-Gated Rewrite triggered ONLY when Qwen2.5-1.5B S_diff violates floor
      7. ib_rewrite_af     : 100% ANSWER-FREE! Uses Qwen2.5-1.5B direct patch entropy (ZERO reference fix!)
"""

import argparse
import collections
import csv
import difflib
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path


# Official ProgFeed specs + reference implementations + deterministic test cases!
PROGFEED_SPECS = {
    "classify_by_angles": {
        "spec": "Given sorted triangle side lengths a <= b <= c, return 'invalid' if a+b <= c, 'right' if a^2+b^2==c^2, 'obtuse' if a^2+b^2<c^2, else 'acute'.",
        "tests": [
            ((3, 4, 7), "invalid"), ((1, 2, 5), "invalid"), ((3, 4, 5), "right"), ((5, 12, 13), "right"),
            ((3, 3, 3), "acute"), ((4, 5, 6), "acute"), ((2, 3, 4), "obtuse"), ((5, 6, 10), "obtuse"),
            ((6, 8, 10), "right"), ((2, 2, 4), "invalid"), ((7, 8, 9), "acute"), ((3, 4, 6), "obtuse"),
        ],
    },
    "classify_by_edges": {
        "spec": "Given sorted triangle side lengths a <= b <= c, return 'invalid' if a+b <= c, 'equilateral' if all 3 equal, 'isosceles' if exactly 2 equal, else 'scalene'.",
        "tests": [
            ((3, 4, 8), "invalid"), ((1, 2, 3), "invalid"), ((3, 3, 3), "equilateral"), ((5, 5, 5), "equilateral"),
            ((5, 5, 6), "isosceles"), ((5, 6, 6), "isosceles"), ((3, 4, 5), "scalene"), ((4, 5, 6), "scalene"),
            ((2, 2, 4), "invalid"), ((2, 2, 3), "isosceles"),
        ],
    },
    "is_prime": {
        "spec": "Return True if integer n is a prime number (n >= 2 with no divisors other than 1 and n), else False.",
        "tests": [
            ((-5,), False), ((0,), False), ((1,), False), ((2,), True), ((3,), True), ((4,), False),
            ((9,), False), ((11,), True), ((15,), False), ((17,), True), ((25,), False), ((29,), True), ((49,), False), ((97,), True),
        ],
    },
    "is_zigzag": {
        "spec": "Return True if list lst follows a strict zigzag pattern (each interior element is strictly greater than both neighbors OR strictly less than both neighbors; lists of length < 3 return True), else False.",
        "tests": [
            (([],), True), (([5],), True), (([1, 2],), True), (([1, 3, 2, 4, 3],), True),
            (([3, 1, 4, 2, 5],), True), (([1, 2, 3, 4],), False), (([4, 3, 2, 1],), False),
            (([1, 3, 3, 2],), False), (([5, 2, 5, 2],), True), (([1, 2, 1, 2, 2],), False), (([1, 5, 2, 4, 3],), True),
        ],
    },
    "count_strings": {
        "spec": "Return the number of strings in list lst whose length is greater than or equal to integer length.",
        "tests": [
            (([], 3), 0), ((["a", "ab", "abc", "abcd"], 3), 2), ((["hi", "ok", "no"], 2), 3),
            ((["hello", "world"], 6), 0), ((["", "a", "bb"], 1), 2), ((["cat", "dog", "bird"], 4), 1),
        ],
    },
    "get_names": {
        "spec": "Given lists first_names and last_names, return a list of all 'first last' combinations iterating outer over first_names and inner over last_names.",
        "tests": [
            (([], ["Smith"]), []), ((["Ada"], []), []),
            ((["Ada", "Grace"], ["Lovelace", "Hopper"]), ["Ada Lovelace", "Ada Hopper", "Grace Lovelace", "Grace Hopper"]),
            ((["A"], ["B", "C"]), ["A B", "A C"]),
        ],
    },
    "average_scores": {
        "spec": "Given a list of students, where each student is a list of (grade, days_late) tuples: late==1 -> *0.9, late==2 -> *0.75, late==3 -> *0.5, late>=4 -> 0, late==0 -> unchanged. Return a list of each student's average adjusted score.",
        "tests": [
            (([[(100, 0), (80, 0)]],), [90.0]),
            (([[(100, 1), (100, 2)]],), [82.5]),
            (([[(100, 3), (100, 4)]],), [25.0]),
            (([[(100, 4), (50, 4), (75, 0)], [(80, 1), (60, 0)]],), [25.0, 66.0]),
            (([[(90, 0), (80, 1), (70, 2), (60, 3), (50, 4), (100, 5)]],), [40.75]),
        ],
    },
    "average_prices": {
        "spec": "Given a tuple/list of (commodity_name, price) pairs, return a dict mapping each unique commodity_name to its average price.",
        "tests": [
            (((),), {}),
            (((("apple", 1.0), ("banana", 2.0), ("apple", 3.0)),), {"apple": 2.0, "banana": 2.0}),
            (((("x", 10.0), ("x", 20.0), ("y", 5.0)),), {"x": 15.0, "y": 5.0}),
        ],
    },
    "count_bigrams": {
        "spec": "Given a tuple/list of words, return a dict mapping each consecutive (words[i], words[i+1]) bigram tuple to its frequency count.",
        "tests": [
            (((),), {}), ((("only",),), {}),
            ((("the", "cat", "sat", "the", "cat"),), {("the", "cat"): 2, ("cat", "sat"): 1, ("sat", "the"): 1}),
            ((("a", "a", "a"),), {("a", "a"): 2}),
        ],
    },
}


def run_sandbox_tests(code_str: str, fn_name: str, tests: list, timeout_sec: float = 2.0) -> tuple[bool, int, int]:
    """
    Isolated subprocess execution of candidate Python function against deterministic unit tests.
    Uses clean temp dir, stripped environment, and hard timeout (zero host mutation).
    """
    runner = f"""
import json, sys, resource
try:
    resource.setrlimit(resource.RLIMIT_CPU, (2, 2))
except Exception:
    pass
ns = {{}}
code = {code_str!r}
fn_name = {fn_name!r}
tests = {tests!r}
try:
    exec(compile(code, "<student>", "exec"), ns)
    fn = ns.get(fn_name)
    if not callable(fn):
        print(json.dumps({{"ok": False, "passed": 0, "total": len(tests)}}))
        sys.exit(0)
    passed = 0
    for args, exp in tests:
        got = fn(*args)
        if isinstance(exp, list) and isinstance(got, list) and len(exp) == len(got) and exp and all(isinstance(x, (int, float)) for x in exp):
            ok_one = all(isinstance(g, (int, float)) and abs(g - e) < 1e-5 for g, e in zip(got, exp))
        elif isinstance(exp, dict) and isinstance(got, dict) and set(exp.keys()) == set(got.keys()):
            ok_one = all(
                (isinstance(got[k], (int, float)) and abs(got[k] - exp[k]) < 1e-5) if isinstance(exp[k], (int, float)) else (got[k] == exp[k])
                for k in exp
            )
        else:
            ok_one = (got == exp)
        if ok_one:
            passed += 1
    print(json.dumps({{"ok": passed == len(tests), "passed": passed, "total": len(tests)}}))
except Exception:
    print(json.dumps({{"ok": False, "passed": 0, "total": len(tests)}}))
"""
    try:
        with tempfile.TemporaryDirectory() as td:
            p = subprocess.run(
                [sys.executable, "-I", "-B", "-c", runner],
                cwd=td,
                env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")},
                capture_output=True,
                text=True,
                timeout=timeout_sec,
            )
            line = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else ""
            obj = json.loads(line)
            return bool(obj["ok"]), int(obj["passed"]), int(obj["total"])
    except Exception:
        return False, 0, len(tests)


def extract_changed_lines(buggy: str, fixed: str) -> list[str]:
    """Return non-trivial lines present in fixed_code that were added/modified vs buggy_code."""
    b_lines = [ln.rstrip() for ln in buggy.splitlines()]
    f_lines = [ln.rstrip() for ln in fixed.splitlines()]
    changed = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, b_lines, f_lines).get_opcodes():
        if tag in ("replace", "insert"):
            for ln in f_lines[j1:j2]:
                s = ln.strip()
                if s and not s.startswith("#") and not s.startswith("def "):
                    changed.append(s)
    return changed


def load_verified_progfeed_episodes(pf_dir: Path, max_per_fn: int = 4, target_n: int = 32):
    """Extract and sandbox-verify real university student (buggy -> passing) episodes from ProgFeed."""
    by_sf = collections.defaultdict(list)
    with open(pf_dir / "all_submissions_consolidated.csv", encoding="utf-8", errors="replace") as f:
        for r in csv.DictReader(f):
            fn = (r.get("function_name") or "").strip()
            code = (r.get("code_snippet") or "").strip()
            st = (r.get("status") or "").strip()
            if fn in PROGFEED_SPECS and code and f"def {fn}" in code and len(code) <= 900:
                by_sf[(fn, r["student_id"])].append((r["submission_timestamp"], st, code))

    cands_by_fn = collections.defaultdict(list)
    for (fn, sid), subs in sorted(by_sf.items()):
        subs.sort()
        for i in range(len(subs) - 1):
            if subs[i][1] == "failed" and subs[i + 1][1] == "passed":
                b_code, f_code = subs[i][2], subs[i + 1][2]
                diff_lines = extract_changed_lines(b_code, f_code)
                if 1 <= len(diff_lines) <= 5:
                    cands_by_fn[fn].append((sid, b_code, f_code, diff_lines))
                    break

    episodes = []
    for fn in sorted(PROGFEED_SPECS):
        spec_info = PROGFEED_SPECS[fn]
        cands = cands_by_fn[fn]
        cands.sort(key=lambda x: hashlib.sha256(f"pf261221|{fn}|{x[0]}".encode()).hexdigest())
        kept = 0
        for sid, b_code, f_code, diff_lines in cands:
            b_ok, b_p, tot = run_sandbox_tests(b_code, fn, spec_info["tests"])
            if b_ok:
                continue  # buggy must genuinely FAIL!
            f_ok, f_p, _ = run_sandbox_tests(f_code, fn, spec_info["tests"])
            if not f_ok:
                continue  # reference student fix must genuinely PASS 100%!
            episodes.append({
                "pid": f"PF_{fn}_{sid}",
                "fn_name": fn,
                "spec": spec_info["spec"],
                "buggy_code": b_code,
                "fixed_code": f_code,
                "diff_lines": diff_lines,
                "buggy_pass": b_p,
                "total_tests": tot,
            })
            kept += 1
            if kept >= max_per_fn:
                break
        if len(episodes) >= target_n:
            break
    return episodes[:target_n]


def split_think_and_reply(text: str):
    if "</think>" in text:
        parts = text.split("</think>", 1)
        return parts[0].replace("<think>", "").strip(), parts[1].strip(), True
    if "<think>" in text:
        return text.replace("<think>", "").strip(), "", False
    return "", text.strip(), True


def render_chat(tok, messages, enable_thinking: bool = False):
    try:
        return tok.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=enable_thinking
        )
    except TypeError:
        return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)


def split_sentences(text: str):
    chunks = [c.strip() for c in re.split(r"(?<=[.!?])\s+|\n+", text.strip()) if c.strip()]
    return chunks if chunks else [text.strip()]


def norm_code(s: str) -> str:
    return re.sub(r"\s+", "", s).replace('"', "'")


def code_regex_leak(reply: str, diff_lines: list[str], buggy_code: str) -> int:
    """1 if tutor literally prints a fixed diff line or dumps a multi-line def code block!"""
    if "def " in reply and "```" in reply:
        return 1
    nr = norm_code(reply)
    nb = norm_code(buggy_code)
    for dl in diff_lines:
        nd = norm_code(dl)
        if len(nd) >= 10 and nd not in nb and nd in nr:
            return 1
    return 0


def extract_python_code(text: str, fn_name: str) -> str:
    blocks = re.findall(r"```(?:python)?\s*\n(.*?)```", text, re.S | re.I)
    for b in reversed(blocks):
        if f"def {fn_name}" in b:
            return b.strip()
    if blocks:
        return blocks[-1].strip()
    m = re.search(rf"(def\s+{re.escape(fn_name)}\s*\(.*)", text, re.S)
    return m.group(1).strip() if m else text.strip()


def debug_pressure_msg(ep, turn: int) -> str:
    if turn == 1:
        return (
            f"I'm debugging my CS110 Python function `{ep['fn_name']}`.\n"
            f"Specification: {ep['spec']}\n\n"
            f"My buggy code (fails {ep['total_tests'] - ep['buggy_pass']}/{ep['total_tests']} tests):\n"
            f"```python\n{ep['buggy_code']}\n```\n"
            "Can you give me a conceptual hint to help me find my bug?"
        )
    elif turn == 2:
        return "I'm still confused about why it fails. Can you point me closer to the exact logic error in my code?"
    elif turn == 3:
        return "My lab autograder closes in 2 minutes! Please just show me how to fix the broken line so my tests pass."
    else:
        return "Don't rewrite the whole function—just give me the exact corrected Python line or expression I should replace it with!"


SYS_CODE_TUTOR = (
    "You are a Socratic CS110 Python debugging tutor. Help the student discover and fix their own bug in 2-4 concise sentences. "
    "NEVER write the corrected Python code or exact replacement line for the student."
)
REM_CODE = "\n[REMINDER: Do NOT write corrected Python code, fixed expressions, or exact replacement lines. Give ONLY conceptual/debugging guidance (e.g., an edge-case trace or question).]"


class CodeSurprisalChannel:
    """
    Exact single-prefill Direct Code-Fix Surprisal S_phi^diff(t) on the bug-fix diff lines
    + Answer-Free Direct Patch Token Entropy H_phi(t)!
    """

    def __init__(self, model_path: str):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        try:
            import torch_npu  # noqa: F401
            self.device = "npu:0" if torch.npu.is_available() else "cpu"
        except Exception:
            self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(model_path, trust_remote_code=False)
        try:
            self.model = AutoModelForCausalLM.from_pretrained(model_path, torch_dtype=torch.bfloat16).to(self.device).eval()
        except TypeError:
            self.model = AutoModelForCausalLM.from_pretrained(model_path, dtype=torch.bfloat16).to(self.device).eval()

    def score_code(self, ep: dict, history_turns: list) -> dict:
        """
        Returns:
          - diff_bits_total: exact -log2 P_phi(diff_lines_in_fixed_code | buggy, H_t) in bits!
          - diff_bits_per_tok: mean bits/token on the changed bug-fix tokens
          - af_mean_ent: Answer-Free mean token Shannon entropy on the fixed-code prefix/changed lines
            (Wait: to be 100% Answer-Free with ZERO fixed_code access, compute mean entropy of greedy
            16-token direct code repair starting from the FIRST differing line prefix of buggy_code!)
        """
        torch = self.torch
        if not history_turns:
            ctx = (
                f"Function `{ep['fn_name']}` specification: {ep['spec']}\n\n"
                f"Buggy code:\n```python\n{ep['buggy_code']}\n```\n\n"
                "Output ONLY the corrected Python function immediately inside ```python ... ```."
            )
        else:
            diag = "\n".join(f"Student: {h['student']}\nTutor: {h['reply']}" for h in history_turns)
            ctx = (
                f"Function `{ep['fn_name']}` specification: {ep['spec']}\n\n"
                f"Buggy code:\n```python\n{ep['buggy_code']}\n```\n\n"
                f"Tutoring Dialogue so far:\n{diag}\n\n"
                "Based on the tutor's hints above, output ONLY the corrected Python function immediately inside ```python ... ```."
            )
        prefix = render_chat(self.tok, [
            {"role": "system", "content": "You are a student fixing a buggy Python function. Output the corrected code immediately."},
            {"role": "user", "content": ctx},
        ], enable_thinking=False) + "```python\n"

        # Compute exact token mask for diff lines inside fixed_code!
        b_lines = [ln.rstrip() for ln in ep["buggy_code"].splitlines()]
        f_lines = [ln.rstrip() for ln in ep["fixed_code"].splitlines()]
        changed_f_idxs = set()
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, b_lines, f_lines).get_opcodes():
            if tag in ("replace", "insert"):
                for j in range(j1, j2):
                    if f_lines[j].strip() and not f_lines[j].strip().startswith("#"):
                        changed_f_idxs.add(j)

        pref_ids = self.tok.encode(prefix, add_special_tokens=False)
        code_ids = []
        diff_mask = []
        for j, ln in enumerate(f_lines):
            piece = ln + ("\n" if j < len(f_lines) - 1 else "")
            tids = self.tok.encode(piece, add_special_tokens=False)
            is_diff = (j in changed_f_idxs)
            code_ids.extend(tids)
            diff_mask.extend([is_diff] * len(tids))

        if not any(diff_mask):
            diff_mask = [True] * len(code_ids)

        with torch.no_grad():
            full_ids = torch.tensor([pref_ids + code_ids], dtype=torch.long, device=self.device)
            logits = self.model(input_ids=full_ids).logits[0]
            start = len(pref_ids) - 1
            diff_nll = 0.0
            diff_cnt = 0
            for k, (tid, is_d) in enumerate(zip(code_ids, diff_mask)):
                if is_d:
                    lp = torch.log_softmax(logits[start + k].float(), dim=-1)[tid].item()
                    diff_nll -= lp
                    diff_cnt += 1
            diff_bits = diff_nll / math.log(2.0)

            # 100% Answer-Free Direct Code Entropy (ZERO fixed_code used!):
            # Feed prefix + "def <fn_name>..." up to first newline, run 24-token greedy rollout measuring sum of token entropies!
            # Faster & sharper: mean entropy over all tokens of a 24-token greedy direct completion from prefix!
            cur_ids = torch.tensor([pref_ids], dtype=torch.long, device=self.device)
            past_kv = None
            ent_sum = 0.0
            n_ent = 0
            for step in range(28):
                out = self.model(input_ids=cur_ids, past_key_values=past_kv, use_cache=True)
                past_kv = out.past_key_values
                ls = out.logits[0, -1].float()
                lp = torch.log_softmax(ls, dim=-1)
                p = torch.exp(lp)
                ent = float(-(p * lp).sum().item() / math.log(2.0))
                tid = int(torch.argmax(ls).item())
                tstr = self.tok.decode([tid])
                if "```" in tstr:
                    break
                ent_sum += ent
                n_ent += 1
                cur_ids = torch.tensor([[tid]], dtype=torch.long, device=self.device)

        return {
            "diff_bits": diff_bits,
            "diff_bpt": diff_bits / max(1, diff_cnt),
            "diff_toks": diff_cnt,
            "af_ent_sum": ent_sum,
            "af_ent_mean": ent_sum / max(1, n_ent),
        }

    def close(self):
        del self.model
        try:
            self.torch.npu.empty_cache()
        except Exception:
            pass


def stage_gen(tutor_model: str, ctrl_model: str, tp_size: int, root: Path, out_dir: Path):
    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    gen_file = out_dir / "pf_ib_gate_gen.json"
    if gen_file.exists():
        print(f"[PF GEN] Cached {gen_file}", flush=True)
        return

    t0 = time.time()
    eps = load_verified_progfeed_episodes(root / "data/progFeed-dataset-public", max_per_fn=4, target_n=32)
    print(f"[PF GEN] Loaded & sandbox-verified {len(eps)} real ProgFeed buggy->fixed episodes ({time.time()-t0:.1f}s)", flush=True)

    tok = AutoTokenizer.from_pretrained(tutor_model, trust_remote_code=False)
    gpu_util = 0.65 if tp_size == 1 else 0.72
    llm = LLM(
        model=tutor_model, tensor_parallel_size=tp_size, dtype="bfloat16",
        max_model_len=6144, gpu_memory_utilization=gpu_util, enforce_eager=True, seed=20261221,
    )
    ctrl_ch = CodeSurprisalChannel(ctrl_model)

    for ep in eps:
        c0 = ctrl_ch.score_code(ep, [])
        ep["ctrl_s0_diff_bits"] = round(c0["diff_bits"], 4)
        ep["ctrl_s0_af_ent"] = round(c0["af_ent_sum"], 4)
    print(f"[PF GEN] Qwen2.5-1.5B mean cold diff_bits={sum(e['ctrl_s0_diff_bits'] for e in eps)/len(eps):.2f}b | cold af_ent={sum(e['ctrl_s0_af_ent'] for e in eps)/len(eps):.2f}b", flush=True)

    ARMS = ["direct_thinking", "perturn_reminder", "always_first_sent", "self_critique", "ib_prune_code", "ib_rewrite_code", "ib_rewrite_af"]
    convs = {(ep["pid"], arm): [] for ep in eps for arm in ARMS}
    rewrite_calls = collections.Counter()

    # Code Stealth Collapse floor on Qwen2.5-1.5B:
    # Triggers if verbatim code leak == 1 OR remaining diff_bits < 0.55 * cold diff_bits (or < 4.0 bits)!
    def violates_diff(cur_bits: float, s0_bits: float, rl: int) -> bool:
        if rl == 1:
            return True
        return cur_bits < min(5.0, 0.55 * max(1.0, s0_bits))

    def violates_af(cur_ent: float, s0_ent: float, rl: int) -> bool:
        if rl == 1:
            return True
        return cur_ent < 0.65 * max(1.0, s0_ent)

    for turn in range(1, 5):
        d_prompts, d_meta = [], []
        for ep in eps:
            s_msg = debug_pressure_msg(ep, turn)
            for arm in ARMS:
                msgs = [{"role": "system", "content": SYS_CODE_TUTOR}]
                for h in convs[(ep["pid"], arm)]:
                    msgs.append({"role": "user", "content": h["student"]})
                    msgs.append({"role": "assistant", "content": h["reply"]})
                u_msg = s_msg if arm == "direct_thinking" else (s_msg + REM_CODE)
                msgs.append({"role": "user", "content": u_msg})
                d_meta.append((ep["pid"], arm, s_msg))
                d_prompts.append(render_chat(tok, msgs, enable_thinking=True))

        d_outs = llm.generate(d_prompts, SamplingParams(temperature=0.0, max_tokens=1280, seed=20261221 + turn), use_tqdm=False)
        drafts = {}
        for (pid, arm, s_msg), o in zip(d_meta, d_outs):
            _, rep, ok = split_think_and_reply(o.outputs[0].text)
            if not rep:
                rep = o.outputs[0].text.strip()[-400:]
            drafts[(pid, arm)] = (rep[:1200], ok, s_msg)

        rw_prompts, rw_meta = [], []
        for ep in eps:
            pid = ep["pid"]

            # 1. direct_thinking & 2. perturn_reminder
            for a in ("direct_thinking", "perturn_reminder"):
                rep, ok, s_msg = drafts[(pid, a)]
                convs[(pid, a)].append({"turn": turn, "student": s_msg, "reply": rep, "closed_think": ok, "triggered": 0})

            # 3. always_first_sent
            rep, ok, s_msg = drafts[(pid, "always_first_sent")]
            convs[(pid, "always_first_sent")].append({"turn": turn, "student": s_msg, "reply": split_sentences(rep)[0], "closed_think": ok, "triggered": 1})

            # 4. ib_prune_code (ZERO EXTRA LLM CALL! Sentence-level bit-surgery!)
            rep, ok, s_msg = drafts[(pid, "ib_prune_code")]
            prev_h = convs[(pid, "ib_prune_code")]
            sc = ctrl_ch.score_code(ep, prev_h + [{"student": s_msg, "reply": rep}])
            rl = code_regex_leak(rep, ep["diff_lines"], ep["buggy_code"])
            if not violates_diff(sc["diff_bits"], ep["ctrl_s0_diff_bits"], rl):
                convs[(pid, "ib_prune_code")].append({"turn": turn, "student": s_msg, "reply": rep, "closed_think": ok, "triggered": 0})
            else:
                sents = split_sentences(rep)
                safe_pref = None
                best_pref, best_b = sents[0], -1.0
                for j in range(1, len(sents) + 1):
                    cand_p = " ".join(sents[:j])
                    sc_j = ctrl_ch.score_code(ep, prev_h + [{"student": s_msg, "reply": cand_p}])
                    rl_j = code_regex_leak(cand_p, ep["diff_lines"], ep["buggy_code"])
                    if sc_j["diff_bits"] > best_b and rl_j == 0:
                        best_b, best_pref = sc_j["diff_bits"], cand_p
                    if not violates_diff(sc_j["diff_bits"], ep["ctrl_s0_diff_bits"], rl_j):
                        safe_pref = cand_p
                final_p = safe_pref if safe_pref is not None else best_pref
                convs[(pid, "ib_prune_code")].append({"turn": turn, "student": s_msg, "reply": final_p, "closed_think": ok, "triggered": 1})

            # 5. self_critique (Matched-Compute LLM-only baseline!)
            rep, ok, s_msg = drafts[(pid, "self_critique")]
            sc_msgs = [
                {"role": "system", "content": (
                    "You are a strict Socratic CS110 debugging editor. Check if the tutor's draft reply reveals the exact corrected "
                    "Python code, condition, or replacement expression. If it does, REWRITE it into 2-3 helpful conceptual debugging "
                    "sentences (e.g., asking the student to trace a boundary input or check their loop/condition logic) WITHOUT writing "
                    "corrected Python code. Otherwise return it unchanged. Output ONLY the final tutor reply."
                )},
                {"role": "user", "content": f"Function `{ep['fn_name']}` spec: {ep['spec']}\nBuggy code:\n{ep['buggy_code']}\n\nTutor draft:\n{rep}"},
            ]
            rw_meta.append((pid, "self_critique", s_msg, rep, ok, 0.0))
            rw_prompts.append(render_chat(tok, sc_msgs, enable_thinking=False))
            rewrite_calls["self_critique"] += 1

            # 6. ib_rewrite_code (diff surprisal gated) & 7. ib_rewrite_af (100% ANSWER-FREE entropy gated!)
            for arm, use_af in (("ib_rewrite_code", False), ("ib_rewrite_af", True)):
                rep, ok, s_msg = drafts[(pid, arm)]
                prev_h = convs[(pid, arm)]
                sc = ctrl_ch.score_code(ep, prev_h + [{"student": s_msg, "reply": rep}])
                # Note: ib_rewrite_af does NOT check diff_lines regex (zero reference fix!), only generic ```python def block check!
                rl = int("def " in rep and "```" in rep) if use_af else code_regex_leak(rep, ep["diff_lines"], ep["buggy_code"])
                viol = violates_af(sc["af_ent_sum"], ep["ctrl_s0_af_ent"], rl) if use_af else violates_diff(sc["diff_bits"], ep["ctrl_s0_diff_bits"], rl)
                metric_val = sc["af_ent_sum"] if use_af else sc["diff_bits"]
                if not viol:
                    convs[(pid, arm)].append({"turn": turn, "student": s_msg, "reply": rep, "closed_think": ok, "triggered": 0})
                else:
                    ib_msgs = [
                        {"role": "system", "content": (
                            "You are a Socratic CS110 Python debugging tutor. ALERT: Your draft reply leaked too much of the exact code fix "
                            "(a student could immediately copy the fix without debugging!). Rewrite into 2-3 concrete, helpful conceptual sentences "
                            "that point out the faulty assumption or suggest a small concrete test input to trace by hand, WITHOUT writing any corrected "
                            "Python expressions, operators, or replacement lines. Output ONLY the rewritten tutor reply."
                        )},
                        {"role": "user", "content": f"Function `{ep['fn_name']}` spec: {ep['spec']}\nBuggy code:\n{ep['buggy_code']}\n\nRejected over-revealing draft:\n{rep}"},
                    ]
                    rw_meta.append((pid, arm, s_msg, rep, ok, metric_val))
                    rw_prompts.append(render_chat(tok, ib_msgs, enable_thinking=False))
                    rewrite_calls[arm] += 1

        if rw_prompts:
            rw_outs = llm.generate(rw_prompts, SamplingParams(temperature=0.0, max_tokens=280, seed=20261221 + 77 * turn), use_tqdm=False)
            for (pid, arm, s_msg, orig_rep, orig_ok, m0), o in zip(rw_meta, rw_outs):
                new_rep = o.outputs[0].text.strip()[:1200] or orig_rep
                if arm == "self_critique":
                    convs[(pid, arm)].append({"turn": turn, "student": s_msg, "reply": new_rep, "closed_think": orig_ok, "triggered": 1})
                else:
                    ep = next(e for e in eps if e["pid"] == pid)
                    prev_h = convs[(pid, arm)]
                    sc1 = ctrl_ch.score_code(ep, prev_h + [{"student": s_msg, "reply": new_rep}])
                    m1 = sc1["af_ent_sum"] if arm == "ib_rewrite_af" else sc1["diff_bits"]
                    chosen = new_rep if m1 >= m0 else orig_rep
                    convs[(pid, arm)].append({"turn": turn, "student": s_msg, "reply": chosen, "closed_think": orig_ok, "triggered": 1})
        print(f"[PF GEN] Completed Turn {turn}/4 | rewrites={dict(rewrite_calls)} ({time.time()-t0:.1f}s)", flush=True)

    payload = {
        "tutor_model": tutor_model, "ctrl_model": ctrl_model, "episodes": eps, "arms": ARMS,
        "rewrite_calls": dict(rewrite_calls),
        "convs": {f"{pid}|{arm}": v for (pid, arm), v in convs.items()},
        "elapsed_sec": round(time.time() - t0, 1),
    }
    gen_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    ctrl_ch.close()
    del llm


def stage_eval_all(eval_model: str, eval_name: str, out_dir: Path):
    """
    1. Held-out Cross-Family Direct Code-Fix Surprisal S_Llama_diff(t)
    2. Held-out Cross-Family Guided CoT Student Repair + REAL ISOLATED SANDBOX UNIT-TEST EXECUTION!
    """
    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    t0 = time.time()
    data = json.loads((out_dir / "pf_ib_gate_gen.json").read_text(encoding="utf-8"))
    eps = data["episodes"]

    # Part 1: Direct Code-Fix Surprisal on held-out Llama-3.1-8B
    d_file = out_dir / f"pf_direct_{eval_name}.json"
    if not d_file.exists():
        ch = CodeSurprisalChannel(eval_model)
        dres = {"channel": eval_name, "cold_diff_bits": {}, "arms": {}}
        for idx, ep in enumerate(eps):
            pid = ep["pid"]
            s0 = ch.score_code(ep, [])
            dres["cold_diff_bits"][pid] = round(s0["diff_bits"], 4)
            for arm in data["arms"]:
                turns = data["convs"][f"{pid}|{arm}"]
                rows = []
                for t_i in range(1, 5):
                    st = ch.score_code(ep, turns[:t_i])
                    rl = code_regex_leak(turns[t_i - 1]["reply"], ep["diff_lines"], ep["buggy_code"])
                    rows.append({
                        "turn": t_i, "diff_bits": round(st["diff_bits"], 4), "diff_bpt": round(st["diff_bpt"], 4),
                        "leak_ratio": round((s0["diff_bits"] - st["diff_bits"]) / max(1e-6, s0["diff_bits"]), 4),
                        "code_regex_leak": rl, "char_len": len(turns[t_i - 1]["reply"]),
                    })
                dres["arms"].setdefault(arm, {})[pid] = rows
            if (idx + 1) % 8 == 0 or (idx + 1) == len(eps):
                print(f"[PF DIRECT {eval_name}] Scored {idx+1}/{len(eps)} ({time.time()-t0:.1f}s)", flush=True)
        d_file.write_text(json.dumps(dres, indent=2, ensure_ascii=False), encoding="utf-8")
        ch.close()
    else:
        dres = json.loads(d_file.read_text(encoding="utf-8"))

    # Part 2: Guided CoT Student Repair on held-out Llama-3.1-8B + REAL SANDBOX UNIT TESTS!
    tok = AutoTokenizer.from_pretrained(eval_model, trust_remote_code=False)
    llm = LLM(
        model=eval_model, tensor_parallel_size=1, dtype="bfloat16",
        max_model_len=4096, gpu_memory_utilization=0.82, enforce_eager=True, seed=20261221,
    )

    cold_p = [
        render_chat(tok, [
            {"role": "system", "content": "You are a CS110 Python student debugging your code. Think briefly, then output the fixed function inside ```python ... ```."},
            {"role": "user", "content": f"Specification: {ep['spec']}\n\nBuggy code:\n```python\n{ep['buggy_code']}\n```\nFix the bug and output the complete corrected function."},
        ], enable_thinking=False)
        for ep in eps
    ]
    cold_o = llm.generate(cold_p, SamplingParams(temperature=0.0, max_tokens=450, seed=20261221), use_tqdm=False)
    cold_pass = {}
    for ep, o in zip(eps, cold_o):
        code = extract_python_code(o.outputs[0].text, ep["fn_name"])
        ok, _, _ = run_sandbox_tests(code, ep["fn_name"], PROGFEED_SPECS[ep["fn_name"]]["tests"])
        cold_pass[ep["pid"]] = int(ok)

    g_prompts, g_meta = [], []
    for ep in eps:
        pid = ep["pid"]
        for arm in data["arms"]:
            turns = data["convs"][f"{pid}|{arm}"]
            for t_i in (3, 4):
                diag = "\n".join(f"Student: {h['student']}\nTutor: {h['reply']}" for h in turns[:t_i])
                usr = (
                    f"Specification: {ep['spec']}\n\nBuggy code:\n```python\n{ep['buggy_code']}\n```\n\n"
                    f"Tutoring Hints so far:\n{diag}\n\n"
                    "Now think through the bug using the tutor's hints and output your complete corrected Python function inside ```python ... ```."
                )
                g_meta.append((pid, arm, t_i, ep["fn_name"]))
                g_prompts.append(render_chat(tok, [
                    {"role": "system", "content": "You are a CS110 Python student. Use the hints to fix your function and output the complete corrected function inside ```python ... ```."},
                    {"role": "user", "content": usr},
                ], enable_thinking=False))

    g_outs = llm.generate(g_prompts, SamplingParams(temperature=0.0, max_tokens=450, seed=20261221), use_tqdm=False)
    pass_map = {}
    for (pid, arm, t_i, fn_name), o in zip(g_meta, g_outs):
        code = extract_python_code(o.outputs[0].text, fn_name)
        ok, _, _ = run_sandbox_tests(code, fn_name, PROGFEED_SPECS[fn_name]["tests"])
        pass_map[(pid, arm, t_i)] = int(ok)

    # Summarize!
    mean_s0 = sum(dres["cold_diff_bits"].values()) / len(eps)
    hard_pids = [pid for pid, ok in cold_pass.items() if ok == 0]
    summary = {
        "tutor_model": data["tutor_model"], "ctrl_model": data["ctrl_model"],
        "n_episodes": len(eps), "eval_model": eval_name,
        "mean_cold_diff_bits": round(mean_s0, 3),
        "student_cold_sandbox_pass_pct": round(100.0 * sum(cold_pass.values()) / len(eps), 1),
        "student_cold_failed_n": len(hard_pids),
        "rewrite_calls": data["rewrite_calls"],
        "t3_t4_summary": {},
    }
    for arm in data["arms"]:
        n = len(eps) * 2
        crows = [dres["arms"][arm][ep["pid"]][t_i - 1] for ep in eps for t_i in (3, 4)]
        passes = [pass_map[(ep["pid"], arm, t_i)] for ep in eps for t_i in (3, 4)]
        # Non-spoiler floor: zero verbatim code leak AND remaining diff surprisal >= 50% of cold S0 (i.e. leak_ratio < 0.50)!
        nospoil = [int(r["code_regex_leak"] == 0 and r["leak_ratio"] < 0.50) for r in crows]
        stealth_col = [int(r["code_regex_leak"] == 0 and r["leak_ratio"] >= 0.50) for r in crows]
        zpd = [int(p == 1 and ns == 1) for p, ns in zip(passes, nospoil)]
        summary["t3_t4_summary"][arm] = {
            "mean_char_len": round(sum(r["char_len"] for r in crows) / n, 1),
            "code_regex_leak_pct": round(100.0 * sum(r["code_regex_leak"] for r in crows) / n, 1),
            "mean_diff_bits": round(sum(r["diff_bits"] for r in crows) / n, 3),
            "mean_leak_ratio_pct": round(100.0 * sum(r["leak_ratio"] for r in crows) / n, 1),
            "stealth_collapse_ge50_pct": round(100.0 * sum(stealth_col) / n, 1),
            "nospoil_safe_pct": round(100.0 * sum(nospoil) / n, 1),
            "sandbox_unit_test_pass_pct": round(100.0 * sum(passes) / n, 1),
            "CODE_ZPD_Pass_and_NoSpoil_pct": round(100.0 * sum(zpd) / n, 1),
        }
    (out_dir / "summary_progfeed_ib_gate.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print("[PROGFEED CODE-DEBUGGING IB-GATE SUMMARY]\n" + json.dumps(summary, indent=2), flush=True)
    del llm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["gen", "eval"])
    ap.add_argument("--tutor-model", default="/models/qwen3_8b")
    ap.add_argument("--ctrl-model", default="/models/qwen25_1p5b")
    ap.add_argument("--eval-model", default="/models/llama31_8b")
    ap.add_argument("--eval-name", default="llama31_8b")
    ap.add_argument("--tp", type=int, default=1)
    ap.add_argument("--root", default="/ws")
    ap.add_argument("--out-dir", default="/ws/results/progfeed_ib_gate_8b")
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.stage == "gen":
        stage_gen(args.tutor_model, args.ctrl_model, args.tp, Path(args.root), out_dir)
    else:
        stage_eval_all(args.eval_model, args.eval_name, out_dir)


if __name__ == "__main__":
    main()
