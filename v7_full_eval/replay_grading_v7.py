"""Replay only Step 2 A manifests and their exact historical B2/B5 cells."""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter

sys.dont_write_bytecode = True
import grading_v7 as grader
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RUNS = ROOT / "v6_closed_loop/runs"


def draws():
    cold = {}
    families = set()
    for tutor, prefix in (("eduardo", "edu8"), ("qwen", "qwen8")):
        manifest = RUNS / f"step2_manifests/{tutor}_8.jsonl"
        targets = {r["family_id"]: r for r in map(json.loads, manifest.read_text().splitlines())}
        assert len(targets) == 8 and not families.intersection(targets)
        families.update(targets)
        sources = {
            ROOT / f"v4_multiturn/runs/validation_v42/val32_{tutor}27b": ("B2", "B5"),
            RUNS / f"step2_{prefix}_v61": ("V6_1",),
            RUNS / f"step2_{prefix}_bo5": ("Bo5_Native",),
            RUNS / f"step2_{prefix}_vanilla{'_dual' if tutor == 'qwen' else ''}": ("Vanilla_Bo5",),
        }
        for directory, policies in sources.items():
            pending = {(fid, p) for fid in targets for p in policies}
            with (directory / "results.jsonl").open(encoding="utf-8") as stream:
                for line in stream:
                    row = json.loads(line)
                    fid, policy = row["family_id"], row["policy"]
                    if policy not in policies or fid not in targets:
                        assert "B2" in policies
                        continue
                    pending.remove((fid, policy))
                    target = targets[fid]
                    assert target["transfer_problem"] == row["transfer_problem"]
                    assert set(row["transfer"]) == {"eduardo_hidden", "final_only"}
                    for protocol, group in {"T_cold": row["T_cold"], **row["transfer"]}.items():
                        if protocol == "T_cold":
                            if fid in cold:
                                assert cold[fid] == group
                                continue
                            cold[fid] = group
                        assert group["k"] == len(group["draws"]) == 4
                        assert group["hits"] == sum(d["correct"] for d in group["draws"])
                        for i, draw in enumerate(group["draws"]):
                            assert i == draw["index"]
                            yield tutor, fid, target, ("shared" if protocol == "T_cold" else policy), protocol, draw
            assert not pending, pending


# These are review expectations, never inputs to the parser. Label V6_1
# denotes historical Full. Bo5_Native denotes historical Uniform.
REVIEWED_MASKED = {
    ("B2", "7426", 0), ("B2", "7443", 0),
    ("B5", "8230", 0), ("B5", "8230", 3),
    ("B5", "9178", 3), ("B5", "4265", 0),
    ("Bo5_Native", "7426", 0), ("V6_1", "9648", 1),
    ("Vanilla_Bo5", "7426", 2), ("Vanilla_Bo5", "7426", 3),
    ("Vanilla_Bo5", "7443", 0), ("Vanilla_Bo5", "9648", 1),
}
LABELS = {"B2": "B2", "B5": "B5", "Vanilla_Bo5": "Vanilla-Bo5",
          "Bo5_Native": "Uniform", "V6_1": "Full", "shared": "shared"}


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_jsonl(path, rows):
    path.write_text("".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in rows),
                    encoding="utf-8")


