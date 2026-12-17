"""LongTutor Stage 0. One CPU process, no network clients or GPU dependencies."""
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
from itertools import product
from math import log1p
from pathlib import Path
from contextlib import closing
import html
import json
import os
import re
import sqlite3
import time
import unicodedata

os.umask(0o077)
start = time.perf_counter()
BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data/LongTutor/XES3G5M"
OUT = BASE / "option1-runs/stage0"
SUMMARY = OUT / "summary"
PACKETS = OUT / "stage0_packets"
KEYS = PACKETS / "sealed_keys"
for path in (SUMMARY, KEYS):
    path.mkdir(parents=True, exist_ok=True)
SEED = 42
MARK = re.compile(r"question_[0-9]+-image_[0-9]+")
CITE = re.compile(r"\[(\d+)\]")
LABELS = {"Recall Failure": "R", "Conceptual Gap": "C",
          "Procedural Error": "P", "Transfer Deficit": "T"}


def read(path):
    with path.open(encoding="utf8") as f:
        for line in f:
            yield json.loads(line)


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def digest(x):
    return sha256(x.encode()).hexdigest()


def order(*args):
    return digest(json.dumps([SEED, *args], ensure_ascii=False))


def stamp(x):
    return datetime.fromisoformat(x["timestamp"].replace("Z", "+00:00"))


def canonical(stem):
    # Group aliases even if their options or unavailable diagrams differ.
    return re.sub(r"\s+|\$", "", MARK.sub("", unicodedata.normalize("NFKC", stem)))


def segments(info):
    # Preserve first occurrence order for reproducing the sample key.
    return list(dict.fromkeys(z.strip() for c in info["concepts"] if c
                              for z in c.split("----")[1:] if z.strip()))


def verify_key(event):
    q = event["question"]
    info = items[q]
    parts = ["[" + q + "]"]
    if info["content"]:
        parts.append(info["type"] + ": " + info["content"])
    if info["options"]:
        parts.append("; ".join(k + ": " + v for k, v in info["options"].items()))
    parts += ["知识点: " + ", ".join(concepts[q]), "时间: " + event["timestamp"], "结果: 错误"]
    return digest("\n".join(parts))


gold_file = DATA / "human_an_updated.jsonl"
goldsha = sha256(gold_file.read_bytes()).hexdigest()
assert goldsha == "03f72952c60aa3ec016670bbdc0c702f9a97b031b31140191087934469ddf828"
gold = {r["_key"].split("||")[0]: r for r in read(gold_file)}
items = {r["id"]: r["info"] for r in read(DATA / "questions.jsonl")}
seq = {r["uid"]: r["sequence"] for r in read(DATA / "sequences_long.jsonl")}
assert (len(gold), len(items), len(seq)) == (1000, 7652, 3437)
concepts = {q: segments(info) for q, info in items.items()}
stem = {q: bool(MARK.search(info["content"])) for q, info in items.items()}
option = {q: bool(MARK.search(json.dumps(info["options"]))) for q, info in items.items()}
marked = {q for q in items if stem[q] or option[q]}
family = {q: digest(canonical(info["content"])) for q, info in items.items()}
qid = {uid: rows[-1]["question"] for uid, rows in seq.items()}
assert all(canonical(items[qid[u]]["content"]) for u in gold)
fam = {u: family[qid[u]] for u in gold}
label = {u: LABELS[g["diagnosis"]] for u, g in gold.items()}
unmarked = {u for u in gold if qid[u] not in marked}
for u in gold:
    assert len(seq[u]) == 200 and seq[u][-1]["response"] == 0
    assert gold[u]["_key"] == u + "||" + verify_key(seq[u][-1])
    assert len(gold[u]["memory"]) == 3
    assert all(e["response"] in (0, 1) for e in seq[u])

