"""Small worked examples of reusable quantitative relations.

The source-side quantities are independent of the learner, historical anchor and
target solution. A teacher selects a relation and writes the target-side action.
The release path separately executes, scopes and audits the actual chosen example.
"""
from hashlib import sha256
from math import gcd
from functools import reduce
import unicodedata
import re


def model_relations(spec):
    """Recognize target-side structural evidence that a collapsed equation path would lose."""
    model = spec["executable_model"]
    relations = set()
    expressions = model.get("expressions", {}).values()
    coefficients = [e.get("coefficients", {}) for e in expressions if isinstance(e, dict)]
    if spec["structural_traits"].get("total_conserved") and any(
            list(a.values()) == [1] and list(b.values()) == [-1] and a.keys() == b.keys()
            for a in coefficients for b in coefficients):
        relations.add("移动前后总量相同")
    terms = model.get("terms", [])
    if (terms and all(isinstance(t, list) and len(t) == 2 and all(type(n) is int for n in t) for t in terms)
            and reduce(gcd, (a*b for a,b in terms)) > 1):
        relations.add("提取共同因数")
    equations = [q.get("coefficients", {}) for q in model.get("equations", []) if isinstance(q, dict)]
    if any(len(a) == 2 and set(a.values()) == {1} and a.keys() == b.keys()
           and len(set(b.values())) == 2 and all(type(n) is int and n > 0 for n in b.values())
           for a in equations for b in equations):
        relations.add("按份数加权")
    return sorted(relations)


def target_relations(context, stem):
    """Match worked examples to operation roles from the target's own checked paths."""
    relations = set(context.get("instructional_relations", ()))
    operation_relations = {
        "factor":"提取共同因数", "assume_one_type":"按份数加权", "enumerate_partitions":"无序正整数分拆",
        "count_parts":"无序正整数分拆", "signed_balance":"翻转正负时两次计入差额",
        "relative_speed":"两个速率的差", "inclusion_exclusion":"扣除重复部分",
        "subtract":"有向变化", "compare":"有向变化",
    }
    for path in (context, *context.get("additional_paths", ())):
        if not path.get("coverage_complete"):
            continue
        steps = path["solution_graph"]["steps"]
        outputs = {s["output"] for s in steps}
        relations.update(operation_relations[s["operation"]] for s in steps if s["operation"] in operation_relations)
        if {"negative_sum", "choose_subset"} <= outputs and re.search(r"正负|减号|减数|加号", stem):
            relations.add("翻转正负时两次计入差额")
        if {"inclusion", "intersection"} <= outputs:
            relations.add("较小部分完全包含在较大部分内")
        if "relative" in outputs and any("relative" in s["inputs"] and "/" in s["expression"] for s in steps):
            relations.add("两个速率的差")
    return relations


def example_bank(public_stem):
    # Vary the toy quantities without copying quantities out of a target problem.
    seed = sha256(public_stem.encode("utf-8")).digest()
    small = 2 + seed[0] % 3
    large = small + 2 + seed[1] % 4
    packs = small + 1 + seed[2] % 3
    overlap = 1 + seed[3] % (small - 1)
    # Each entry states what its displayed arithmetic measures. A menu entry is
    # an invitation to teach this relation, never a claim about the actual task.
    return [
        ("有向变化", "棋子", f"两枚棋子从同一起点同向走{large}格和{small}格时相距的格数是",
         f"{large}-{small}={large-small}"),
        ("翻转正负时两次计入差额", "账簿", f"账簿中{small}元由收入改作支出的差额是",
         f"{small}-(-{small})={2*small}"),
        ("两个速率的差", "水箱", f"水箱每分钟进{large}升出{small}升时净增的升数是",
         f"{large}-{small}={large-small}"),
        ("按份数加权", "邮票", f"{packs}套{small}张装和{small}套{large}张装的邮票总数是",
         f"{packs}*{small}+{small}*{large}={packs*small+small*large}"),
        ("提取共同因数", "纸花", f"每束{packs}朵的纸花分成{small}束和{large}束时可合并束数",
         f"{small}*{packs}+{large}*{packs}=({small}+{large})*{packs}"),
        ("无序正整数分拆", "珠串", f"假设两条珠串分别用了{small}颗和{large}颗相同的珠子，调换顺序不会增加分法数",
         f"{large}+{small}={small}+{large}"),
        ("移动前后总量相同", "书架", f"书架上下层各有{large}本和{small}本书时挪{overlap}本不改总数",
         f"{large}+{small}=({large}-{overlap})+({small}+{overlap})"),
        ("扣除重复部分", "图册", f"甲乙图册各有{large}幅和{small}幅画且{overlap}幅重复时的不同画数是",
         f"{large}+{small}-{overlap}={large+small-overlap}"),
        ("较小部分完全包含在较大部分内", "彩带", f"{small}厘米彩带全贴在{large}厘米彩带上时重叠长度是",
         f"{large}-({large}-{small})={small}"),
        ("相同份数与总量", "线轴", f"{large*small}米长的线均分给{small}个线轴时每个线轴的长度是",
         f"{large*small}/{small}={large}"),
    ]


def target_questions(relation, public_stem):
    """Map a worked relation to an open modelling decision on visible target quantities."""
    stem = unicodedata.normalize("NFKC", public_stem).replace("$", "").replace(r"\times", "×")
    if relation == "翻转正负时两次计入差额":
        if re.search(r"减数|减号|负号", stem):
            return ["若把一个加数改作减数，总和会怎样改变？", "一个加数改作减数会让总和怎样变？"]
    if relation == "按份数加权":
        pair = re.search(r"([㐀-鿿]{1,8}(?:和|与)[㐀-鿿]{1,8}?)(?:共有|一共|共计|共)\s*\d", stem)
        total = re.search(r"(?:总共有|总共|一共有|一共|合计|总计)(\d+[\u3400-\u9fff]{1,6})[，,。；;]", stem)
        if pair and total:
            return [f"怎样用{pair[1]}的数量表示题中的{total[1]}？"]
        if pair:
            return [f"怎样把{pair[1]}各自的份数换算成题中所求的总量？"]
    if relation == "无序正整数分拆":
        method = re.search(r"放法|分法|摆法|拆法", stem)
        if method:
            return [f"记录每种{method[0]}时怎样排列各份的大小才不会重复？"]
    if relation == "提取共同因数":
        terms = re.findall(r"\d+×\d+", re.sub(r"\s+", "", stem))
        if len(terms) == 2:
            return [f"原式的{terms[0]}和{terms[1]}可以怎样改写，让两个乘积也有相同的因数？"]
    if relation == "较小部分完全包含在较大部分内":
        labels = re.findall(r"\d+\s*人(会[\u3400-\u9fff]{1,6})[，,。；;]", stem)
        if len(labels) == 2:
            return [f"{labels[0]}和{labels[1]}的两组谁能包含谁？"]
        groups = "两组人" if re.search(r"\d+\s*人", stem) else "两个集合"
        return [f"{groups}怎样重叠才能让交集最大？"]
    if relation == "移动前后总量相同":
        thing = re.search(r"\d+\s*[个只张本枚件]\s*([㐀-鿿]{1,4})[，,。；;]", stem)
        if thing:
            return [f"这里的{thing[1]}从一边移到另一边，什么总数始终不变？"]
    if relation == "两个速率的差" and re.search(r"速度|速率", stem):
        return ["在本题中，两个速度的差能告诉你两者之间的距离怎样变化？"]
    return []