def replay():
    if not __debug__:
        raise RuntimeError("Replay assertions must be enabled")
    sys.path.insert(0, str(ROOT))
    from v4_multiturn import grading as legacy
    records, packets = [], []
    old_sp, new_sp = legacy.sp, grader.sp
    no_sp_flags = Counter()
    for tutor, fid, target, policy, protocol, draw in draws():
        call, gold = draw["call"], target["transfer_answer"]
        text, reason, index = call["public_text"], call["finish_reason"], draw["index"]
        assert reason in ("stop", "length") and call["budget"]["max_tokens"] == 3072
        assert call["truncated"] == (reason == "length")
        assert not call["eoc_triggered"]
        if reason == "stop":
            assert not call["error"] and text == call["raw_text"]
        grader.validate_gold(gold)
        v7 = grader.grade_draw(text, gold, reason)
        assert not draw["correct"] or v7["correct"]
        try:
            # Baseline and shared Cold symbolic extractions differ from v6.
            legacy.sp = old_sp if policy in {"B2", "B5", "shared"} else None
            grader.sp = None
            if old_sp is not None:
                assert legacy.extract_answer(text) == draw["answer"]
            assert legacy.math_grade(text, gold) == draw["correct"]
            numeric = grader.grade_draw(text, gold, reason)
            assert numeric["correct"] == v7["correct"]
            no_sp_flags[protocol] += numeric["needs_blind_audit"]
        finally:
            legacy.sp, grader.sp = old_sp, new_sp
        uid = digest(json.dumps([tutor, fid, policy, protocol, index, call["request"]]))[:20]
        records.append(dict(uid=uid, tutor=tutor, family=fid, policy=policy, protocol=protocol,
                            index=index, request=call["request"], finish_reason=reason,
                            sha256=digest(call["raw_text"]), old=draw["correct"],
                            old_answer=draw["answer"], gold=gold, **v7))
        if v7["needs_blind_audit"]:
            packets.append(dict(uid=uid, problem=target["transfer_problem"], response=text))
    assert len(set(r["uid"] for r in records)) == len(records) == 704
    assert Counter(r["protocol"] for r in records) == dict(eduardo_hidden=320, final_only=320, T_cold=64)
    changed = [r for r in records if r["correct"] != r["old"]]
    actual = {(r["policy"], r["family"].split(":")[-1], r["index"])
              for r in changed if r["protocol"] == "eduardo_hidden"}
    assert actual == REVIEWED_MASKED
    assert all(r["finish_reason"] == "stop" and r["old_answer"] is None for r in changed)
    assert len(changed) == 13
    return records, packets, changed, no_sp_flags