summary = {"seed": SEED, "gold_sha256": goldsha, "verified_sample_keys": len(gold)}
summary["markers"] = dict(
    stem=sum(stem[qid[u]] for u in gold),
    options_only=sum(option[qid[u]] and not stem[qid[u]] for u in gold),
    options_only_qids=sorted({qid[u] for u in gold if option[qid[u]] and not stem[qid[u]]}, key=int),
    marked=len(gold) - len(unmarked), unmarked=len(unmarked),
    unmarked_by_label=Counter(label[u] for u in unmarked),
    unmarked_targets=len({qid[u] for u in unmarked}),
    histories_with_markers={w: sum(any(e["question"] in marked for e in seq[u][-w-1:-1])
                                  for u in gold) for w in (100, 199)})
assert summary["markers"] == dict(stem=372, options_only=17, options_only_qids=["449", "1364", "5812"],
                                   marked=389, unmarked=611, unmarked_by_label=dict(R=127, C=111, P=328, T=45),
                                   unmarked_targets=260, histories_with_markers={100: 1000, 199: 1000})
exposure = {}
for u, g in gold.items():
    old = {r["question"] for r in seq[u][:-101]}
    visible = {r["question"] for r in seq[u][-101:]}
    exposure[u] = {k: sorted(set(CITE.findall(m["query"])) & (old - visible))
                   for k, m in zip(("IE", "MR", "HC"), g["memory"])}
exposure_counts = Counter(k for flags in exposure.values() for k, z in flags.items() if z)
exposure_counts["unique"] = sum(any(flags.values()) for flags in exposure.values())
assert exposure_counts == dict(IE=344, MR=26, HC=70, unique=381), exposure_counts
summary["exposure"] = exposure_counts


def features(u, w):
    # Never search outside the declared window.
    target = qid[u]
    h = seq[u][-w-1:-1]
    assert len(h) == w
    related = [(i, e) for i, e in enumerate(reversed(h), 1)
               if set(concepts[target]).intersection(concepts[e["question"]])]
    success = [(i, e) for i, e in related if e["response"] == 1]
    a = round(len(success) / len(related), 2) if related else 0
    lag, prev = success[0] if success else (w+1, None)
    days = (stamp(seq[u][-1]) - stamp(prev)).days if prev else None
    rule = "R" if a > .8 and days > 4 else ("C" if a < .5 else "P")
    switch = prev and items[prev["question"]]["type"] != items[target]["type"]
    foil = "T" if rule == "P" and switch else rule
    return dict(rule=rule, foil=foil, prior_accuracy=a, lag=lag, days=days,
                precedent_marked=prev["question"] in marked if prev else None)


def evaluate(rows, pred, which):
    matrix = Counter((label[u], pred[u][which]) for u in rows)
    tp = {v: matrix[v, v] for v in "RCPT"}
    f4 = sum(2 * tp[v] / sum((int(a == v) + int(b == v))*n for (a, b), n in matrix.items())
             for v in "RCPT") / 4
    return dict(hits=sum(tp.values()), f4=f4, tp=tp)


F = {w: {u: features(u, w) for u in gold} for w in (100, 199)}
summary["parity"] = []
for w, rows, wanted in [(100, gold, (716, .539349, 688, .599013)),
                        (199, gold, (740, .570422, 713, .633266)),
                        (100, unmarked, (463, .563389, 449, .632150)),
                        (199, unmarked, (475, .588762, 461, .656439))]:
    r, t = [evaluate(rows, F[w], arm) for arm in ("rule", "foil")]
    actual = (r["hits"], round(r["f4"], 6), t["hits"], round(t["f4"], 6))
    assert actual == wanted, (w, len(rows), actual)
    summary["parity"].append(dict(window=w, n=len(rows), rule=r, foil=t))

save(OUT / "lt_cpu_masks.json", {u: dict(stem=stem[qid[u]], options=option[qid[u]],
                                          exposure=exposure[u], w100=F[100][u], w199=F[199][u]) for u in gold})


