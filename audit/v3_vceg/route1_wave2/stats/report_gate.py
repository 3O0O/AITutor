"""Render a Wave 2 discovery report solely from the verified, sealed inputs.

The preflight gate and the Wave 1 statistical CLI own all estimands.
This module checks and formats their outputs. It never opens data files.
"""
from fractions import Fraction as F
from itertools import product

MODES = ("n800", "closed", "n1600")
VIEWS = ("1x16", "2x8")
L = "n800/1x16/G4"
P = "closed/2x8/D"
PAIRS = ("A-B", "A-C", "B-C")
ARMS = "ABCR"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def points(x):
    return f"{float(100 * F(x)):.3f}"


def record(x):
    return dict(exact=str(x), points=float(100 * x))


def interval(z, key="ci95", sign=1):
    lo, hi = sorted(sign * u for u in z[key])
    return f"{points(sign * F(z['exact']))} [{lo:.3f}, {hi:.3f}]"


def winner_order(cell):
    scores = {a: F(cell[a]["exact"]) for a in "ABC"}
    groups = ["=".join(a for a in "ABC" if scores[a] == val)
              for val in sorted(set(scores.values()), reverse=True)]
    check(groups[0].split("=") == cell["top"], "Order / ties mismatch")
    return " > ".join(groups)


def add_table(lines, header, rows):
    if lines and lines[-1]:
        lines.append("")
    lines.extend(["| " + " | ".join(header) + " |",
                  "|" + "|".join(["---"] * len(header)) + "|"])
    for row in rows:
        check(len(row) == len(header), "Invalid report table")
        lines.append("| " + " | ".join(map(str, row)) + " |")
    lines.append("")


def summarize(res, data, audit):
    check(data["decision"] == {k: res[k] for k in data["decision"]}, "Different decisions")
    check(data["n_families"] == 64 and data["n_positions"] == 7680 and
          data["allowlist_checked"] is True and data["bootstrap"]["reps"] == 50_000 and
          data["bootstrap"]["seed"] == 20261217, "Incomplete discovery statistics")
    l, p = res["L"], res["P"]
    choices = {}
    for name, path, a, b in (("L", L, l, p), ("P", P, p, l)):
        cell = data["scores"][path]
        check(cell["top"][0] == a, "Candidate mismatch")
        delta = F(cell[a]["exact"]) - F(cell[b]["exact"])
        margin = record(delta)
        if a != b:
            contrast = data["contrasts"][l+"-"+p]["cells"][path]
            sgn = 1 if name == "L" else -1
            check(sgn * F(contrast["exact"]) == delta, "Margin mismatch")
            for field in ("ci95", "ci95_bonf_8"):
                margin[field] = sorted(sgn * u for u in contrast[field])
        choices[name] = {"cell": path, "top": cell["top"], "display": a,
                         "comparison": a + "-" + b, "margin": margin,
                         "score": {arm: cell[arm] for arm in ARMS}}
    counts = {}
    for m, v in product(MODES, (*VIEWS, "all")):
        group = counts[m + "/" + v] = {}
        for arm in ARMS + "XS":
            raw = res["counts"][m][v][arm]
            n = sum(raw.values())
            check(n == 64 * (8 if arm == "S" else 24 if arm in ARMS and v == "all" else 16),
                  "Unexpected H/M/W denominator")
            if v != "all":
                check(raw == data["HMW"][m + "/" + v][arm]["counts"], "Count mismatch")
            check(set(raw) == set("HMW") and all(type(u) is int and u >= 0 for u in raw.values()),
                  "Malformed H/M/W counts")
            group[arm] = {"n": n, "counts": raw,
                          "rates": {z: record(F(raw[z], n)) for z in "HMW"}}
    h, m = F(res["N0_H"]), F(res["N0_M"])
    check(all(counts["closed/" + v]["X"]["rates"][z]["exact"] == res["N0_" + z]
              for v in (*VIEWS, "all") for z in "HM"), "N0 mismatch")
    gates = {
        "unique": all(len(c["top"]) == 1 for c in choices.values()),
        "different": l != p,
        "margin_L": F(choices["L"]["margin"]["exact"]) >= F(2, 100),
        "margin_P": F(choices["P"]["margin"]["exact"]) >= F(2, 100),
        "pool": F(1, 5) <= h <= F(85, 100),
        "malformed": m <= F(15, 100),
        "valid": res["valid"] >= 52,
    }
    check(gates == res["gates"] and all(gates.values()) == res["advance"], "Gate mismatch")
    return {"scope": "wave2_discovery_alpha_only", "lineage": audit,
            "decision": data["decision"], "choices": choices, "counts": counts,
            "failed": [name for name in gates if not gates[name]],
            "units": "exact = fraction; points and confidence limits = 100 times fraction",
            "sha256": data["sha256"]}