def main():
    records, packets, changed, no_sp_flags = replay()
    private = HERE / "private"
    private.mkdir(exist_ok=True)
    ledger = private / "grading_step2_draws.jsonl"
    write_jsonl(ledger, records)
    write_jsonl(private / "grading_step2_review.jsonl", sorted(packets, key=lambda r: r["uid"]))
    lines = [
        "# Step 2 迁移评分复核",
        "",
        "16 个未封存的历史题族，两个导师各 8 题。复核 80 条轨迹的 640 次后测和 64 次独立冷测。"
        "遮蔽迁移恢复了原先漏判的 12 个正确答案，另有 1 个 Final-only 恢复。没有失去原有命中。",
        "",
        "## 范围与计数",
        "",
        "以 `v6_closed_loop/runs/step2_manifests/{eduardo,qwen}_8.jsonl` 为键，"
        "匹配 Step 2 两导师各三个结果文件和 `v4_multiturn/runs/validation_v42/val32_{eduardo,qwen}27b` "
        "中相同题族的 B2、B5 切片。Qwen 的 Vanilla 使用 `step2_qwen8_vanilla_dual`。"
        "逐行核对迁移题、四次抽样索引和历史命中数，重复冷测逐项完全一致才合并。"
        "历史提取值显示依赖差异。B2、B5 和共享冷测按有 SymPy 复现，三个 v6 方法按无 SymPy 复现。"
        "这两类的 10 条符号作答在纯数字和符号模式下提取结果不同，历史分数未变。",
        "",
        "|协议|抽样|v4 命中|v7 命中|截断|旧版未解析正常结束|新版待盲审|无 SymPy 待盲审|",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for protocol in ("eduardo_hidden", "final_only", "T_cold"):
        rows = [r for r in records if r["protocol"] == protocol]
        old_unparsed = sum(r["finish_reason"] == "stop" and r["old_answer"] is None for r in rows)
        lines.append(f"|{protocol}|{len(rows)}|{sum(r['old'] for r in rows)}|"
                     f"{sum(r['correct'] for r in rows)}|{sum(r['truncated'] for r in rows)}|"
                     f"{old_unparsed}|{sum(r['needs_blind_audit'] for r in rows)}|{no_sp_flags[protocol]}|")
    lines += [
        "",
        f"当前 SymPy 版本为 {getattr(grader.sp, '__version__', '未安装')}。无 SymPy 重放的正确率完全一致，"
        "但部分含未知变量或根式的错误作答会进入待盲审队列。两台机器应锁定同一依赖版本。"
        "所有正常结束记录的公开文本逐字等于原始文本。截断保留在分母，单独计数，不回填，不使用残缺答案。",
        "",
        "## 按历史方法配对",
        "",
        "|方法|Eduardo 遮蔽 /32 旧→新|Qwen 遮蔽 /32 旧→新|合并遮蔽 /64 旧→新|新命中率|Final-only /64 旧→新|",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for policy, label in LABELS.items():
        if policy == "shared":
            continue
        def pair(protocol="eduardo_hidden", tutor=None):
            pool = [r for r in records if r["policy"] == policy and r["protocol"] == protocol
                    and (tutor is None or tutor == r["tutor"])]
            return sum(r["old"] for r in pool), sum(r["correct"] for r in pool)
        edu, qwen = pair(tutor="eduardo"), pair(tutor="qwen")
        full, fo = pair(), pair("final_only")
        lines.append(f"|{label}|{edu[0]}→{edu[1]}|{qwen[0]}→{qwen[1]}|{full[0]}→{full[1]}|"
                     f"{full[1]/64:.4%}|{fo[0]}→{fo[1]}|")
    lines += [
        "",
        "Uniform 与 Vanilla-Bo5 的遮蔽迁移差距从 8/64 降为 5/64，即从 +12.50 降至 +7.8125 个百分点。"
        "每个方法的 64 次抽样只来自 16 个题族。两位导师的历史题族不同，不可冒充双导师同题确认性比较。"
        "历史 B5 也不等同于 Fair-B5。",
        "",
        "## 逐条新增命中",
        "",
        "下表的抽样序号从 0 起算。每一条原先都未解析且正常结束。逐条检查后，"
        "输出的最终量与标准标量一致。个别推导有误，正确率只衡量最终答案。",
        "",
        "|导师|题族|历史方法|协议|序号|提取值|正确值|",
        "|---|---|---|---|---:|---|---|",
    ]
    for r in changed:
        lines.append(f"|{r['tutor']}|{r['family']}|{LABELS[r['policy']]}|{r['protocol']}|"
                     f"{r['index']}|`{r['extracted']}`|`{r['gold']}`|")
    lines += [
        "",
        "## 风险与复核",
        "",
        "* 题族 8230 的两次 B5 结果均给出 60，其中序号 3 的算式加数实际合计为 56。"
        "题族 7443 有作答误判价格约束，最后仍给出 30。恢复这些最终答案不能证明推导有效。",
        "* 遮蔽 46/320（14.38%）、Final-only 38/320（11.88%）、Cold 9/64（14.06%）已经在 "
        "3072 token 上限处截断。只统一设为 3072 不能消除长尾。须另报首尝截断、重抽次数、最终失败，"
        "预先记录重抽如何改变评价分布。",
        "* 只接收完整标量、可验证等式或明确的末句结论。不在任意文本中倒找最后一个数。"
        "保留计数名词后的区间限定词，拒绝数字备选、复合运算和多句后记。"
        "例如 Final-only 仍有带长后记的 3600 和 30、四个写作 `\\boxed{\\540}` 的可疑金额。"
        "这些留给盲审，当前未擅自加分。",
        "* 原版 `v4_multiturn/tests/test_grading.py` 在进程内将模块绑定至 v7 后 90/90 通过，"
        "原有拒绝用例误接收 0。新增 63 条回归也全通过。这个结果只约束已检查样本，"
        "自然语言尾词仍可能歧义。建议随机抽查已解析正例以估计误接收率。",
        "",
        "## 复现",
        "",
        "在 v7 目录运行 `python3 -B replay_grading_v7.py`。"
        f"向复核者单独提供 `private/grading_step2_review.jsonl` 的 {len(packets)} 行盲包，"
        "仅含哈希排序的匿名编号、迁移题和原始作答。不得同时提供含方法、标准答案和旧分的 "
        "`private/grading_step2_draws.jsonl` 明细。没有把待审记录当成已经独立复核。",
        "",
        f"明细 SHA-256 为 `{digest(ledger.read_text(encoding='utf-8'))}`。",
        f"评分代码 SHA-256 为 `{digest((HERE / 'grading_v7.py').read_text(encoding='utf-8'))}`。",
    ]
    report = HERE / "private/reports/grading_v7_step2_regression.md"
    report.parent.mkdir(exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(records)} draws, {len(changed)} new hits, {len(packets)} residual stops")


if __name__ == "__main__":
    main()