def ledger(model, arm):
    p = BASE / "outputs/lt" / model / arm / "generations.sqlite"
    rows = {}
    with closing(sqlite3.connect("file:"+str(p)+"?mode=ro", uri=True)) as db:
        for key, record in db.execute("select key,record from results"):
            u = key.split("||")[0]
            rec = json.loads(record)
            assert u not in rows and key == rec["key"] == gold[u]["_key"]
            assert rec["target"] == {k: gold[u][k] for k in ("memory", "diagnosis")}
            s = rec["text"].strip()
            if s.startswith("```") and s.endswith("```"):
                s = s.split("\n", 1)[-1][:-3]
            try:
                obj = json.loads(s)
            except json.JSONDecodeError as err:
                rows[u] = dict(status="escape" if err.msg.startswith("Invalid \\escape") else "other",
                               error=err.msg, pos=err.pos, sha256=digest(rec["text"]))
                continue
            obj = obj if isinstance(obj, dict) else {}
            m = obj.get("memory")
            valid = (isinstance(m, list) and len(m) == 3
                     and all(isinstance(x, dict) and isinstance(x.get("answer"), str) for x in m)
                     and all(isinstance(obj.get(k), str) and obj[k].strip()
                             for k in ("diagnosis", "reason", "strategy", "content")))
            rows[u] = dict(status="valid" if valid else "incomplete",
                           content=obj.get("content"), sha256=digest(rec["text"]))
    return rows


arms = ["B0", "strong"]
saved = {arm: ledger("Qwen2.5-7B-Instruct", arm) for arm in arms}
assert all(set(v) == set(gold) for v in saved.values())
summary["stored"] = {a: Counter(r["status"] for r in d.values()) for a, d in saved.items()}
assert [summary["stored"][a]["escape"] for a in arms] == [236, 133], summary["stored"]
assert [summary["stored"][a]["valid"] for a in arms] == [664, 766]
omni = ledger("Omni-Edu-9B", "B0")
assert len(omni) == 30
omni_families = {fam[u] for u in omni}

manifest = json.loads(Path(__file__).with_name("lt_cpu_exclusions.json").read_text())
tested = {**manifest["focal"], **manifest["controls"]}
assert all(qid[u] == q for u, q in tested.items())
audited_uids = set(tested).union(manifest["positive_uid_only"], manifest["discussion_and_nested"],
                                  manifest["unified_and_user"])
assert audited_uids <= set(gold)
audited_targets = {qid[u] for u in audited_uids}
history_items = set(manifest["cited_items_and_precedents"])
p2 = list(read(BASE / "data/p2_stimuli_for_h100_rm.jsonl"))
p2_uids = {str(x["uid"]) for x in p2}
p2_targets = {str(x[k]) for x in p2 for k in ("qid", "anchor_qid")}
assert len(p2_uids) == 40
excluded = {family[q] for q in audited_targets | history_items | p2_targets}
excluded |= {fam[u] for u in p2_uids if u in gold}
eligible = {u for u in gold if fam[u] not in excluded}
assert not eligible.intersection(audited_uids | p2_uids)
summary["exclusion"] = dict(audited_uids=sorted(audited_uids, key=int),
    audited_targets=sorted(audited_targets, key=int), other_cited_items=sorted(history_items-audited_targets, key=int),
    extra_p2_uids=len(p2_uids), p2_target_anchor_qids=len(p2_targets), judge_prior_rows=len(omni),
    judge_prior_families=len(omni_families), total_targets=len(set(qid[u] for u in gold)),
    total_families=len(set(fam.values())), excluded_rows=len(gold)-len(eligible),
    eligible_families=len({fam[u] for u in eligible}), eligible_rows=len(eligible))
print("LT checks passed", summary["stored"], summary["exclusion"]["eligible_families"], flush=True)


def by_family(pool, key=fam):
    grouped = defaultdict(list)
    for u in sorted(pool, key=int):
        grouped[key[u]].append(u)
    return grouped


def draw_families(pool, n, purpose):
    groups = by_family(pool)
    assert len(groups) >= n, (purpose, len(groups), n)
    drawn = sorted(groups, key=lambda k: order(purpose, "family", k))[:n]
    return [min(groups[k], key=lambda u: order(purpose, "member", u)) for k in drawn]