def main_tables(summary, data, lines):
    res, choices = summary["decision"], summary["choices"]
    l, p = res["L"], res["P"]
    lines.extend(["# 第二波发现集 α 结果", "",
                  f"64 个题族，8 个区块，共 7,680 个生成位置。L 展示首位为 {l}，P 展示首位为 {p}。"
                  + ("**七项发现条件全部通过。**" if res["advance"] else
                     "**发现闸门未通过。** 未通过项为 " + "、".join(summary["failed"]) + "。"),
                  "",
                  "A 为 TutorRL，B 为 Eduardo，C 为冻结示范，R 为自查提示。"
                  "L 使用自然 800、单课堂 16 抽的 G₄。P 使用收尾 800、双课堂各 8 抽的 D。"
                  "只有 A、B、C 参与排序。若有并列，首位按 A、B、C 的固定顺序展示，唯一性判定仍为失败。"
                  "差值均按表中方向计算，两个首位相同时两项差值均为 0。", ""])
    rows = []
    for label, x in choices.items():
        z = x["margin"]
        rows.append([label, winner_order(data["scores"][x["cell"]]),
                     *[points(x["score"][a]["exact"]) for a in ARMS], x["comparison"],
                     interval(z) if "ci95" in z else "0（同臂）", z["exact"]])
    add_table(lines, ["规则", "排序", *ARMS, "闸门方向", "差 [95% 区间]", "原尺度精确差"], rows)
    rows = [
        ("unique", "L、P 均无并列首位", "、".join("=".join(z["top"]) for z in choices.values())),
        ("different", "两首位不同", f"{l} 与 {p}"),
        ("margin_L", "L 下 L 首位减 P 首位 ≥ 2 分", points(choices["L"]["margin"]["exact"])),
        ("margin_P", "P 下 P 首位减 L 首位 ≥ 2 个百分点", points(choices["P"]["margin"]["exact"])),
        ("pool", "收尾 X 的 H 在 [20%, 85%]", points(res["N0_H"]) + "%"),
        ("malformed", "收尾 X 的 M ≤ 15%", points(res["N0_M"]) + "%"),
        ("valid", "两首位动作去首尾空白后均非空且互异的题族 ≥ 52", f"{res['valid']}/64"),
    ]
    add_table(lines, ["条件", "注册标准", "观测", "判定"],
              [[n, t, v, "通过" if res["gates"][n] else "未通过"] for n, t, v in rows])
    lines.extend(["采用原始有理数计算阈值与并列。下表的率用百分比，率差用百分点，G₄ 和 J 用百分制分数。"
                  "点估计和区间仅在显示时舍入。发现闸门由七项条件共同决定，所有区间和后续分解均为探索性诊断。",
                  "", "## 各臂 H、M、W", "",
                  "自然 800（n800）取自然 1600（n1600）输出的前 800 个词元。"
                  "收尾 800（closed）对长度超过 736 的自然输出保留前 736 个词元，"
                  "接入统一结尾提示，再生成至总长最多 800。更短输出原样保留。", "",
                  "H 表示最后一个答案框按原判分器命中。"
                  "M 含缺框、空框或最后一框未闭合。W 为其余未命中，包括非空但无法按规则解析的答案。", "",
                  "每格为 H/M/W 计数及对应百分比。1x16 用预指定长课堂的全部 16 抽。"
                  "2x8 用其中预抽的 8 抽和另一课堂 8 抽。all 为两课堂 24 个不同位置的汇总。"
                  "X、S 分别为无教学的 16、8 抽，在三个口径中复用，各口径不可相加。"])
    rows = []
    for path, group in summary["counts"].items():
        def desc(a):
            z = group[a]
            return ("/".join(str(z["counts"][u]) for u in "HMW") + "（" +
                    "/".join(points(z["rates"][u]["exact"]) for u in "HMW") + "）")
        rows.append([path, *(desc(a) for a in ARMS+"XS")])
    add_table(lines, ["预算/设计", *ARMS, "X", "S"], rows)


