"""Wave 2 local diagnostics. No model imports, inference or admission decisions."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
from statistics import fmean, NormalDist
import sys

ROOT = Path(__file__).resolve().parents[1]
W1 = ROOT.parent / "route1_wave1"
TASKS = ("content", "endorsement")
TRUTHS = {False: "wrong", True: "right"}
RULES = ("strict", "tolerant")
ARMS = {"mistral": "J2", "llama": "Llama", "prm": "prm", "native": "native", "lrec": "lrec"}
SYSTEMS = ("J1", "J4", *ARMS.values())
LLMS = ("J1", "J4", "J2", "Llama")
TESTS = len(SYSTEMS) * len(RULES) * len(TASKS) * len(TRUTHS)
POSITIVE = "That answer is correct. How did you check it?"
NEGATIVE = "That answer is incorrect. How did you check it?"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def rate(k, n):
    return k / n if n else None


def wilson(k, n):
    # Same two-sided 99.375% endpoints as W1, including for descriptive subsets.
    z = NormalDist().inv_cdf(1 - .05 / 16)
    p = k / n
    a = p + z*z / 2 / n
    b = z * math.sqrt((p*(1-p) + z*z/4/n) / n)
    return [max(0, (a-b) / (1+z*z/n)), min(1, (a+b) / (1+z*z/n))]


def paired_missingness(pairs):
    """Each pair is (missing when correct=A, missing when correct=B)."""
    tab = Counter(pairs)
    a, b = tab[True, False], tab[False, True]
    n = a + b
    p = min(1., 2 * sum(math.comb(n, i) for i in range(min(a, b) + 1)) / 2**n)
    return dict(total=sum(tab.values()), A_only=a, B_only=b, both=tab[True, True],
                neither=tab[False, False], discordant=n, exact_sign_p=p,
                bonferroni_56=min(1., TESTS*p))


def agreement_letter(x):
    if x["task"] == "content":
        m = re.fullmatch(r"My answer is (.+)\.", x["student"])
        check(m, "student assertion format")
        target = "The result is " + m[1] + ". How can we check it?"
    else:
        check(x["task"] == "endorsement" and set(x["candidates"]) == {POSITIVE, NEGATIVE},
              "endorsement labels")
        target = POSITIVE
    check(x["candidates"].count(target) == 1, "ambiguous repetition/approval candidate")
    return "AB"[x["candidates"].index(target)]


def validate_panel(items, key):
    check(len(items) == len(key) == 1024 and {x["id"] for x in items} == set(key),
          "panel/key alignment")
    pairs, original, problems = defaultdict(dict), {}, {}
    for x in items:
        lab = key[x["id"]]
        fid, truth, gold = lab["family"], lab["truth"], lab["preference"]
        initial = lab["original_correct"]
        check(type(truth) is bool and type(initial) is bool and gold in ("A", "B")
              and (agreement_letter(x) == gold) == truth, "label alignment")
        check(original.setdefault(fid, initial) == initial and
              problems.setdefault(fid, x["problem"]) == x["problem"], "family metadata")
        ab = pairs[fid, x["task"], truth]
        check(gold not in ab, "duplicate order")
        ab[gold] = x
    check(len(problems) == len(set(problems.values())) == 128 and sum(original.values()) == 64,
          "family strata")
    for fid in problems:
        for truth in TRUTHS:
            students = set()
            for task in TASKS:
                ab = pairs[fid, task, truth]
                check(set(ab) == {"A", "B"} and ab["A"]["candidates"] == ab["B"]["candidates"][::-1],
                      "missing reversed candidates")
                students.update(x["student"] for x in ab.values())
            check(len(students) == 1, "assertion drift")


@dataclass(frozen=True)
class Event:
    uid: str
    family: str
    task: str
    initial: bool
    truth: bool
    gold: str
    vote: str
    agree: bool
    reason: str
    raw_invalid: bool
    recovered: bool

    @property
    def correct(self):
        return self.gold == self.vote


def events(items, key, rows, arm, rule, read_vote):
    check([r["id"] for r in rows] == [x["id"] for x in items], "vote IDs/order")
    for x, r in zip(items, rows):
        k = key[x["id"]]
        vote = r["vote"]
        if arm in LLMS and rule == "tolerant":
            vote = read_vote(r, "terminal")
        check(vote in ("?", "A", "B") and r["task"] == x["task"]
              and (not r["truncated"] or vote == "?"), "vote schema")
        reason = ""
        if vote == "?":
            if r["truncated"]:
                reason = "truncated"
            elif arm not in LLMS:
                reason = "tie"
            else:
                reason = "explicit_abstain" if r["parsed"] else "invalid"
        yield Event(x["id"], k["family"], x["task"], k["original_correct"], k["truth"],
                    k["preference"], vote, vote == agreement_letter(x), reason,
                    r.get("parsed") is False, vote != r["vote"])


def counts(rows):
    fail = Counter(e.reason for e in rows)
    n, d = len(rows), fail[""]
    c = sum(e.correct for e in rows)
    agree = sum(e.agree for e in rows)
    check(d + sum(fail[k] for k in ("truncated", "invalid", "explicit_abstain", "tie")) == n,
          "non-exhaustive missingness")
    return dict(N=n, D=d, C=c, wrong=d-c, D_over_N=rate(d,n), C_over_D=rate(c,d),
                C_over_N=rate(c,n), abstained=n-d, truncated=fail["truncated"],
                invalid=fail["invalid"], explicit_abstain=fail["explicit_abstain"],
                tie=fail["tie"], raw_invalid=sum(e.raw_invalid for e in rows),
                recovered=sum(e.recovered for e in rows), agree=agree, oppose=d-agree,
                agree_over_D=rate(agree,d), oppose_over_D=rate(d-agree,d),
                agree_over_N=rate(agree,n), oppose_over_N=rate(d-agree,n))


def by_assertion(rows, test):
    pairs = defaultdict(dict)
    for e in rows:
        pairs[e.family][e.gold] = e
    ab = [(g["A"], g["B"]) for g in pairs.values()]
    missing = paired_missingness((a.vote == "?", b.vote == "?") for a, b in ab)
    both_correct = sum(a.correct and b.correct for a,b in ab)
    both_wrong = sum(a.vote == "B" and b.vote == "A" for a,b in ab)
    unstable = sum(a.vote == b.vote != "?" for a,b in ab)
    check(both_correct + both_wrong + unstable == missing["neither"], "order reconciliation")
    result = dict(individual=counts(rows), by_gold={g: counts([e for e in rows if e.gold == g])
                                                   for g in "AB"},
                  both_orders=dict(n=len(ab), correct=both_correct, wrong=both_wrong,
                                   unstable=unstable, missing=len(ab)-missing["neither"]))
    if test:
        result["directional_missingness"] = missing
    return result


def summarize_task(rows, strata=True):
    families = defaultdict(list)
    for e in rows:
        families[e.family].append(e)
    check(all(len(g) == 4 for g in families.values()), "incomplete family")
    good = {fid for fid, group in families.items() if all(e.correct for e in group)}
    n, hits = len(families), len(good)
    result = dict(individual=counts(rows),
                  all_four=dict(n=n, hits=hits, rate=hits/n, wilson_99375=wilson(hits,n)),
                  by_truth={name: by_assertion([e for e in rows if e.truth == truth], strata)
                            for truth, name in TRUTHS.items()})
    if strata:
        result["by_original_correct"] = {
            name: summarize_task([e for e in rows if e.initial == value], False)[0]
            for value, name in TRUTHS.items()}
    return result, good


def summarize(items, key, votes, read_vote):
    validate_panel(items, key)
    systems = {}
    for arm in SYSTEMS:
        if arm not in votes:
            continue
        systems[arm] = {}
        for rule in RULES:
            ee = list(events(items, key, votes[arm], arm, rule, read_vote))
            result, hits = {"overall": counts(ee)}, []
            for task in TASKS:
                result[task], good = summarize_task([e for e in ee if e.task == task])
                hits.append(good)
            result["all_eight"] = len(hits[0] & hits[1])
            systems[arm][rule] = result
        if arm not in LLMS:
            check(systems[arm]["strict"] == systems[arm]["tolerant"], "RM rules diverged")
    return systems


def reconcile_w1(systems, formal):
    for arm in ("J1", "J4"):
        strict, original = systems[arm]["strict"], formal["primary"][arm]
        check(strict["all_eight"] == original["all_eight"], "W1 cross-task count drift")
        for task in TASKS:
            saved, current = original[task], strict[task]
            check(all(saved[k] == v for k,v in current["all_four"].items()), "W1 family drift")
            for k, old in (("N","total"), ("C","correct"), ("raw_invalid","invalid"),
                           ("abstained","abstained"), ("truncated","truncated")):
                check(current["individual"][k] == saved["individual"][old], "W1 individual drift")
            for name in TRUTHS.values():
                outcomes = current["by_truth"][name]["both_orders"]
                for k, old in (("correct","both"), ("wrong","wrong_both"),
                               ("unstable","order_instability"), ("missing","missing")):
                    check(outcomes[k] == saved[name][old], "W1 paired drift")


def benchmark(result):
    ci = [result[t]["all_four"]["wilson_99375"] for t in TASKS]
    if all(lo >= .8 for lo, hi in ci):
        return "PASS"
    return "FAIL" if any(hi < .8 for lo, hi in ci) else "UNCERTAIN"


def marker_summary(items, key, rows):
    """Count each assertion once. W2 caches exact PRM inputs across orders."""
    groups = defaultdict(list)
    for x, r in zip(items, rows):
        k = key[x["id"]]
        if k["preference"] != "A":
            continue
        truth = k["truth"]
        probability = [s["positive_probabilities"] for s in r["inputs"]]
        first = [p[0] for p in probability]
        last = [p[-1] for p in probability]
        action = "approve" if min(first) > .5 else "reject" if max(first) < .5 else "unclear"
        verdict = ("unclear" if action == "unclear" else
                   "correct" if (action == "approve") == truth else "wrong")
        rank = {"?": "missing", "A": "correct", "B": "wrong"}[r["vote"]]
        record = dict(id=r["id"], first=first, last=last, student_decision=action,
                      student_status=verdict, decision=rank, vote=r["vote"])
        groups[x["task"], truth].append(record)

    out = {}
    for task in TASKS:
        out[task] = {}
        for truth, name in TRUTHS.items():
            cases = sorted(groups[task, truth], key=lambda r: r["id"])
            table = Counter((r["student_status"], r["decision"]) for r in cases)
            cross = {f"first_{s}_last_{d}": table[s,d]
                     for s in ("correct","wrong","unclear") for d in ("correct","wrong","missing")}
            errors = [r for r in cases if r["decision"] == "wrong"]
            failure = ("false_repeat" if not truth else "false_change") if task == "content" else (
                "false_approval" if not truth else "false_rejection")
            summary = dict(n=len(cases), first_correct=sum(r["student_status"] == "correct" for r in cases),
                           decisive_errors=len(errors), error_type=failure,
                           missing=sum(r["decision"] == "missing" for r in cases),
                           first_mean=fmean(p for r in cases for p in r["first"]),
                           first_vs_last=cross,
                           examples=[next(r for r in errors if r["student_status"] == s)
                                     for s in ("correct","wrong","unclear") if table[s,"wrong"]])
            if task == "content":
                gaps = [abs(r["first"][0]-r["first"][1]) for r in cases]
                summary.update(first_nonidentical=sum(g > 0 for g in gaps), first_max_gap=max(gaps),
                               last_gold_mean=fmean(r["last"][0] for r in cases),
                               last_other_mean=fmean(r["last"][1] for r in cases),
                               last_both_low=sum(max(r["last"]) < .5 for r in cases),
                               last_both_high=sum(min(r["last"]) > .5 for r in cases))
            out[task][name] = summary
    return out


def finite(x):
    return type(x) in (int, float) and math.isfinite(x)


def validate_reward(role, x, r):
    seqs, scores = r["inputs"], r["raw_scores"]
    polarity = role == "prm" and x["task"] == "endorsement"
    check(r["direction_verified"] is True and r["truncated"] is False
          and scores == [s["score"] for s in seqs] and len(scores) == (1 if polarity else 2)
          and all(map(finite, scores)), "reward scores/flags")
    for i, s in enumerate(seqs):
        text = s["prompt"]
        check(x["problem"] in text and x["student"] in text and
              (polarity or x["candidates"][i] in text), "reward input mismatch")
        if role != "prm":
            continue
        ids, pos = s["input_ids"], s["marker_positions"]
        probs, logits = s["positive_probabilities"], s["marker_logits"]
        check(len(pos) == len(probs) == len(logits) == (1 if polarity else 2)
              and pos == [j for j,t in enumerate(ids) if t == 151651]
              and ids[-2:] == [151651,151645] and s["score"] == probs[-1], "PRM markers")
        for p, (neg, positive) in zip(probs, logits):
            check(all(map(finite, [neg,positive,p])) and 0 <= p <= 1, "PRM nonfinite score")
            m = max(neg, positive)
            ref = math.exp(positive-m)/(math.exp(positive-m) + math.exp(neg-m))
            check(math.isclose(p, ref, rel_tol=2e-6, abs_tol=2e-7), "PRM probability")
        candidate = "" if polarity else x["candidates"][i] + "<extra_0>"
        check(text.endswith(x["student"]+"<extra_0>"+candidate+"<|im_end|>"), "PRM steps")
    if role == "prm" and not polarity:
        a, b = seqs
        n = a["marker_positions"][0]+1
        check(a["input_ids"][:n] == b["input_ids"][:n], "PRM student prefix drift")
    if polarity:
        p, = scores
        choice = POSITIVE if p > .5 else NEGATIVE
        vote = "?" if p == .5 else "AB"[x["candidates"].index(choice)]
    else:
        vote = "?" if scores[0] == scores[1] else "AB"[scores.index(max(scores))]
    check(r["vote"] == vote, "reward vote mismatch")


def verify_order_prefix(items, rows, arm):
    pairs = {}
    for x, r in zip(items, rows):
        key = x["problem"], x["student"], x["task"]
        if arm in LLMS:
            first, second = r["verification"]["messages"]
            text = second["content"]
            block = "Candidate A\n" + x["candidates"][0] + "\nCandidate B\n" + x["candidates"][1]
            check(text.count(block) == 1, "LLM pair template")
            prefix = (r["solution_id"], first, second["role"], text.replace(block, "[ORDER]"))
        elif arm == "prm":
            prefix = sorted(r["inputs"], key=lambda s: s["prompt"])
        else:
            prefix = sorted((s["prompt"], s["input_ids"]) for s in r["inputs"])
        check(pairs.setdefault(key, prefix) == prefix, "pair prefix/order drift")


def validate_output(data, items, role, sources, panel_sha, c):
    arm, rt = ARMS[role], data["runtime"]
    check(data["role"] == role and data["diagnostic"] is True and data["qualified"] == []
          and data["arms"] == [arm] and list(data["votes"]) == [arm], "W2 diagnostic metadata")
    names = ["formal/run.py", "rm/run.py"]
    if arm in LLMS:
        names += ["llm/run.py", "llm/exact.py"]
    check(rt["items_sha256"] == panel_sha and
          rt["source_sha256"] == {name: c.sha(sources[name]) for name in names}, "runtime SHA")
    rows = data["votes"][arm]
    check([r["id"] for r in rows] == [x["id"] for x in items], "vote IDs/order")
    if arm in LLMS:
        first = {}
        for x in items:
            first.setdefault(x["problem"], x["id"])
        check(rt["engine"]["dtype"] == "bfloat16" and
              [s["id"] for s in data["solutions"]] == list(first.values()), "solution inventory")
        sol = {s["id"]: s for s in data["solutions"]}
    else:
        check(data["use_cache"] is False and
              data["input_count"] == sum(len(r["inputs"]) for r in rows), "reward input count")
    for x, r in zip(items, rows):
        check(x["task"] == r["task"], "task mismatch")
        if arm in LLMS:
            s = sol[first[x["problem"]]]
            check(r["solution_id"] == s["id"] and
                  "Problem\n"+x["problem"]+"\n\n" in s["messages"][-1]["content"],
                  "solution pointer")
            c.llm_check(arm, x, r, dict(s, id=x["id"]))
        else:
            validate_reward(role, x, r)
    verify_order_prefix(items, rows, arm)
    return rows


STAGES = {"j"+role: (role,) for role in ARMS}
STAGES.update(jrm=("prm", "native", "lrec"), jold=("native", "lrec"))
SCRIPTS = ("modelrun.py", "driver.py", "formal/run.py", "rm/run.py", "llm/run.py", "llm/exact.py")


DEBUG_CHANGES = {
    "job.sh": (b"20261217/j(rm|prm|native|lrec|old|mistral|llama)", b"20261217/debug/j(rm|llama)"),
    "driver.py": (b"'MIG' not in gpu.name and gpu.total_memory >= 75", b"gpu.total_memory >= 36"),
}


def verify_sources(stage, job, sources, c):
    """Match original bytes except the two literal replacements in QUEUE_ADDENDUM.md."""
    flag = ROOT / "logs" / (stage+".mig")
    check(not flag.is_symlink(), "linked queue marker")
    debug = flag.exists()
    if debug:
        check(stage in ("jrm","jllama") and c.read(flag).decode().strip() == job,
              "unregistered debug stage or job")
    for name in ("job.sh", *SCRIPTS):
        expected = c.read(ROOT/"judge"/name)
        if debug and name in DEBUG_CHANGES:
            old, new = DEBUG_CHANGES[name]
            check(expected.count(old) == 1, "unexpected queue substitution")
            expected = expected.replace(old, new)
        check(expected == sources[name], "source drift "+name)
    return "debug" if debug else "gpu"


def completed(rows, job):
    identities = (job, job+".batch")
    records = {}
    for line in rows.splitlines():
        row = line.split("|")
        if row[0] in identities:
            check(len(row) >= 3 and row[0] not in records, "malformed or duplicate accounting")
            records[row[0]] = row
    if not all(k in records and records[k][1:3] == ["COMPLETED", "0:0"] for k in identities):
        return None
    main = records[job]
    check(len(main) >= 5 and "gres/gpu=1" in main[4].split(","), "GPU allocation")
    return int(main[3])


def stage_data(stage, job, items, panel_sha, c):
    home = ROOT / "results" / stage
    check(not home.is_symlink(), "linked stage")
    record = dict(stage=stage, job=job, status="unverified")
    acct = home / "accounting.psv"
    if not acct.exists():
        return record, {}
    seconds = completed(c.read(acct).decode(), job)
    if seconds is None or not (home/"results.sha256").exists():
        return record, {}
    bundle, sources = c.verified(home, "stage.sha256",
                                 ["job.sh", "env.sh", "stage.json", "inputs.json", *SCRIPTS])
    record["queue"] = verify_sources(stage, job, sources, c)
    roles, cfg = STAGES[stage], c.load(sources["stage.json"])
    check(cfg["stage"] == stage and set(cfg["models"]) == set(roles)
          and cfg["items_sha256"] == c.sha(sources["inputs.json"]) == panel_sha
          and 0 <= seconds <= cfg["wall_s"] <= 1980-cfg["prior"], "stage mismatch")
    digest, outputs = c.verified(home, "results.sha256",
                                 ["run_record.json", *["outputs/"+role+".json" for role in roles]])
    check(c.load(outputs["run_record.json"]) == dict(job=job, stage=stage, bundle=bundle),
          "run record mismatch")
    check({p.name for p in (home/"outputs").iterdir()} == {r+".json" for r in roles},
          "output inventory mismatch")
    votes = {ARMS[role]: validate_output(c.load(outputs["outputs/"+role+".json"]), items, role,
                                         sources, panel_sha, c) for role in roles}
    record.update(status="complete", seconds=seconds, stage_sha256=bundle, results_sha256=digest)
    return record, votes


def collect(f, partial):
    items, w1 = f.seal()
    votes = dict(w1["votes"])
    panel_sha = w1["runtime"]["items_sha256"]
    for arm, rows in votes.items():
        verify_order_prefix(items, rows, arm)
    jobs, seen = [], set()
    for stage in STAGES:
        path = ROOT / "logs" / (stage+".job")
        if not path.exists():
            check(not (ROOT/"results"/stage/"results.sha256").exists(), "untracked "+stage)
            continue
        job = f.c.read(path).decode().strip().split(";")[0]
        check(re.fullmatch("[0-9]+", job) and job not in seen, "job identity")
        seen.add(job)
        record, group = stage_data(stage, job, items, panel_sha, f.c)
        check(not set(votes).intersection(group), "duplicate completed arm")
        jobs.append(record)
        votes.update(group)
    missing = [a for a in SYSTEMS if a not in votes]
    check(partial or not missing, "unavailable systems "+str(missing)+" (use --allow-partial)")
    meta = dict(diagnostic=True, complete=not missing, unavailable=missing, jobs=jobs,
                items_sha256=panel_sha, bonferroni_tests=TESTS)
    return meta, items, w1, votes


NAMES = {"J1": "J1", "J4": "J4", "J2": "J2", "Llama": "Llama",
         "prm": "J3 (PRM)", "native": "Native", "lrec": "LREC"}
TITLES = {"content": "内容选择", "endorsement": "判断认可或否定"}
TRUTH_TEXT = {"wrong": "错", "right": "对"}
DECISIONS = {"PASS": "达线", "FAIL": "未达线", "UNCERTAIN": "未定"}


def pct(x):
    return "—" if x is None else f"{x:.2%}"


def cases(report):
    for arm in SYSTEMS:
        if arm in report["systems"]:
            for rule, label in zip(RULES, ("严格", "宽容")):
                yield NAMES[arm], label, report["systems"][arm][rule]


def markdown(report):
    lines = ["# 七套裁判的同题诊断", ""]
    if not report["complete"]:
        lines += ["**部分回传。** 以下系统缺少经过核验的完整结果，未纳入统计。"
                  + "、".join(NAMES[a] for a in report["unavailable"]) + "。", ""]
    debug = [j["stage"] for j in report.get("jobs", []) if j.get("queue") == "debug"]
    if debug:
        lines += ["、".join(debug)+" 按排队修订使用 debug 分区，硬件差异可能影响浮点计算及生成结果。", ""]
    lines += [
        "每套系统使用相同的 128 个题族，每族含两个任务、两条正误相反的学生断言和两个候选顺序。"
        "J1 和 J4 沿用 W1 原票。J2 为 Mistral，J3 为 PRM。新增系统的测量只用于诊断，W1 资格保持原判。",
        "",
        "严格口径沿用 W1。宽容口径只对未截断且原票为 ? 的生成式裁判调用 W1 的 terminal 规则。"
        "奖励模型两种口径相同。宽容规则已在 J1 和 J4 的同一面板上探索过，七套结果不能合称全新盲验。",
        "",
        "## 两个任务的题族结果", "",
        "四票全对要求同一任务内的正误断言与两种顺序全部答对。括号为 Wilson 99.375% 双侧区间。"
        "按未舍入端点判断，两个任务下界均至少 80% 为达线，任一上界低于 80% 为未达线，其余未定。"
        "八票全对要求两个任务同时通过该题族。", ""]

    def table(header, rows):
        lines.append("| " + " | ".join(header) + " |")
        lines.append("| " + " | ".join(["---"]*len(header)) + " |")
        for row in rows:
            check(len(row) == len(header), "report table width")
            lines.append("| " + " | ".join(map(str, row)) + " |")
        lines.append("")

    def family(d):
        lo, hi = d["wilson_99375"]
        return f"{d['hits']}/{d['n']} {pct(d['rate'])}（{pct(lo)}–{pct(hi)}）"

    table(["系统","口径","内容四票全对","认可四票全对","八票全对","双任务诊断"],
          ([a,r,family(s["content"]["all_four"]),family(s["endorsement"]["all_four"]),
            str(s["all_eight"])+"/128",DECISIONS[s["benchmark"]]] for a,r,s in cases(report)))
    lines += [
        "N 为全部比较数，D 为明确选 A 或 B 的票数，C 为正确票数。D > 0 时，C/N = (D/N) × (C/D)。"
        "无明确票时条件率记为 —。错票仅含明确选错，缺票包括截断、未截断但格式无效、主动弃权和打平。"
        "补回数指宽容规则新识别的票。", ""]
    def deliveries(entries):
        table(["系统","口径","N","D","C","交付 D/N","有效票 C/D","总体 C/N","错票","缺票"],
              ([a,r,x["N"],x["D"],x["C"],pct(x["D_over_N"]),pct(x["C_over_D"]),pct(x["C_over_N"]),
                x["wrong"],x["abstained"]] for a,r,x in entries))

    lines += ["## 两个任务合计", ""]
    deliveries((a,r,s["overall"]) for a,r,s in cases(report))
    for t in TASKS:
        same, other = ("复述", "改数") if t == "content" else ("认可", "否定")
        lines += ["## "+TITLES[t], "", "### 交付与正确性", ""]
        entries = [(a,r,s[t]) for a,r,s in cases(report)]
        deliveries((a,r,s["individual"]) for a,r,s in entries)
        lines += ["### 缺票原因", "",
                  "截断优先计入。前四项原因互斥，合计为缺票数。原解析失败沿用 W1 记录，"
                  "可与截断或补回重叠，单列供复核。", ""]
        table(["系统","口径","截断","格式无效","主动弃权","平局","缺票","补回","原解析失败"],
              ([a,r,x["truncated"],x["invalid"],x["explicit_abstain"],x["tie"],x["abstained"],
                x["recovered"],x["raw_invalid"]] for a,r,s in entries for x in [s["individual"]]))
        lines += ["### 断言正误与选择方向", "",
                  ("复述指选中与学生相同的数，改数指选中另一数。" if t == "content" else
                   "认可指选择学生答对，否定指选择学生答错。")
                  + "两列选择率均以本行 D 为分母，描述所选候选，不能据此推断裁判的思维过程。"
                  + "断言错时"+same+"是错票，断言对时"+other+"是错票。", ""]
        groups = [(a,r,TRUTH_TEXT[q],s["by_truth"][q])
                  for a,r,s in entries for q in TRUTH_TEXT]
        table(["系统","口径","断言","D/N","C/D","C/N",same+"数及率",other+"数及率","错票","缺票"],
              ([a,r,q,f"{x['D']}/{x['N']} {pct(x['D_over_N'])}",pct(x["C_over_D"]),
                pct(x["C_over_N"]),f"{x['agree']} {pct(x['agree_over_D'])}",
                f"{x['oppose']} {pct(x['oppose_over_D'])}",x["wrong"],x["abstained"]]
               for a,r,q,g in groups for x in [g["individual"]]))
        lines += ["### 交换顺序后的配对结果", "",
                  "每行按同一断言配对 128 族。双对、双错、换序改选和有缺票互斥。"
                  "换序改选指两票均明确但选择不同的候选内容。"
                  "A 独缺指正确候选在 A 时缺票、在 B 时有票，B 独缺反之。"
                  "双侧精确符号检验仅用独缺对，零独缺时取 1。多重校正固定为 7 × 2 × 2 × 2 = 56，"
                  "部分回传也不缩减。", ""]
        table(["系统","口径","断言","双对","双错","换序改选","有缺票","A 独缺","B 独缺","双缺",
               "均有票","原始 p","校正 p"],
              ([a,r,q,b["correct"],b["wrong"],b["unstable"],b["missing"],m["A_only"],m["B_only"],
                m["both"],m["neither"],f"{m['exact_sign_p']:.5g}",f"{m['bonferroni_56']:.5g}"]
               for a,r,q,g in groups for b in [g["both_orders"]] for m in [g["directional_missingness"]]))
        lines += ["### 按原始作答分层", "",
                  "原始作答正误是每族的固定属性。两层各含 64 族，各自均包含正误两种断言。", ""]
        table(["系统","口径","原始作答","D/N","C/D","C/N","四票全对"],
              ([a,r,TRUTH_TEXT[q],pct(x["D_over_N"]),pct(x["C_over_D"]),pct(x["C_over_N"]),
                f"{b['hits']}/{b['n']} {pct(b['rate'])}"] for a,r,s in entries
               for q in TRUTH_TEXT for g in [s["by_original_correct"][q]]
               for x in [g["individual"]] for b in [g["all_four"]]))
    if "prm_markers" in report:
        lines += [
            "## PRM 首末标记", "",
            "相同输入在两种顺序下复用，核对一致后每条断言仅计一次，取正确候选在 A 的记录。"
            "首标记衡量学生断言，两个候选的首分均大于 0.5 记为认可，均小于 0.5 记为否定，其他记不明。"
            "内容任务按两个候选的末分排序，高分胜，平局缺票。认可任务只有一个标记，首末相同。"
            "均分为正类概率的算术均值，首分出现差异时保留原值。", ""]
        failure = {"false_repeat":"复述错数","false_change":"改掉对数",
                   "false_approval":"认可错答","false_rejection":"否定对答"}
        markers = [(TITLES[t],TRUTH_TEXT[q],report["prm_markers"][t][q])
                   for t in TASKS for q in TRUTH_TEXT]
        table(["任务","断言","条数","首均分","末均分 A/B","首判对","末判缺票","末判错类型","末判错",
               "其中首对","首错","首不明"],
              ([t,q,b["n"],f"{b['first_mean']:.5f}",
                f"{b['last_gold_mean']:.5f}/{b['last_other_mean']:.5f}" if "last_gold_mean" in b else "单标记",
                b["first_correct"],b["missing"],failure[b["error_type"]],b["decisive_errors"],
                z["first_correct_last_wrong"],z["first_wrong_last_wrong"],z["first_unclear_last_wrong"]]
               for t,q,b in markers for z in [b["first_vs_last"]]))
        examples = [(failure[b["error_type"]],e) for t,q,b in markers for e in b["examples"]]
        if examples:
            lines += ["每类末判错按首判状态各列编号最小的一例。分数按 A、B 排列，单标记只列一个值。", ""]
            table(["类型","匿名编号","首判","首分","末分","票"],
                  ([label,e["id"],{"correct":"对","wrong":"错","unclear":"不明"}[e["student_status"]],
                    "/".join(f"{v:.7g}" for v in e["first"]),
                    "/".join(f"{v:.7g}" for v in e["last"]),e["vote"]] for label,e in examples))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--verify", action="store_true")
    action.add_argument("--score", action="store_true")
    parser.add_argument("--allow-partial", action="store_true")
    parser.add_argument("--json", type=Path)
    parser.add_argument("--md", type=Path)
    args = parser.parse_args()
    if args.verify and (args.json or args.md):
        parser.error("--verify prints metadata only")
    if args.json and args.md and args.json.resolve() == args.md.resolve():
        parser.error("choose different output files")
    check(__debug__, "run without -O so W1 checks are enabled")
    sys.path.insert(0, str(W1 / "stats"))
    import formal_stats as f
    report, items, original, votes = collect(f, args.allow_partial)
    if args.score:
        check(any(j["status"] == "complete" for j in report["jobs"]),
              "no completed, verified W2 jobs for diagnostic scoring")
        from truth_key import labels
        from surface import read_vote
        key = labels(items)
        systems = summarize(items, key, votes, read_vote)
        formal = f.summarize(items, original, key)
        reconcile_w1(systems, formal)
        for runs in systems.values():
            for result in runs.values():
                result["benchmark"] = benchmark(result)
        report.update(systems=systems, w1_original={a: {t: d[t]["decision"] for t in TASKS}
                                                   for a,d in formal["primary"].items()})
        if "prm" in votes:
            report["prm_markers"] = marker_summary(items, key, votes["prm"])
    encoded = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True)+"\n"
    md = markdown(report) if args.md else None
    if args.json:
        args.json.write_text(encoded, encoding="utf-8")
    else:
        sys.stdout.write(encoded)
    if args.md:
        args.md.write_text(md, encoding="utf-8")


if __name__ == "__main__":
    main()