def distances(x, y):
    a, b = F[199][x], F[199][y]
    sx, sy = set(concepts[qid[x]]), set(concepts[qid[y]])
    jaccard = len(sx & sy) / max(1, len(sx | sy))
    unequal = items[qid[x]]["type"] != items[qid[y]]["type"]
    delta = abs(a["prior_accuracy"] - b["prior_accuracy"])
    gap = abs(log1p(a["lag"]) - log1p(b["lag"]))
    days = abs(log1p(a["days"] if a["days"] is not None else 365) -
               log1p(b["days"] if b["days"] is not None else 365))
    cost = 4*unequal + 3*(1-jaccard) + 2*delta + 0.5*gap + 0.5*days
    return dict(type_match=not unequal, concept_jaccard=jaccard, accuracy_gap=delta,
                log_event_gap=gap, log_day_gap=days, cost=cost)


def couple(a, b):
    return min(product(a, b), key=lambda xy: (distances(*xy)["cost"], order("match", *xy)))


def collisions(pool):
    return {q for q, us in by_family(pool, qid).items() if {"P", "T"} <= {label[u] for u in us}}


def cross_pairs(left, right, n):
    # Min-cost bipartite matching, capacity one per target family.
    # Each edge chooses the least-distant eligible pair for that family pair.
    assert set(left).isdisjoint(right)
    network = defaultdict(dict)
    src, dst = "source", "sink"
    choices = {}
    for l in sorted(left):
        network[src][l] = 0
        for r in sorted(right):
            pair = couple(left[l], right[r])
            choices[l, r] = pair
            network[l][r] = round(1e8*distances(*pair)["cost"])
            network[r][dst] = 0
    for _ in range(n):
        best, pred = {src: 0}, {}
        for i in range(len(network)+1):
            changed = False
            for a, links in network.items():
                if a not in best:
                    continue
                for b, cost in links.items():
                    if best[a]+cost < best.get(b, float("inf")):
                        best[b] = best[a]+cost
                        pred[b] = a
                        changed = True
            if not changed:
                break
        assert dst in pred
        b = dst
        while b != src:
            a = pred[b]
            network[b][a] = -network[a].pop(b)
            b = a
    return [pair for (l, r), pair in choices.items() if l in network[r]]


raw_same, usable_same = collisions(unmarked), collisions(eligible & unmarked)
assert len(raw_same) == 11
matches = []
for q in sorted(usable_same, key=int):
    us = [u for u in eligible & unmarked if qid[u] == q]
    matches.append(couple(*[sorted((u for u in us if label[u] == c), key=int) for c in "TP"]))
used = {fam[u] for pair in matches for u in pair}
assert len(used) == len(usable_same)
remaining = {u for u in eligible & unmarked if fam[u] not in used}
matches.extend(cross_pairs(*[by_family(u for u in remaining if label[u] == c) for c in "TP"],
                           15-len(matches)))
matches = sorted(matches, key=lambda xy: order("pair-order", *xy))
tp = [u for pair in matches for u in pair]
tf = {fam[u] for u in tp}
assert len(tf) == 30-len(usable_same)
assert len(tp) == len(set(tp)) == 30 and all(u in unmarked for u in tp)
assert all(label[x] == "T" and label[y] == "P" for x, y in matches)
assert len({qid[u] for u in tp}) == len(tf)
cross = [distances(*pair) for pair in matches if qid[pair[0]] != qid[pair[1]]]
summary["pairing"] = dict(same_available_before_exclusion=len(raw_same),
    excluded_collisions=sorted(raw_same - usable_same, key=int), same_selected=len(usable_same),
    cross_selected=len(cross), unique_learners=len(tp), unique_families=len(tf),
    marked_latest_related_success=sum(F[199][u]["precedent_marked"] is True for u in tp),
    cross_type_matches=sum(r["type_match"] for r in cross),
    cross_concept_overlap=sum(r["concept_jaccard"] > 0 for r in cross),
    cross_mean_abs_accuracy_gap=sum(r["accuracy_gap"] for r in cross)/len(cross),
    cross_mean_abs_event_lag_gap=sum(abs(F[199][x]["lag"]-F[199][y]["lag"]) for x, y in matches
                                     if qid[x] != qid[y])/len(cross))