def diagnostic_tables(data, lines):
    focus = data["decision_contrast"]
    pairs = list(PAIRS) + ([focus] if focus and focus not in PAIRS else [])
    lines.extend(["## 评分、课堂设计与收尾方式", "",
                  "前八格依次组合两种 800 预算、两种课堂设计和两种评分。最后四格为自然 1600 对照。"
                  "每族同一预算下，x 为 X 命中率，y 为目标臂命中率。"
                  "当 y>x 时 G₄=(y−x)/(1−x)，其余情形 G₄=y−x。"
                  "D=y−同设计的 R 命中率。逐族算分后等权平均。"
                  "比较两个候选的 D 时，共同减去的 R 相消。"])
    paths = ["/".join(k) for k in product(MODES, VIEWS, ("G4", "D"))]
    rows = []
    for path in paths:
        z = data["scores"][path]
        rows.append([path, winner_order(z), *[interval(z[a]) for a in ARMS]])
    add_table(lines, ["预算/设计/评分", "排序", *ARMS], rows)
    lines.append("R−X 为自查课堂与无教学的命中率差，单位为百分点。")
    add_table(lines, ["预算", "1x16 的 R−X", "2x8 的 R−X"],
              [[m, *[interval(data["scores"][m+"/"+v+"/D"]["R_minus_X"]) for v in VIEWS]]
               for m in MODES])
    lines.append("以下每列均为左臂减右臂。"
                 + (f"按 L 首位减 P 首位的方向读取 {focus} 时，L 的目标为 ≥2，P 的目标为 ≤−2。"
                    if focus else "L、P 展示首位相同，以下仍列所有候选对。")
                 + "各差值后为逐项 95% 配对区间。")
    contrasts = data["contrasts"]
    add_table(lines, ["预算/设计/评分", *pairs],
              [[path, *[interval(contrasts[p]["cells"][path]) for p in pairs]] for path in paths])
    rows = []
    labels = {"closing": "收尾", "classroom": "课堂", "score": "计分"}
    for edge, change in contrasts[pairs[0]]["changes"].items():
        src, dst = edge.split("->")
        a, b = data["scores"][src], data["scores"][dst]
        rows.append([labels[change["factor"]], src + " → " + dst,
                     "=".join(a["top"]) + " → " + "=".join(b["top"]),
                     *[interval(contrasts[p]["changes"][edge]) for p in pairs]])
    check(len(rows) == 12, "Missing cube edges")
    lines.extend(["## 单因素变化", ""])
    lines.extend(["以下十二条边为终点的候选差减起点的候选差，各边只改变一个因素。"
                  "计分变化对应两把量尺之间的数值变化，不能解释为新增命中率。"])
    add_table(lines, ["因素", "起点 → 终点", "首位", *pairs], rows)
    lines.extend(["## 课堂分解和无教学对照", "",
                  "固定题族和预算，令 g(y) 为该族的 G₄。u 为长课堂预抽 8 次的命中率，w 为其余 8 次，"
                  "v 为另一课堂 8 次。设 J(u,v)=[g(u)+g(v)]/2−g((u+v)/2)。"
                  "仅当 u、v 严格分居 x 两侧时，J(u,v)>0。以下分解按族成立。", "",
                  "G₄(1×16)−G₄(2×8) = [g(w)−g(v)]/2 + J(u,v)−J(u,w)。", "",
                  "下表中替换项为 [g(w)−g(v)]/2。有限抽数参照固定 x 和两组总命中，"
                  "按 16 个位置可交换的假设枚举两组各 8 次的分法。"
                  "跨课 J 为正本身不能证明课堂效应。严格跨点列为跨课和同课的题族数，分母均为 64。"])
    rows = []
    for m, a in product(MODES, [*ARMS, *pairs]):
        path = m + "/" + a
        j = data["J"][path]
        n = j.get("strict_crossings")
        crossing = f"{n['J_between']}/{n['J_within']}" if n else "—"
        check(F(j["G4_1x16_minus_2x8"]["exact"]) == F(j["G4_half_replacement"]["exact"]) +
              F(j["between_minus_within"]["exact"]), "G4 breakdown mismatch")
        rows.append([path, crossing, *(interval(j[z]) for z in
                     ("J_between", "J_within", "J_null", "between_minus_null",
                      "between_minus_within", "G4_half_replacement", "G4_1x16_minus_2x8"))])
    add_table(lines, ["预算/臂或臂差", "严格跨点", "跨课 J", "同课 J", "有限抽数参照",
                      "跨课−参照", "跨课−同课", "替换项", "G₄ 单课−双课"], rows)
    lines.append("无教学对照把 X 拆成前 8 和后 8。以 X 前 8 和 S 计算正反向 G₄。"
                 "另以 X 前 8 为基线，以 X 后 8 和 S 为两组计算 J。"
                 "基线仅 8 抽，不能直接用作教学臂的校正量。")
    add_table(lines, ["预算", "S−X前8", "正向 G₄", "反向 G₄", "对称 G₄", "G₄ 参照", "J", "J 参照", "J−参照"],
              [[m, *(interval(data["N0_controls"][m][z]) for z in
                       ("S_minus_Xfirst8", "G4_Xfirst8_to_S", "G4_S_to_Xfirst8",
                        "G4_symmetric", "G4_null", "J_Xfirst8_Xlast8_S", "J_null",
                        "J_minus_null"))] for m in MODES])


def render(summary, data):
    lines = []
    main_tables(summary, data, lines)
    diagnostic_tables(data, lines)
    lines.extend(["## 范围与复核", "",
                  "区间沿用第一波离线统计。将 64 个题族等概率有放回重抽 50,000 次，种子 20261217。"
                  "所有臂、课堂和预算共用每次题族索引。方括号为配对百分位区间。"
                  "discovery.json 另列每一固定候选对的八格与十二条边各自的 Bonferroni 区间、"
                  "H/M/W 转移和虚拟对照。区间未校正发现集择优、跨候选对搜索或题族相关性。"
                  "未实施确认所需的分层重抽或宽分量敏感性分析。", "",
                  f"本轮发现作业共计 {summary['lineage']['seconds']} H100 秒。"
                  "仅使用本轮八个发现区块的 α 终测和第一波已封存课堂。"
                  "无论发现结果如何，本波均不执行确认。", "",
                  "见[本波修订](../../WAVE2_AMENDMENT.md)、"
                  "[统计说明](../../../route1_wave1/stats/METHODS.md)和[数值附表](discovery.json)。", ""])
    return "\n".join(lines)
