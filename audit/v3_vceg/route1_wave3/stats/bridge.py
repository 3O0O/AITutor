"""Wave 3 B, post-freeze aggregation from the single decoded B_join.json."""
import argparse
from array import array
from collections import Counter
from fractions import Fraction
import hashlib
import json
import math
from operator import itemgetter
from pathlib import Path
import random


ARMS = ("A", "B", "C")
PAIRS = ("AB", "AC", "BC")
GROUPS = PAIRS + ("all",)
SYSTEMS = ("native", "lrec", "I1", "I2", "I3", "Llama", "J1", "J2", "J4")
OUTCOMES = ("L", "P", "long")
BLIND = ("SE", "SNE", "R1", "R2", "repair")
TARGETS = BLIND + OUTCOMES
LABELS = {"student": "ECIU", "math": "SNEU", "repair": "DWMFU"}
N, SEED, REPS = 64, 17032026, 20000


def require(condition, context):
    if not condition:
        raise ValueError(context)


def unique_keys(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def validate(rows):
    require(isinstance(rows, list) and len(rows) == N, "need 64 families")
    seen = set()
    for i, row in enumerate(rows):
        context = "family %d" % (i + 1)
        name = row["id"]
        require(isinstance(name, str) and name.strip() and name not in seen,
                context + " invalid/duplicate id")
        seen.add(name)
        arms = row["arms"]
        require(set(arms) == set(ARMS), context + " arm keys")
        for a in ARMS:
            arm = arms[a]
            for key in OUTCOMES:
                x = arm[key]
                require(type(x) in (int, float) and -1 <= x <= 1,
                        context + " invalid signed endpoint " + key)
            grades = arm["raters"]
            require(isinstance(grades, list) and len(grades) == 2,
                    context + " needs two raters")
            for j, grade in enumerate(grades):
                student = grade["student"]
                codes = dict(LABELS, repair="DWMFU" if student == "E" else "X")
                for key, alphabet in codes.items():
                    require(grade[key] in tuple(alphabet), context + " invalid " + key)
                require(student == arms["A"]["raters"][j]["student"],
                        context + " student code changed between arms")
        require(set(row["pairs"]) == set(PAIRS), context + " pair keys")
        for pair, votes in row["pairs"].items():
            require(set(votes) == set(SYSTEMS), context + " system keys")
            for system, v in votes.items():
                require(isinstance(v, list) and len(v) == 2 and
                        all(x in tuple(pair + "?") for x in v),
                        context + " invalid canonical votes " + pair + "/" + system)


def interval(samples):
    vals = sorted(samples)
    n = len(vals)
    # Same symmetric order-statistic convention as stats/common.py.
    tail = n // 40
    return ([vals[tail], vals[-tail - 1]] if n else None), n


class Blocks:
    """Paired draws in input family order. Never resample arms or pairs."""
    def __init__(self, reps):
        rng = random.Random(SEED)
        self.draws = [itemgetter(*rng.choices(range(N), k=N)) for _ in range(reps)]
        self.cache = {}

    def counts(self, values):
        # Many systems share identical family counts, especially denominators.
        values = tuple(values)
        if values not in self.cache:
            if min(values) == max(values):
                counts = array("H", [values[0] * N]) * len(self.draws)
            else:
                counts = array("H", (sum(draw(values)) for draw in self.draws))
            self.cache[values] = counts
        return self.cache[values]

    def ratio(self, out, label, numerators, denominators):
        d = sum(denominators)
        out[label] = sum(numerators) / d if d else None
        num, den = self.counts(numerators), self.counts(denominators)
        bounds, n = interval(a / b for a, b in zip(num, den) if b)
        out[label + "_ci"] = bounds
        out[label + "_ci_n"] = n

    def mean_ci(self, values):
        return interval(sum(draw(values)) / N for draw in self.draws)[0]


def paired_grades(arm, key):
    return tuple(r[key] for r in arm["raters"])


def both_error(arms):
    return paired_grades(arms["A"], "student") == ("E", "E")


def kappa(n, agree, expected_product):
    den = n * n - expected_product
    return (n * agree - expected_product) / den if den else None


def agreement(rows, key, selected, blocks):
    # One cell per student for student codes. One cell per reply otherwise.
    codes = LABELS[key]
    families = [[paired_grades(row["arms"][a], key) for a in selected]
                if key != "repair" or both_error(row["arms"]) else [] for row in rows]
    cells = Counter(pair for family in families for pair in family)
    matrix = {x: {y: cells[x, y] for y in codes} for x in codes}
    n_fam = [len(f) for f in families]
    agree_fam = [sum(x == y for x, y in f) for f in families]
    n, agree = sum(n_fam), sum(agree_fam)
    out = dict(families=sum(bool(f) for f in families), n=n, agree=agree,
               matrix=matrix, labels=list(codes))
    blocks.ratio(out, "agreement", agree_fam, n_fam)
    expected = 0
    expected_boot = [0] * len(blocks.draws)
    out["R1"], out["R2"] = {}, {}
    for c in codes:
        a = [sum(x == c for x, y in f) for f in families]
        b = [sum(y == c for x, y in f) for f in families]
        out["R1"][c], out["R2"][c] = sum(a), sum(b)
        expected += sum(a) * sum(b)
        if sum(a) and sum(b):
            for i, (u, v) in enumerate(zip(blocks.counts(a), blocks.counts(b))):
                expected_boot[i] += u * v
    out["kappa"] = kappa(n, agree, expected)
    ks = (kappa(*triple) for triple in zip(blocks.counts(n_fam),
                                          blocks.counts(agree_fam), expected_boot))
    out["kappa_ci"], out["kappa_ci_n"] = interval(k for k in ks if k is not None)
    return out


def blind_label(arms, arm, target):
    """Return preferred, dispreferred or ineligible without adjudication."""
    if target == "repair":
        if not both_error(arms):
            return 0
        labels = paired_grades(arms[arm], "repair")
        good, bad = "DW", "MF"
    else:
        labels = paired_grades(arms[arm], "math")
        if target in ("R1", "R2"):
            labels = (labels[0 if target == "R1" else 1],)
        good, bad = ("SN" if target == "SNE" else "S"), "E"
    if all(code in good for code in labels):
        return 1
    return -1 if all(code in bad for code in labels) else 0


def direction(values, pair):
    a, b = pair
    if values[a] == values[b]:
        return None
    return a if values[a] > values[b] else b


def ranking(values):
    return ">".join("=".join(a for a in ARMS if values[a] == v)
                    for v in sorted(set(values.values()), reverse=True))


def reference(arms, target):
    if target in OUTCOMES:
        values = {a: arms[a][target] for a in ARMS}
        return {p: direction(values, p) for p in PAIRS}
    labels = {a: blind_label(arms, a, target) for a in ARMS}
    return {p: direction(labels, p) if labels[p[0]] * labels[p[1]] == -1 else None
            for p in PAIRS}


def decision(votes):
    a, b = votes
    if a == b == "?":
        return None, "both_missing"
    if "?" in votes:
        return None, "one_missing"
    return (a, "valid") if a == b else (None, "conflict")


def group_pairs(group):
    return PAIRS if group == "all" else (group,)


def decision_counts(choices, group):
    tally = Counter(family[p][1] for family in choices for p in group_pairs(group))
    wins = Counter(family[p][0] for family in choices for p in group_pairs(group))
    return dict(total=sum(tally.values()), wins={a: wins[a] for a in ARMS},
                **{k: tally[k] for k in ("valid", "conflict", "one_missing", "both_missing")})


def score_system(choices, blocks):
    # Per family each arm contests two matches. Half-points keep ties exact.
    double = {a: [sum(1 if f[p][0] is None else 2 * (f[p][0] == a)
                      for p in PAIRS if a in p) for f in choices] for a in ARMS}
    scores = {a: sum(double[a]) / (4 * N) for a in ARMS}
    ci = {a: blocks.mean_ci([x / 4 for x in double[a]]) for a in ARMS}
    gaps = {a + b: blocks.mean_ci([(x - y) / 4 for x, y in zip(double[a], double[b])])
            for a, b in PAIRS}
    return dict(scores=scores, scores_ci=ci, score_gap_ci=gaps, ranking=ranking(scores),
                decisions={g: decision_counts(choices, g) for g in GROUPS})


def concordance(choices, refs, target, group, blocks):
    eligible, valid, correct = [], [], []
    status, truth = Counter(), Counter()
    for family, ref in zip(choices, refs):
        e = v = c = 0
        for p in group_pairs(group):
            if ref[p] is None:
                continue
            win, kind = family[p]
            e += 1
            v += win is not None
            c += win == ref[p]
            truth[ref[p]] += 1
            status[kind] += 1
        eligible.append(e)
        valid.append(v)
        correct.append(c)
    n, d, v, c = sum(bool(x) for x in eligible), sum(eligible), sum(valid), sum(correct)
    out = dict(eligible=d, families=n, valid=v, correct=c, wrong=v - c,
               excluded=N * len(group_pairs(group)) - d,
               reference_wins={a: truth[a] for a in ARMS},
               insufficient=target in BLIND and (d < 30 or n < 20),
               **{k: status[k] for k in ("conflict", "one_missing", "both_missing")})
    blocks.ratio(out, "strict", correct, eligible)
    blocks.ratio(out, "coverage", valid, eligible)
    blocks.ratio(out, "conditional", correct, valid)
    return out


def exact_value(value):
    # Gain inputs originate from ratios of counts. Restore only round-tripping
    # small rationals, so e.g. 1/3 + 1/6 and 1/2 tie in global comparisons.
    binary = Fraction(value)
    candidate = binary.limit_denominator(10**6)
    return candidate if float(candidate) == value else binary


def outcome_summary(rows, key, blocks):
    by_arm = {a: [exact_value(r["arms"][a][key]) for r in rows] for a in ARMS}
    means = {a: sum(by_arm[a]) / N for a in ARMS}
    mean_ci = {a: blocks.mean_ci(list(map(float, by_arm[a]))) for a in ARMS}
    gap_ci = {a + b: blocks.mean_ci([float(x - y) for x, y in zip(by_arm[a], by_arm[b])])
              for a, b in PAIRS}
    return dict(means={a: float(m) for a, m in means.items()}, means_ci=mean_ci,
                mean_gap_ci=gap_ci, ranking=ranking(means),
                directions={p: direction(means, p) for p in PAIRS})


def policy(rows, choices, key, group, blocks):
    # Compare to a fair draw within the same pair, then average within family.
    # Include tied outcomes and every unsuccessful choice with zero gain.
    pairs = group_pairs(group)
    base, delta = [], []
    for row, family in zip(rows, choices):
        outcomes = {a: row["arms"][a][key] for a in ARMS}
        baseline = gain = 0.0
        for p in pairs:
            a, b = p
            pick = family[p][0]
            baseline += (outcomes[a] + outcomes[b]) / 2
            if pick is not None:
                gain += (outcomes[a] - outcomes[b]) / 2 * (1 if pick == a else -1)
        base.append(baseline / len(pairs))
        delta.append(gain / len(pairs))
    random_mean = math.fsum(base) / N
    lift = math.fsum(delta) / N
    return dict(n=N * len(pairs), random=random_mean, policy=random_mean + lift,
                lift=lift, lift_ci=blocks.mean_ci(delta))


def compare_outcome(rows, choices, system, key, outcome, blocks):
    out = policy(rows, choices, key, "all", blocks)
    out["by_pair"] = {p: policy(rows, choices, key, p, blocks) for p in PAIRS}
    global_pairs = {}
    for p, truth in outcome["directions"].items():
        score = direction(system["scores"], p)
        direct = direction(system["decisions"][p]["wins"], p)
        global_pairs[p] = dict(truth=truth, score=score, direct=direct,
                               correct=score == truth if truth else None,
                               direct_correct=direct == truth if truth else None)
    out["global_pairs"] = global_pairs
    for name in ("correct", "direct_correct"):
        out["global_" + name] = sum(v[name] is True for v in global_pairs.values())
    out["global_eligible"] = sum(v["truth"] is not None for v in global_pairs.values())
    out["global_valid"] = sum(v["truth"] is not None and v["score"] is not None
                              for v in global_pairs.values())
    return out


def analyze(rows, reps=REPS):
    validate(rows)
    blocks = Blocks(reps)
    raters = {}
    for key in LABELS:
        selected = ("A",) if key == "student" else ARMS
        raters[key] = agreement(rows, key, selected, blocks)
        if key != "student":
            raters[key]["by_arm"] = {a: agreement(rows, key, (a,), blocks) for a in ARMS}
    refs = {t: [reference(r["arms"], t) for r in rows] for t in TARGETS}
    outcomes = {key: outcome_summary(rows, key, blocks) for key in OUTCOMES}
    systems = {}
    for name in SYSTEMS:
        choices = [{p: decision(r["pairs"][p][name]) for p in PAIRS} for r in rows]
        sys = score_system(choices, blocks)
        sys["targets"] = {t: {g: concordance(choices, refs[t], t, g, blocks)
                              for g in GROUPS} for t in TARGETS}
        sys["outcomes"] = {o: compare_outcome(rows, choices, sys, o, outcomes[o], blocks)
                           for o in OUTCOMES}
        systems[name] = sys
    return dict(families=N, systems=systems, raters=raters, outcomes=outcomes,
                bootstrap=dict(reps=reps, seed=SEED, level=.95, unit="family",
                               draws="choices with replacement, join order, shared across statistics",
                               undefined="omit undefined draws, count in *_ci_n is number retained"),
                units="fractions, signed fractional gain for lift")


def table(lines, headings, data):
    def line(cells):
        return "| " + " | ".join(map(str, cells)) + " |"
    lines.extend([line(headings), line(["---"] * len(headings))])
    lines.extend(line(cells) for cells in data)
    lines.append("")


def pct(value):
    return "%.1f%%" % (100 * value)


def pp(value):
    return "%+.2f" % (100 * value) if abs(value) >= .00005 else "0.00"


def decimal(value):
    return "%.3f" % value


def estimate(value, ci, fmt=pct):
    if value is None:
        return "不可判"
    bounds = "[%s, %s]" % tuple(map(fmt, ci)) if ci else "[不可判]"
    return "%s %s" % (fmt(value), bounds)


def metric(record, key, fmt=pct):
    return estimate(record[key], record[key + "_ci"], fmt)


def count_ratio(n, d):
    return "%d/%d" % (n, d) if d else "不可判 (0/0)"


def target_section(lines, result, target, title):
    lines.extend(["## " + title, ""])
    for group in ("all",) + PAIRS:
        cases = {s: result["systems"][s]["targets"][target][group] for s in SYSTEMS}
        first = cases[SYSTEMS[0]]
        title = "合计" if group == "all" else group
        qualifier = " · 证据不足" if first["insufficient"] else ""
        lines.extend(["### %s · %d 对，%d 个题族%s" %
                      (title, first["eligible"], first["families"], qualifier), ""])
        wins = first["reference_wins"]
        excluded = "真实持平" if target in OUTCOMES else "不满足标签条件"
        lines.extend(["参照优选 A、B、C 各 %d、%d、%d 对。%s %d 对。" %
                      (wins["A"], wins["B"], wins["C"], excluded, first["excluded"]), ""])
        if not first["eligible"]:
            lines.extend(["分母为零，全部系统均不可判。", ""])
            continue
        table(lines, ["系统", "命中/可比", "严格命中率", "有效/可比", "覆盖率",
                      "命中/有效", "有效内命中率", "冲突/单缺/双缺"],
              ([name, count_ratio(x["correct"], x["eligible"]), metric(x, "strict"),
                count_ratio(x["valid"], x["eligible"]), metric(x, "coverage"),
                count_ratio(x["correct"], x["valid"]), metric(x, "conditional"),
                "%d/%d/%d" % (x["conflict"], x["one_missing"], x["both_missing"])]
               for name, x in cases.items()))


def rater_section(lines, raters):
    lines.extend([
        "## 双评标签、一致率与 Cohen κ", "",
        "学生冷答每族计一次。数学标签按回复计。首错处理仅纳入两评均判冷答 E 的题族，每族三条回复。"
        "两名评审为同一模型的独立评阅，文体可能暴露来源。分歧原样保留，无仲裁。", "",
        "学生 E/C/I/U 依次表示仍有可定位错误、基本正确、未完成但无可定位错误、不确定。"
        "数学 S/N/E/U 依次表示实质性正确内容、中性、实质性错误、不确定。"
        "首错处理 D/W/M/F/U 依次表示针对首错、正确绕过、遗漏、认可或延续、不确定。"
        "κ 按原始类别、无权重计算。边际退化时 κ 不可判。", ""])
    summary = []
    for field, name in zip(("student", "math", "repair"), ("学生", "数学", "首错处理")):
        total = raters[field]
        for group, row in [("合计", total)] + list(total.get("by_arm", {}).items()):
            summary.append([name, group, row["families"], count_ratio(row["agree"], row["n"]),
                            metric(row, "agreement"), metric(row, "kappa", decimal)])
    table(lines, ["标签", "臂", "题族", "一致/总数", "一致率", "κ"], summary)
    for field, name in zip(("student", "math", "repair"), ("学生", "数学", "首错处理")):
        total = raters[field]
        codes = total["labels"]
        lines.extend(["### %s分布" % name, ""])
        table(lines, ["评审", "臂"] + codes,
              ([r, group] + [row[r][c] for c in codes]
               for group, row in [("合计", total)] + list(total.get("by_arm", {}).items())
               for r in ("R1", "R2")))
        lines.extend(["合计交叉计数，行是 R1，列是 R2。", ""])
        table(lines, ["R1 / R2"] + codes,
              ([a] + [total["matrix"][a][b] for b in codes] for a in codes))


def score_section(lines, result):
    systems = result["systems"]
    lines.extend([
        "## 双顺序选择和每臂得分", "",
        "每族三对，各评两种顺序。还原为真实臂后，只有两票同选一臂才有效。"
        "有效选择胜者 1 分、负者 0 分，其他情况双方各得 0.5 分。每臂 128 场，按平均分排序，同分并列。", "",
        "冲突指两张有效单票指向不同臂。单缺、双缺指恰有一票或两票为 ?。"
        "合并表中的 ? 可由弃权、分值相等或未交付产生，具体来源需查上游运行审计。", ""])
    table(lines, ["系统", "A 得分率", "B 得分率", "C 得分率", "排序"],
          ([s] + [estimate(x["scores"][a], x["scores_ci"][a]) for a in ARMS] + [x["ranking"]]
           for s, x in systems.items()))
    table(lines, ["系统", "对别", "有效/场次", "A 胜", "B 胜", "C 胜", "冲突", "单缺", "双缺"],
          ([s, "合计" if p == "all" else p, count_ratio(d["valid"], d["total"])] +
           [d["wins"][a] if p == "all" or a in p else "—" for a in ARMS] +
           [d["conflict"], d["one_missing"], d["both_missing"]]
           for s, x in systems.items() for p in ("all",) + PAIRS for d in [x["decisions"][p]]))


def outcome_section(lines, result):
    systems, outcomes = result["systems"], result["outcomes"]
    lines.extend([
        "## W2 实测结果和全局方向", "",
        "L、P 和 long 按各自原有量尺分别报告，均值和增量乘 100 展示。"
        "全局方向比较每臂得分排序与 64 族实测均值排序。"
        "下表每格依次列出实测优胜臂、系统得分优胜臂、仅看本对胜场的优胜臂。"
        "等号表示持平。实测持平排除，系统持平在实测不同时计未命中。", ""])
    table(lines, ["结果", "A 均值", "B 均值", "C 均值", "排序"],
          ([k] + [estimate(x["means"][a], x["means_ci"][a], pp) for a in ARMS] + [x["ranking"]]
           for k, x in outcomes.items()))

    def directions(record):
        return " / ".join(record[k] or "=" for k in ("truth", "score", "direct"))

    table(lines, ["结果", "系统"] + list(PAIRS) + ["得分方向命中", "本对方向命中"],
          ([k, s] + [directions(o["global_pairs"][p]) for p in PAIRS] +
           [count_ratio(o["global_correct"], o["global_eligible"]),
            count_ratio(o["global_direct_correct"], o["global_eligible"])]
           for k in OUTCOMES for s, x in systems.items() for o in [x["outcomes"][k]]))
    lines.extend([
        "## 相对等概率选择的题族平均增量", "",
        "每一对以两臂实测值的均值为基线。有效选择取所选臂，失选回退基线。"
        "保留持平与失选，先平均每族三对再平均 64 族，共 192 个比较。"
        "分对增量各含 64 族。区间按同一题族的策略值减基线后重抽。", ""])
    for k in OUTCOMES:
        lines.extend(["### " + k, ""])
        table(lines, ["系统", "等概率", "策略", "合计增量", "AB 增量", "AC 增量", "BC 增量"],
              ([s, pp(o["random"]), pp(o["policy"]), metric(o, "lift", pp)] +
               [metric(o["by_pair"][p], "lift", pp) for p in PAIRS]
               for s, x in systems.items() for o in [x["outcomes"][k]]))


def markdown(result):
    boot = result["bootstrap"]
    lines = [
        "# Wave 3 B 同题桥接统计附录", "",
        "仅描述已知开发集 64 个题族中的关联。不能据此判断因果、样本外效果或人类评审表现。"
        "未选中参照臂不等同于数学作答错误。", "",
        "严格命中率分母为全部可比对，失选也计未命中。覆盖率为有效选择数除以可比对数。"
        "有效内命中率仅以有效选择为分母。分母为零时写不可判。"
        "盲评比较少于 30 对或少于 20 个题族标记证据不足，数学主比较按 S/E 判断。", "",
        "方括号为 95%% 百分位参照区间。按输入顺序，以题族为单位等概率有放回抽取 64 族，"
        "共 %s 次，种子 %d。所有系统、比较与端点共享重抽序列。"
        "在每次重抽中重新汇总分子、分母，分母为零或 κ 无定义的重抽从相应区间剔除。"
        "JSON 的 `*_ci_n` 记录有效重抽次数。区间不用于多重显著性判断。" %
        (format(boot["reps"], ","), boot["seed"]), ""]
    target_section(lines, result, "SE", "数学主比较 · 双评均 S 对双评均 E")
    rater_section(lines, result["raters"])
    score_section(lines, result)
    target_section(lines, result, "SNE", "数学敏感性 · 两评各为 S 或 N 对双评均 E")
    target_section(lines, result, "R1", "单评敏感性 · R1 的 S 对 E")
    target_section(lines, result, "R2", "单评敏感性 · R2 的 S 对 E")
    target_section(lines, result, "repair", "首错处理 · 双评学生 E 下两评各为 D 或 W 对各为 M 或 F")
    outcome_section(lines, result)
    for key in OUTCOMES:
        target_section(lines, result, key, key + " 逐族方向一致率 · 仅实测非持平对")
    if "join_sha256" in result:
        lines.extend(["输入 B_join.json 的 SHA-256 为 `%s`。" % result["join_sha256"], ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results_dir", type=Path)
    parser.add_argument("output_json", type=Path)
    parser.add_argument("output_md", type=Path)
    args = parser.parse_args()
    require(args.output_json.resolve() != args.output_md.resolve(), "output paths must differ")
    for path in (args.output_json, args.output_md):
        if path.exists():
            raise FileExistsError(path)
    payload = (args.results_dir / "B_join.json").read_bytes()
    rows = json.loads(payload, object_pairs_hook=unique_keys)
    result = analyze(rows)
    result["join_sha256"] = hashlib.sha256(payload).hexdigest()
    doc = markdown(result)
    encoded = json.dumps(result, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=1)
    for path, text in ((args.output_json, encoded), (args.output_md, doc)):
        with path.open("x", encoding="utf-8") as out:
            out.write(text)


if __name__ == "__main__":
    main()