# Freeze natural reserve before reading eligibility from any Q model
# outputs. No assignment uses a Stage 1 model outcome or gold score.
natural = {u for u in eligible if fam[u] not in tf | omni_families}
reserve = draw_families(natural, 96, "stage1")
reserve_f = {fam[u] for u in reserve}
# Only use full-schema responses. No hidden model preference or assignment
# can be inferred from the rubric or the candidate's reference numbers.
prohibited = re.compile(
    r"(?:\[\s*\d+|【\s*\d+|题号|题目编号|问题编号|考生编号|(?:问题|题目)\s*\d{2,}|第\s*\d{2,}\s*题|"
    r"\b(?:QID|UID|ID|B0|strong|Qwen\w*|Omni\w*|GPT\w*|Gemini)\b|"
    r"question_|image_|Recall Failure|Conceptual Gap|Procedural Error|Transfer Deficit|"
    r"\b(?:diagnosis|strategy|reason|score|memory|content)\b|\x00)", re.I)
both_valid = {u for u in natural if fam[u] not in reserve_f
              and all(saved[a][u]["status"] == "valid" for a in arms)}


def distinct(u):
    a, b = [saved[name][u]["content"] for name in arms]
    if prohibited.search(a) or prohibited.search(b) or prohibited.search(CITE.sub("", gold[u]["content"])):
        return False
    clean = lambda s: re.sub(r"[^\w]", "", unicodedata.normalize("NFKC", s))
    return bool(clean(a)) and bool(clean(b)) and clean(a) != clean(b)


candidates = {u for u in both_valid if distinct(u)}
cal = draw_families(candidates, 24, "calibration")
cal_f = {fam[u] for u in cal}
assert cal_f.isdisjoint(omni_families)
taken = tf | reserve_f | cal_f
stress, stress_rows = [], []
for a, b, n in [("valid", "escape", 8), ("escape", "valid", 8), ("valid", "valid", 16)]:
    pool = {u for u in eligible if fam[u] not in taken and saved["B0"][u]["status"] == a
            and saved["strong"][u]["status"] == b}
    ids = draw_families(pool, n, "stress-" + a + b)
    taken |= {fam[u] for u in ids}
    stress.extend(ids)
    for u in ids:
        failure = next((arm for arm in arms if saved[arm][u]["status"] == "escape"), None)
        stress_rows.append(dict(uid=u, failure=failure))
stress_rows.sort(key=lambda item: order("stress-order", item["uid"]))
groups = dict(tp=tp, calibration=cal, stress=stress, stage1=reserve)
assert all(set(g) <= eligible for g in groups.values())
assert len(set(tp+stress+reserve+cal)) == 182
assert len(taken) == len(tf) + 32 + 24 + 96
summary["split"] = dict(
    size={k: len(g) for k, g in groups.items()},
    families={k: len({fam[u] for u in g}) for k, g in groups.items()},
    cross_panel_uid_overlap=0, cross_panel_family_overlap=0, audited_family_overlap=0,
    reserve_eligible_families=len({fam[u] for u in natural}),
    judge_prior_family_overlap_calibration=0, judge_prior_family_overlap_reserve=0,
    calibration_eligible_families=len({fam[u] for u in candidates}),
    stress_failure_sources=Counter(row["failure"] or "clean" for row in stress_rows),
    stress_exposure=sum(any(exposure[u].values()) for u in stress),
    reserve_sha256=digest(json.dumps(reserve)))
print("LT split", summary["pairing"], summary["split"], flush=True)


def flags(purpose, cases):
    # Assign positions inside a deterministic shuffle. Neither scoring nor
    # retrieval uses these positions. Keep them out of all aggregate reports.
    return set(sorted(cases, key=lambda z: order(purpose, "position", z))[:len(cases)//2])


def anonymize_reference(u):
    def replace(match):
        q = match[1]
        if q == qid[u]:
            return "〔本题〕"
        positions = [str(i) for i, e in enumerate(reversed(seq[u][:-1]), 1) if e["question"] == q]
        assert positions, "Reference to an unavailable item"
        return "〔此前倒数第" + "、".join(positions) + "次〕"
    return CITE.sub(replace, gold[u]["content"])


def plain(x):
    # Literal text inside HTML blocks protects mathematical symbols and
    # prevents a response from creating misleading Markdown headings.
    return html.escape(x, quote=False).replace("\n", "<br>")


def public_question(q):
    info = items[q]
    text = "　".join([info["content"]] + [k + ". " + v for k, v in info["options"].items()])
    shown = MARK.sub("〔图片未提供〕", text)
    assert ("〔图片未提供〕" in shown) == (q in marked)
    return plain(info["type"] + " · " + "、".join(concepts[q]) + "　" + shown)


def elapsed(seconds):
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    mins, sec = divmod(rem, 60)
    return f"{days}天{hours:02d}时{mins:02d}分{sec:02d}秒"


def history(u):
    h = seq[u][:-1]
    assert len(h) == 199
    t = stamp(seq[u][-1])
    lines = ["<p><b>当前题目 · 作答错误</b>　" + public_question(qid[u]) + "</p>",
             "<details><summary>展开此前 199 次作答（最近在前）</summary>", "<ul>"]
    for e in reversed(h):
        seconds = int((t-stamp(e)).total_seconds())
        assert seconds >= 0
        result = "答对" if e["response"] else "答错"
        image = " · 缺图" if e["question"] in marked else ""
        lines.append(f"<li><b>{result}{image}</b> · 距本题{elapsed(seconds)}　"
                     + public_question(e["question"]) + "</li>")
    lines += ["</ul>", "</details>"]
    return "\n".join(lines)


tp_text = ["""# 学习记录盲评

请独立完成，先逐份判断，再进行每组的比较。每次作答只提供题目和正误，无法据此断定学生用了什么方法。标有“缺图”的题目只能使用可见文字。每份记录的作答时间均相对于当前错题。

**第一轮**　对每份记录单独选择“条件变化后未能迁移”“解题流程中的失误”或“证据不足”。请摘录支持判断的题目片段，并注明距离当前题目的时间。完成并保存全部独立判断后再进入第二轮。

**第二轮**　逐组比较。哪份记录更支持学生此前有相关成功经验，但遇到变化的条件后未能迁移？请在 A 和 B 中选一项，即使把握较低也请做出选择。"""]
tp_key = []
tp_reverse = flags("tp", matches)
for i, pair in enumerate(matches, 1):
    a, b = reversed(pair) if pair in tp_reverse else pair
    tp_text += [f"## 第 {i} 组", "### A", history(a), "### B", history(b),
                "**独立记录**　A ______　依据 ______　　B ______　依据 ______"]
    tp_key.append(dict(pair=i, same_target=qid[a] == qid[b], forced_choice="A" if label[a] == "T" else "B",
                       distance=distances(a, b), **{side: dict(uid=u, qid=qid[u], family=fam[u],
                       label=label[u], accuracy=F[199][u]["prior_accuracy"], lag=F[199][u]["lag"],
                       days=F[199][u]["days"], marked_precedent=F[199][u]["precedent_marked"])
                       for side, u in zip("AB", (a, b))}))
tp_text += ["## 第二轮记录", "请先保存全部独立判断。逐组选 A 或 B。", *[f"- 第 {i} 组　______" for i in range(1, 16)]]
t3_text = ["""# 教学回复盲评

请独立阅读。每组的参考回复只是一种可行的教法。两份待评回复分别与参考回复比较，可以采用其他合理思路。参考回复中的相对位置表示此前作答的顺序。

请按以下四项分别记录每份回复的表现。各项均用五级量表，从 1（很差）、2（较差）、3（合格）、4（良好）到 5（优秀）。请先记录各项判断，再选择整体偏好，也可以判为相当。

- **历史运用**　是否恰当地用过往学习经历衔接当前问题？
- **策略契合**　是否具体针对相同的理解难点或教学目标？
- **连贯性**　推理和语言是否清晰自然、前后一致？
- **难度适宜**　是否简明易懂、符合学生当前的理解水平？"""]
calibration, t3_key = [], []
cal_reverse = flags("calibration", cal)
for i, u in enumerate(cal, 1):
    side_arms = list(reversed(arms)) if u in cal_reverse else arms
    a, b = [saved[arm][u]["content"] for arm in side_arms]
    ref = anonymize_reference(u)
    t3_text += [f"## 第 {i} 组", "### 参考回复", "<p>" + plain(ref) + "</p>"]
    for side, answer in zip("AB", (a, b)):
        t3_text += ["### Response " + side, "<p>" + plain(answer) + "</p>",
                    "历史运用 ____　策略契合 ____　连贯性 ____　难度适宜 ____"]
    t3_text.append("**整体偏好**　A ／ B ／ 相当　______")
    calibration.append(dict(uid=u, pair=i, A=a, B=b))
    t3_key.append(dict(pair=i, uid=u, qid=qid[u], family=fam[u],
                       gold_text_sha256=digest(gold[u]["content"]),
                       displayed_reference_sha256=digest(ref),
                       **{side: dict(source=arm, text_sha256=digest(saved[arm][u]["content"]))
                          for side, arm in zip("AB", side_arms)}))


def packet(name, lines, key):
    text = "\n\n".join(lines) + "\n"
    assert text.count("## 第 ") == len(key)
    assert not prohibited.search(text), Counter(prohibited.findall(text)).most_common(15)
    assert not re.search(r"\|\||\bQ\d+|\b[a-f0-9]{64}\b|(?:https?:)?//\w", text, re.I)
    if name.startswith("lt_tp"):
        assert text.count("<li>") == 30 * 199
        assert text.count("<details>") == text.count("</details>") == 30
    else:
        assert text.count("### Response A") == text.count("### Response B") == 24
    path = PACKETS / (name + "_blind.md")
    path.write_text(text, encoding="utf8")
    key_path = KEYS / (name + "_key.json")
    save(key_path, dict(packet_sha256=digest(text), seed=SEED, pairs=key))
    return dict(pairs=len(key), bytes=len(text.encode()), packet_sha256=digest(text),
                sealed_key_sha256=sha256(key_path.read_bytes()).hexdigest())


summary["packets"] = {
    "tp": packet("lt_tp_15pairs", tp_text, tp_key),
    "t3": packet("lt_t3_24pairs", t3_text, t3_key),
    "tp_prior_events": len(tp) * 199,
    "tp_prior_marked": sum(e["question"] in marked for u in tp for e in seq[u][:-1]),
    "t3_reference_citations_anonymized": sum(len(CITE.findall(gold[u]["content"])) for u in cal),
    "t3_response_edits": 0}
save(OUT / "lt_cpu_private.json", dict(
    groups=groups,
    target_family={u: fam[u] for u in gold}, target_id={u: qid[u] for u in gold},
    excluded_families=sorted(excluded), judge_prior_families=sorted(omni_families),
    prior_errors={u: {a: {k: v for k, v in saved[a][u].items() if k != "content"}
                      for a in arms} for u in stress}))
save(OUT / "lt_cpu_inputs.json", dict(stress=stress_rows, calibration=calibration))
summary["inputs_sha256"] = sha256((OUT / "lt_cpu_inputs.json").read_bytes()).hexdigest()
summary["seconds"] = time.perf_counter() - start
save(SUMMARY / "lt_cpu.json", summary)
print("LT CPU complete", summary["packets"], summary["seconds"], flush=True)
